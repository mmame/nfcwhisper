"""NFCwhisper USB protocol: framing (COBS + CRC-16), packet types and the decoding of responses and events. See docs/usb-protocol.md.
Pure Python, no dependency; the byte level is checked against the C implementation in firmware/usbproto by tests/test_protocol.py."""
import struct
from dataclasses import dataclass
from typing import List, Tuple

PROTOCOL_VERSION = 2          # 2: FRAME len u16
MAX_PAYLOAD = 1200
SAMPLES_PER_US = 13.56          # the time base of the frames is the 13.56 MHz sample clock

# commands (host -> device); the response type is the command | 0x80
CMD_INFO, CMD_START, CMD_STOP, CMD_STATUS, CMD_SET, CMD_BOOTSEL, CMD_FPGA_CFG = 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07
CMD_REG_READ, CMD_REG_WRITE = 0x10, 0x11
CMD_EMU_START, CMD_EMU_STOP, CMD_EMU_RESPONSE, CMD_EMU_TRACE = 0x20, 0x21, 0x22, 0x23
CMD_CAP_READ = 0x12
RSP_FLAG = 0x80
# events (device -> host)
EVT_FRAME, EVT_EMU_APDU, EVT_EMU_STATE, EVT_GAIN, EVT_OVERFLOW, EVT_TEXT, EVT_EMU_TRACE = 0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46

STATUS_NAMES = {0: "ok", 1: "bad argument", 2: "wrong state", 3: "not supported", 4: "hardware error"}
MODES = {"a": 0, "b": 1, "dual": 2, "auto": 3}          # auto = dual with automatic choice of the tag side
FLAG_OS2, FLAG_OS3, FLAG_DETUNE = 1, 2, 4
GAIN_AUTO = 0xFF
FEATURES = {1: "type A", 2: "type B", 4: "dual", 8: "card emulation", 16: "oversampling x2", 32: "oversampling x3", 64: "detune switch", 128: "bootloader command"}

# frame flags (firmware/proto/proto.h)
FL_CRC_OK, FL_PARITY_ERR, FL_SHORT, FL_FRAMING_ERR, FL_TRUNCATED, FL_NO_CRC = 1, 2, 4, 8, 16, 32


class ProtocolError(Exception):
    pass


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, no reflection, no final XOR."""
    c = 0xFFFF
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def cobs_encode(data: bytes) -> bytes:
    out = bytearray([0])
    code_at, code = 0, 1
    for b in data:
        if b == 0:
            out[code_at] = code
            code_at = len(out)
            out.append(0)
            code = 1
        else:
            out.append(b)
            code += 1
            if code == 0xFF:
                out[code_at] = code
                code_at = len(out)
                out.append(0)
                code = 1
    out[code_at] = code
    return bytes(out)


def cobs_decode(data: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        code = data[i]
        i += 1
        if code == 0:
            raise ProtocolError("zero byte inside a COBS block")
        for _ in range(code - 1):
            if i >= n or data[i] == 0:
                raise ProtocolError("truncated COBS block")
            out.append(data[i])
            i += 1
        if code != 0xFF and i < n:
            out.append(0)
    return bytes(out)


def pack(ptype: int, payload: bytes = b"") -> bytes:
    """Wire form of one packet: COBS(type | payload | crc16 low byte first) + 0x00."""
    if len(payload) > MAX_PAYLOAD:
        raise ProtocolError("payload too long")
    raw = bytes([ptype]) + bytes(payload)
    raw += struct.pack("<H", crc16(raw))
    return cobs_encode(raw) + b"\x00"


class Parser:
    """Feed the bytes read from the serial port; feed() returns the list of (type, payload) of all complete packets with a valid CRC.
    Garbage and packets with a bad CRC are dropped (counted in .bad), the parser resynchronises at the next zero byte."""

    def __init__(self):
        self.buf = bytearray()
        self.bad = 0

    def feed(self, data: bytes) -> List[Tuple[int, bytes]]:
        out = []
        limit = MAX_PAYLOAD + 3 + (MAX_PAYLOAD + 3) // 254 + 2
        for b in data:
            if b != 0:
                self.buf.append(b)
                if len(self.buf) > limit:
                    self.buf.clear()
                    self.bad += 1
                continue
            if not self.buf:
                continue
            raw, self.buf = bytes(self.buf), bytearray()
            try:
                dec = cobs_decode(raw)
            except ProtocolError:
                self.bad += 1
                continue
            if len(dec) < 3 or crc16(dec[:-2]) != struct.unpack("<H", dec[-2:])[0]:
                self.bad += 1
                continue
            out.append((dec[0], dec[1:-2]))
        return out


# ---------------------------------------------------------------- decoded messages
@dataclass
class Info:
    protocol_version: int
    firmware_version: Tuple[int, int]
    fpga_id: int
    fpga_version: int
    features: int
    board_id: str

    @property
    def feature_names(self) -> List[str]:
        return [n for bit, n in FEATURES.items() if self.features & bit]

    @staticmethod
    def parse(d: bytes) -> "Info":
        if len(d) < 17:
            raise ProtocolError("INFO response too short")
        pv, fw, fid, fver, feat = struct.unpack("<BHBBI", d[:9])
        return Info(pv, (fw >> 8, fw & 0xFF), fid, fver, feat, d[9:17].hex())


@dataclass
class Status:
    state: int            # 0 idle, 1 sniffing, 2 emulating
    mode: int
    flags: int
    gain: int
    agc: bool
    fifo_level: int
    overflows: int
    frames: int
    protocol_flags: int
    a_evidence: int
    b_evidence: int
    gain_lines: int
    clip: int
    rssi: int

    @staticmethod
    def parse(d: bytes) -> "Status":
        if len(d) < 22:
            raise ProtocolError("STATUS response too short")
        st, mode, flags, gain, agc, level, ovf, frames, pf, a, b, gl, clip, rssi = struct.unpack("<BBBBBHIIBBBBBH", d[:22])
        return Status(st, mode, flags, gain, bool(agc), level, ovf, frames, pf, a, b, gl, clip, rssi)


@dataclass
class FrameEvent:
    t: int                # samples of 13.56 MHz since the boot of the device
    reader: bool          # True: reader to card, False: card to reader
    type_b: bool          # False: ISO 14443 A, True: B
    flags: int
    nbits: int
    data: bytes

    @property
    def time_us(self) -> float:
        return self.t / SAMPLES_PER_US

    @property
    def crc_ok(self) -> bool:
        return bool(self.flags & FL_CRC_OK)

    def __str__(self) -> str:
        fl = [n for bit, n in ((FL_PARITY_ERR, "parity"), (FL_SHORT, "short"), (FL_FRAMING_ERR, "framing"), (FL_TRUNCATED, "truncated")) if self.flags & bit]
        return "%12.1f us  %s %s  %s%s%s" % (self.time_us, "R->T" if self.reader else "T->R", "B" if self.type_b else "A", self.data.hex(" "),
                                              "  [crc ok]" if self.crc_ok else "", ("  [" + ",".join(fl) + "]") if fl else "")

    @staticmethod
    def parse(d: bytes) -> "FrameEvent":
        if len(d) < 15:
            raise ProtocolError("frame event too short")
        t, direction, typ, flags, nbits, n = struct.unpack("<QBBBHH", d[:15])
        if len(d) != 15 + n:
            raise ProtocolError("frame event length mismatch")
        return FrameEvent(t, direction == 0, typ == 1, flags, nbits, d[15:])


@dataclass
class EmuApdu:
    apdu: bytes


EMU_STATES = {0: "field off", 1: "field on", 2: "deselected"}


@dataclass
class EmuState:
    state: int

    @property
    def name(self) -> str:
        return EMU_STATES.get(self.state, "state %d" % self.state)


@dataclass
class EmuTrace:
    """One frame on the air seen by the emulating board: from the reader (rx) or what the emulated card modulated (tx)."""
    t_ms: int
    rx: bool
    flags: int
    nbits: int
    data: bytes
    pauses: bytes = b""          # reader frames: spacing between the last pauses in clocks / 4 (13.56 MHz clocks; a bit cell is 128 clocks, so 32 here)

    # flags of a reader frame: bit0 short frame, bit1 parity error, bit2 CRC ok, bit3 handled in hardware, bit4 framing valid, bit5 pause spacing bad, bit6 overflow, bit7 last pause was an X
    # flags of a transmitted frame: bit1 = a parity bit that does not match its byte
    @property
    def problems(self) -> List[str]:
        out = []
        if self.rx:
            if not self.flags & 0x10: out.append("framing invalid")
            if self.flags & 0x20: out.append("pause spacing out of range")
            if self.flags & 0x02: out.append("parity error")
            if self.flags & 0x40: out.append("overflow")
        elif self.flags & 0x02:
            out.append("parity error in the bits sent")
        return out

    @staticmethod
    def parse(d: bytes) -> "EmuTrace":
        if len(d) < 9:
            raise ProtocolError("short trace event")
        t, direction, flags, nbits, n = struct.unpack("<IBBHB", d[:9])
        pts = bytes(d[10 + n:10 + n + d[9 + n]]) if len(d) > 9 + n else b""
        return EmuTrace(t, direction == 0, flags, nbits, bytes(d[9:9 + n]), pts)


@dataclass
class GainEvent:
    gain: int
    agc: bool
    rssi: int


@dataclass
class Overflow:
    count: int


@dataclass
class Text:
    text: str


def parse_event(ptype: int, d: bytes):
    """Decoded event object for an event packet, or None for an unknown type."""
    if ptype == EVT_FRAME:
        return FrameEvent.parse(d)
    if ptype == EVT_EMU_APDU:
        return EmuApdu(bytes(d))
    if ptype == EVT_EMU_STATE and len(d) >= 1:
        return EmuState(d[0])
    if ptype == EVT_GAIN and len(d) >= 4:
        g, agc, rssi = struct.unpack("<BBH", d[:4])
        return GainEvent(g, bool(agc), rssi)
    if ptype == EVT_OVERFLOW and len(d) >= 4:
        return Overflow(struct.unpack("<I", d[:4])[0])
    if ptype == EVT_EMU_TRACE:
        return EmuTrace.parse(d)
    if ptype == EVT_TEXT:
        return Text(d.decode("utf-8", "replace"))
    return None
