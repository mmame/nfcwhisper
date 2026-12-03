"""A stand-in for the firmware at the protocol level (no hardware): answers the commands like firmware/app/main.c and can inject events.
Used as the `transport` of nfcwhisper.Device in the tests."""
import struct
from nfcwhisper import protocol as P


class FakeTransport:
    def __init__(self, fpga_ok=True):
        self.parser = P.Parser()
        self.out = bytearray()          # bytes the host will read
        self.state, self.mode, self.flags, self.gain, self.agc = 0, 0, 0, 0, True
        self.regs = {4: 0xA5, 8: 10}
        self.emu_pending = False
        self.fpga_ok = fpga_ok
        self.log = []                   # (cmd, args) of every command received
        self.closed = False

    # ---- what the Device calls
    def write(self, data: bytes):
        for ptype, payload in self.parser.feed(data):
            self._command(ptype, payload)

    def read(self, n: int) -> bytes:
        b, self.out = bytes(self.out[:n]), self.out[n:]
        return b

    def close(self):
        self.closed = True

    # ---- helpers
    def event(self, ptype: int, payload: bytes):
        self.out += P.pack(ptype, payload)

    def frame(self, t, reader, type_b, flags, data, nbits=None):
        nbits = len(data) * 8 if nbits is None else nbits
        self.event(P.EVT_FRAME, struct.pack("<QBBBHH", t, 0 if reader else 1, 1 if type_b else 0, flags, nbits, len(data)) + data)

    def _rsp(self, cmd, rid, status=0, data=b""):
        self.out += P.pack(cmd | P.RSP_FLAG, bytes([rid, status]) + data)

    def _command(self, cmd, payload):
        rid, a = payload[0], payload[1:]
        self.log.append((cmd, bytes(a)))
        if not self.fpga_ok and cmd not in (P.CMD_INFO, P.CMD_STATUS):
            return self._rsp(cmd, rid, 4)
        if cmd == P.CMD_INFO:
            self._rsp(cmd, rid, 0, struct.pack("<BHBBI", P.PROTOCOL_VERSION, 0x0100, 0xA5 if self.fpga_ok else 0, 10 if self.fpga_ok else 0, 0x7F) + bytes(range(1, 9)))
        elif cmd == P.CMD_START:
            if len(a) != 3 or a[0] > 3 or (a[1] & ~7) or ((a[1] & 2) and not (a[1] & 1)) or (a[2] > 3 and a[2] != 0xFF):
                return self._rsp(cmd, rid, 1)
            self.state, self.mode, self.flags, self.gain, self.agc = 1, a[0], a[1], 0 if a[2] == 0xFF else a[2], a[2] == 0xFF
            self._rsp(cmd, rid)
        elif cmd == P.CMD_STOP or cmd == P.CMD_EMU_STOP:
            self.state = 0
            self.emu_pending = False
            self._rsp(cmd, rid)
        elif cmd == P.CMD_STATUS:
            self._rsp(cmd, rid, 0, struct.pack("<BBBBBHIIBBBBBH", self.state, self.mode, self.flags, self.gain, self.agc, 0, 0, 0, 0, 0, 0, 0, 0, 1234))
        elif cmd == P.CMD_SET:
            if self.state != 1:
                return self._rsp(cmd, rid, 2)
            self.flags, self.gain, self.agc = a[0], 0 if a[1] == 0xFF else a[1], a[1] == 0xFF
            self._rsp(cmd, rid)
        elif cmd == P.CMD_REG_READ:
            self._rsp(cmd, rid, 0, bytes([self.regs.get(a[0], 0)]))
        elif cmd == P.CMD_REG_WRITE:
            self.regs[a[0]] = a[1]
            self._rsp(cmd, rid)
        elif cmd == P.CMD_EMU_START:
            if len(a) != 12 or a[0] not in (4, 7):
                return self._rsp(cmd, rid, 1)
            self.state = 2
            self._rsp(cmd, rid)
        elif cmd == P.CMD_EMU_RESPONSE:
            if self.state != 2 or not self.emu_pending:
                return self._rsp(cmd, rid, 2)
            self.emu_pending = False
            self._rsp(cmd, rid)
        else:
            self._rsp(cmd, rid, 3)
