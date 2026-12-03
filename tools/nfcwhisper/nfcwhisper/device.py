"""Connection to an NFCwhisper over its USB CDC serial port: requests with responses, events, convenience methods for every command."""
import collections
import struct
import time
from typing import Iterator, Optional

from . import protocol as P

USB_VID = 0x2E8A
USB_PID = 0x117A            # placeholder, to be replaced by the PID assigned by Raspberry Pi (docs/usb-protocol.md)
PRODUCT = "NFCwhisper"


class DeviceError(Exception):
    pass


def find_ports():
    """Serial ports of NFCwhisper devices: by VID/PID, or by the product string."""
    from serial.tools import list_ports
    found = []
    for p in list_ports.comports():
        if (p.vid == USB_VID and p.pid == USB_PID) or (p.product and PRODUCT in p.product) or (p.description and PRODUCT in p.description):
            found.append(p.device)
    return found


def find_port() -> str:
    ports = find_ports()
    if not ports:
        raise DeviceError("no NFCwhisper found (USB VID %04X PID %04X); give the port with --port" % (USB_VID, USB_PID))
    return ports[0]


class Device:
    """`transport` is any object with read(n) -> bytes (returns after its timeout, may be empty), write(bytes) and close(); a pyserial Serial normally."""

    def __init__(self, transport):
        self.t = transport
        self.parser = P.Parser()
        self.events_q = collections.deque()
        self._responses = {}
        self._id = 0
        self.info_cache: Optional[P.Info] = None

    @classmethod
    def open(cls, port: Optional[str] = None) -> "Device":
        import serial
        port = port or find_port()
        s = serial.Serial(port, 115200, timeout=0.02, write_timeout=2.0)       # the baud rate is ignored by the CDC device; DTR is asserted by opening the port
        s.reset_input_buffer()
        return cls(s)

    def close(self):
        try:
            self.t.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            if exc[0] is None:
                self.stop()
        except DeviceError:
            pass
        self.close()

    # ---------------------------------------------------------------- low level
    def _pump(self):
        n = getattr(self.t, "in_waiting", None)               # serial port: read what is there (or wait for one byte); read(4096) would block for the whole port timeout
        data = self.t.read(4096) if n is None else self.t.read(min(n, 65536) if n else 1)
        if data:
            for ptype, payload in self.parser.feed(data):
                if ptype & P.RSP_FLAG and len(payload) >= 2:
                    self._responses[(ptype, payload[0])] = payload[1:]
                elif 0x40 <= ptype < 0x80:
                    ev = P.parse_event(ptype, payload)
                    if ev is not None:
                        self.events_q.append(ev)

    def request(self, cmd: int, args: bytes = b"", timeout: float = 3.0) -> bytes:
        """Sends a command and returns the response data; raises DeviceError for a non-zero status or a timeout."""
        self._id = (self._id + 1) & 0xFF
        rid = self._id
        self.t.write(P.pack(cmd, bytes([rid]) + bytes(args)))
        key = (cmd | P.RSP_FLAG, rid)
        end = time.monotonic() + timeout
        while key not in self._responses:
            if time.monotonic() > end:
                raise DeviceError("no response to command 0x%02x" % cmd)
            self._pump()
        r = self._responses.pop(key)
        if r[0] != 0:
            raise DeviceError("command 0x%02x failed: %s" % (cmd, P.STATUS_NAMES.get(r[0], "status %d" % r[0])))
        return r[1:]

    def next_event(self, timeout: float = 0.0):
        """The next event, or None after `timeout` seconds."""
        end = time.monotonic() + timeout
        while not self.events_q:
            if time.monotonic() >= end:
                return None
            self._pump()
        return self.events_q.popleft()

    def events(self, duration: Optional[float] = None) -> Iterator:
        """Generator of events until `duration` seconds have passed (forever if None)."""
        end = None if duration is None else time.monotonic() + duration
        while end is None or time.monotonic() < end:
            ev = self.next_event(0.1)
            if ev is not None:
                yield ev

    # ---------------------------------------------------------------- commands
    def info(self) -> P.Info:
        self.info_cache = P.Info.parse(self.request(P.CMD_INFO))
        if self.info_cache.protocol_version != P.PROTOCOL_VERSION:
            raise DeviceError("protocol version %d, this tool speaks %d" % (self.info_cache.protocol_version, P.PROTOCOL_VERSION))
        return self.info_cache

    def status(self) -> P.Status:
        return P.Status.parse(self.request(P.CMD_STATUS))

    @staticmethod
    def _flags(os2: bool, os3: bool, detune: bool) -> int:
        return (P.FLAG_OS2 if os2 or os3 else 0) | (P.FLAG_OS3 if os3 else 0) | (P.FLAG_DETUNE if detune else 0)

    @staticmethod
    def _gain(gain) -> int:
        if gain in ("auto", None, P.GAIN_AUTO):
            return P.GAIN_AUTO
        g = int(gain)
        if not 0 <= g <= 3:
            raise ValueError("gain index 0..3 or 'auto'")
        return g

    def start(self, mode: str = "a", gain="auto", os2: bool = False, os3: bool = False, detune: bool = False):
        """Starts sniffing. mode: 'a', 'b', 'dual' or 'auto' (dual with automatic choice of the tag side); gain: 'auto' or index 0..3
        (0 = x2, 1 = x1, 2 = x4.3, 3 = x11); os3 (experimental, 40.68 MS/s) implies os2."""
        self.request(P.CMD_START, bytes([P.MODES[mode], self._flags(os2, os3, detune), self._gain(gain)]))

    def set(self, gain="auto", os2: bool = False, os3: bool = False, detune: bool = False):
        self.request(P.CMD_SET, bytes([self._flags(os2, os3, detune), self._gain(gain)]))

    def stop(self):
        self.request(P.CMD_STOP)

    def bootsel(self):
        """Reboots the RP2040 into its USB bootloader (RPI-RP2 drive), no BOOTSEL button needed. The device answers and then disconnects: do not use this Device afterwards."""
        self.request(P.CMD_BOOTSEL)

    def fpga_cfg(self, khz: int = 0, reverse_bits: bool = False, clk_idle_high: bool = False) -> dict:
        """Diagnostics: configures the FPGA once more with DCLK = khz kHz (0 = 10 MHz). Returns what happened: ok, bytes accepted before an error, pin levels, error text."""
        d = self.request(P.CMD_FPGA_CFG, khz.to_bytes(2, "little") + bytes([(1 if reverse_bits else 0) | (2 if clk_idle_high else 0)]), timeout=15.0)
        return {"ok": bool(d[0]), "sent": int.from_bytes(d[1:5], "little"), "nstatus_after_release": d[5], "conf_done_before": d[6], "nstatus_end": d[7], "conf_done_end": d[8] if len(d) > 8 else None, "error": d[9:].decode("utf-8", "replace") if len(d) > 9 else ""}

    def reg_read(self, addr: int) -> int:
        return self.request(P.CMD_REG_READ, bytes([addr]))[0]

    def cap_read(self, start: int, count: int) -> list:
        """Debug sample capture of the FPGA (registers 32..37, gateware/rtl/sample_cap.v): `count` 10 bit samples from ring address `start`, fetched 500 per request."""
        out = []
        while count > 0:
            n = min(count, 500)
            r = self.request(P.CMD_CAP_READ, struct.pack("<HH", start & 0x7FF, n))
            out += [r[2 * i] | (r[2 * i + 1] << 8) for i in range(n)]
            start += n; count -= n
        return out

    def reg_write(self, addr: int, value: int):
        self.request(P.CMD_REG_WRITE, bytes([addr, value]))

    def emu_start(self, uid: bytes, atqa: int = 0, sak: int = 0x20):
        """Starts the card emulation (type A, ISO-DEP). uid: 4 or 7 bytes; atqa as sent on the air (low byte first), 0 = default."""
        if len(uid) not in (4, 7):
            raise ValueError("UID must have 4 or 7 bytes")
        self.request(P.CMD_EMU_START, bytes([len(uid)]) + bytes(uid).ljust(7, b"\x00") + atqa.to_bytes(2, "little") + bytes([sak, 0]))

    def emu_stop(self):
        self.request(P.CMD_EMU_STOP)

    def emu_trace(self, replay: bool = True, clear: bool = False, live: Optional[bool] = None) -> dict:
        """Air interface trace of the emulation (kept in a ring buffer of the device, also while no host is connected). With `replay` the stored frames come back as
        P.EmuTrace events (read them with next_event()); `live` switches the continuous events on or off. Returns {'stored', 'total', 'live'}."""
        act = (1 if replay else 0) | (2 if clear else 0) | (4 if live is True else 0) | (8 if live is False else 0)
        r = self.request(P.CMD_EMU_TRACE, bytes([act]))
        stored, total, lv = struct.unpack("<HIB", r[:7])
        noise = struct.unpack("<I", r[7:11])[0] if len(r) >= 11 else 0
        return {"stored": stored, "total": total, "live": bool(lv), "noise": noise}

    def emu_respond(self, rapdu: bytes):
        self.request(P.CMD_EMU_RESPONSE, bytes(rapdu))
