"""Interpretation of the sniffed frames: ISO/IEC 14443-3 (type A and B: REQA/ATQA, anticollision, SELECT/SAK, RATS/ATS, REQB/ATQB, ATTRIB, HLT, ...) and -4 (ISO-DEP blocks:
I, R, S with chaining, WTX, deselect), the reassembly of the blocks into command and response APDUs and the naming of the commands (nfcwhisper.apdu).

    an = Analyzer()
    for ev in frames:                      # FrameEvent objects in the order of the device
        for item in an.feed(ev):           # Note (one line per frame) and Exchange (a complete APDU command and response)
            print(item)

The analyzer is tolerant: frames lost by the sniffer or with a CRC error are annotated and do not stop it; the state is reset by a new REQA / WUPA / REQB / WUPB, RATS, ATTRIB, DESELECT
or a silence of more than `idle_timeout` seconds. It follows the standard: block numbers, chaining, retransmission (same block number twice), WTX."""
from dataclasses import dataclass, field
from typing import List, Optional

from . import apdu as A
from .protocol import FL_FRAMING_ERR, FL_PARITY_ERR, FrameEvent, SAMPLES_PER_US


def crc_a(data: bytes) -> int:
    """CRC_A of ISO/IEC 14443-3 (polynomial 0x8408 reflected, initial value 0x6363)."""
    c = 0x6363
    for b in data:
        b ^= c & 0xFF
        b ^= (b << 4) & 0xFF
        c = (c >> 8) ^ (b << 8) ^ (b << 3) ^ (b >> 4)
    return c & 0xFFFF


def crc_b(data: bytes) -> int:
    """CRC_B of ISO/IEC 14443-3 (CRC-16/X-25: initial value 0xFFFF, inverted result)."""
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
    return c ^ 0xFFFF


def append_crc(data: bytes, type_b: bool) -> bytes:
    c = crc_b(data) if type_b else crc_a(data)
    return bytes(data) + bytes([c & 0xFF, c >> 8])


FSC = [16, 24, 32, 40, 48, 64, 96, 128, 256]


def _fsc(code: int) -> int:
    return FSC[code] if code < len(FSC) else 256


def _hex(b: bytes) -> str:
    return b.hex(" ").upper()


SAK_TYPES = {0x00: "NFC Forum type 2 (MIFARE Ultralight / NTAG)", 0x08: "MIFARE Classic 1K", 0x09: "MIFARE Mini", 0x10: "MIFARE Plus 2K (SL2)", 0x11: "MIFARE Plus 4K (SL2)",
             0x18: "MIFARE Classic 4K", 0x20: "ISO 14443-4 (DESFire, MIFARE Plus SL3, NFC type 4, payment card, ...)", 0x28: "ISO 14443-4 with MIFARE Classic 1K emulation (JCOP)",
             0x38: "ISO 14443-4 with MIFARE Classic 4K emulation (JCOP)", 0x01: "TagIt"}


@dataclass
class Note:
    """The annotation of one frame."""
    frame: FrameEvent
    layer: str            # '3' activation / anticollision / ..., '4' ISO-DEP block, '?' not recognised
    text: str

    def __str__(self) -> str:
        return "%s\n%s    L%s: %s" % (self.frame, " " * 13, self.layer, self.text)


@dataclass
class Exchange:
    """A complete APDU exchange (command and response)."""
    t: int                           # start of the first command block, samples
    t_response: int                  # start of the first response block, samples
    command: bytes
    response: bytes
    protocol: str                    # 'A' or 'B'
    parsed: Optional[A.CommandApdu] = None

    @property
    def latency_us(self) -> float:
        return (self.t_response - self.t) / SAMPLES_PER_US

    @property
    def description(self) -> str:
        c = self.parsed or A.parse_command(self.command)
        return "%s\n%s -> %s" % (A.describe_command(c), " " * 13, A.describe_response(c, self.response))

    def __str__(self) -> str:
        return "%12.1f us  APDU (type %s)  C-APDU %s\n%s  R-APDU %s\n%s  %s" % (self.t / SAMPLES_PER_US, self.protocol, _hex(self.command), " " * 13, _hex(self.response), " " * 13, self.description)

    def to_dict(self) -> dict:
        c = self.parsed or A.parse_command(self.command)
        return {"t": self.t, "time_us": self.t / SAMPLES_PER_US, "type": self.protocol, "capdu": self.command.hex(), "rapdu": self.response.hex(), "latency_us": self.latency_us,
                "command": A.describe_command(c), "response": A.describe_response(c, self.response)}


class _Dep:
    """State of the ISO-DEP reassembly."""

    def __init__(self):
        self.r_buf = bytearray()      # command blocks (reader to card)
        self.c_buf = bytearray()      # response blocks (card to reader)
        self.last = {"r": None, "c": None}   # block number of the last block of each side if that was an I-block (else None): the same number again = retransmission
        self.cmd = None               # complete command waiting for the response
        self.cmd_t = 0
        self.rsp_t = 0
        self.r_start = 0


class Analyzer:
    def __init__(self, idle_timeout: float = 5.0):
        self.idle_timeout = idle_timeout
        self.reset()
        self.last_t = None

    def reset(self):
        self.proto = None             # 'A' or 'B' of the card in the field
        self.expect = None            # what the next card frame should be: 'atqa', 'uid', 'sak', 'ats', 'pps', 'atqb', 'attrib', 'hltb', None
        self.cl = 0                   # cascade level of the last anticollision / select
        self.dep_on = False           # ISO-DEP active: the frames are blocks
        self.dep = _Dep()
        self.fsc = 256
        self.cid = None

    # ---------------------------------------------------------------- public
    def feed(self, f: FrameEvent) -> list:
        out = []
        if self.last_t is not None and (f.t - self.last_t) / SAMPLES_PER_US > self.idle_timeout * 1e6:
            self.reset()
        self.last_t = f.t
        if f.type_b != (self.proto == "B") and self.proto is not None and f.reader and self.dep_on:
            self.reset()                                           # the other protocol on the air: the old session is over
        text, layer = self._classify(f, out)
        out.insert(0, Note(f, layer, text))
        return out

    # ---------------------------------------------------------------- layer 3
    def _crc_note(self, f: FrameEvent, needs_crc: bool = True) -> str:
        if needs_crc and not f.crc_ok:
            return " [CRC error]"
        return ""

    def _classify(self, f: FrameEvent, out: list):
        d = f.data
        if f.type_b:
            return self._classify_b(f, d, out)
        return self._classify_a(f, d, out)

    def _classify_a(self, f: FrameEvent, d: bytes, out: list):
        if f.reader:
            if f.nbits == 7 and len(d) == 1:
                if d[0] in (0x26, 0x52):
                    self.reset(); self.proto = "A"; self.expect = "atqa"
                    return ("REQA (request type A)" if d[0] == 0x26 else "WUPA (wake-up type A)"), "3"
                return "short frame %02X" % d[0], "?"
            if len(d) >= 2 and d[0] in (0x93, 0x95, 0x97):
                cl = (d[0] - 0x93) // 2 + 1
                self.cl = cl
                nvb = d[1]
                if nvb == 0x70 and len(d) == 9:
                    self.expect = "sak"
                    ct = " (cascade tag 88: the UID continues)" if d[2] == 0x88 else ""
                    ok = "" if d[6] == (d[2] ^ d[3] ^ d[4] ^ d[5]) else " [BCC wrong]"
                    return "SELECT cascade level %d, UID part %s BCC %02X%s%s%s" % (cl, _hex(d[2:6]), d[6], ct, ok, self._crc_note(f)), "3"
                self.expect = "uid"
                return "ANTICOLLISION cascade level %d, NVB %02X (%d valid bits)%s" % (cl, nvb, ((nvb >> 4) - 2) * 8 + (nvb & 0xF), (", UID part " + _hex(d[2:])) if len(d) > 2 else ""), "3"
            if len(d) == 4 and d[0] == 0x50 and d[1] == 0x00:
                self.expect = None; self.dep_on = False
                return "HLTA (halt)" + self._crc_note(f), "3"
            if len(d) == 4 and d[0] == 0xE0:
                self.dep_on = False; self.dep = _Dep(); self.expect = "ats"
                self.cid = d[1] & 0x0F
                return "RATS (request for answer to select), FSD %d bytes, CID %d%s" % (_fsc(d[1] >> 4), d[1] & 0x0F, self._crc_note(f)), "3"
            if len(d) in (5, 6) and (d[0] & 0xF0) == 0xD0 and d[1] == 0x11:
                self.expect = "pps"
                return "PPS request, CID %d, PPS0 %02X%s" % (d[0] & 0x0F, d[1], (" PPS1 %02X" % d[2]) if len(d) == 6 else "") + self._crc_note(f), "3"
            if self.dep_on or self._looks_like_block(f, d):
                return self._block(f, d, out)
            return "frame %s" % _hex(d), "?"
        # card to reader
        e, self.expect = self.expect, None
        if e == "atqa" and len(d) == 2:
            size = {0: "single (4 bytes)", 1: "double (7 bytes)", 2: "triple (10 bytes)"}.get((d[0] >> 6) & 3, "?")
            ac = d[0] & 0x1F
            return "ATQA %s: UID size %s, bit frame anticollision %02X, proprietary %02X" % (_hex(d), size, ac, d[1]), "3"
        if e == "uid" and len(d) == 5:
            ok = "" if d[4] == (d[0] ^ d[1] ^ d[2] ^ d[3]) else " [BCC wrong]"
            return "UID part %s BCC %02X%s%s" % (_hex(d[:4]), d[4], ok, "  (cascade tag: the UID continues)" if d[0] == 0x88 else ""), "3"
        if e == "sak" and len(d) == 3:
            sak = d[0]
            if sak & 0x04:
                return "SAK %02X: UID not complete, next cascade level%s" % (sak, self._crc_note(f)), "3"
            typ = SAK_TYPES.get(sak & 0x7B, SAK_TYPES.get(sak, "unknown type"))
            return "SAK %02X: UID complete, %s%s" % (sak, typ, self._crc_note(f)), "3"
        if e == "ats" and len(d) >= 3:
            return self._ats(f, d)
        if e == "pps" and len(d) == 3:
            return "PPS response%s" % self._crc_note(f), "3"
        if self.dep_on or self._looks_like_block(f, d):
            return self._block(f, d, out)
        return "frame %s" % _hex(d), "?"

    def _ats(self, f: FrameEvent, d: bytes):
        tl = d[0]
        t = "ATS %s: " % _hex(d[:-2])
        if tl != len(d) - 2:
            t += "TL %d does not match the length; " % tl
        info = ["FSC %d bytes" % _fsc(d[1] & 0x0F if len(d) > 2 else 0)] if len(d) > 2 else []
        i = 2
        t0 = d[1] if len(d) > 2 else 0
        fwi = 4
        if t0 & 0x10 and i < len(d) - 2:
            info.append("TA %02X (%s)" % (d[i], "106 kbit/s only" if d[i] == 0 else "higher bit rates"))
            i += 1
        if t0 & 0x20 and i < len(d) - 2:
            fwi, sfgi = d[i] >> 4, d[i] & 0xF
            info.append("FWI %d (FWT %.0f us), SFGI %d" % (fwi, 302.0 * (1 << fwi), sfgi))
            i += 1
        if t0 & 0x40 and i < len(d) - 2:
            info.append("TC %02X (%sCID, %sNAD)" % (d[i], "" if d[i] & 2 else "no ", "" if d[i] & 1 else "no "))
            i += 1
        hist = d[i:-2]
        if hist:
            info.append("historical bytes %s%s" % (_hex(hist), (" = '%s'" % hist.decode("ascii")) if hist.isascii() and hist.decode("ascii").isprintable() and len(hist) > 2 else ""))
        self.fsc = _fsc(t0 & 0x0F)
        self.dep_on = True
        self.proto = "A"
        self.dep = _Dep()
        return t + ", ".join(info) + self._crc_note(f), "3"

    def _classify_b(self, f: FrameEvent, d: bytes, out: list):
        if f.reader:
            if len(d) == 5 and d[0] == 0x05:
                self.reset(); self.proto = "B"; self.expect = "atqb"
                wup = d[2] & 0x08
                n = (1 << (d[2] & 7)) if (d[2] & 7) <= 4 else 0
                return "%s, AFI %02X, %s, %d slot(s)%s" % ("WUPB (wake-up type B)" if wup else "REQB (request type B)", d[1], "extended ATQB" if d[2] & 0x10 else "basic ATQB", n, self._crc_note(f)), "3"
            if len(d) == 3 and (d[0] & 0x0F) == 0x05 and (d[0] >> 4) != 0:
                self.proto = "B"; self.expect = "atqb"
                return "slot marker %d%s" % (d[0] >> 4, self._crc_note(f)), "3"
            if len(d) >= 11 and d[0] == 0x1D:
                p2, p3, p4 = d[6], d[7], d[8]
                self.fsc = _fsc(p2 & 0x0F)
                self.cid = p4 & 0x0F
                self.expect = "attrib"
                hl = d[9:-2]
                return "ATTRIB, PUPI %s, FSD %d bytes, protocol type %s, CID %d%s%s" % (_hex(d[1:5]), _fsc(p2 & 0x0F), "ISO-DEP" if (p3 & 0x0F) == 1 else "%X" % (p3 & 0x0F), p4 & 0x0F,
                                                                                    (", higher layer info " + _hex(hl)) if hl else "", self._crc_note(f)), "3"
            if len(d) == 7 and d[0] == 0x50:
                self.expect = "hltb"
                return "HLTB (halt), PUPI %s%s" % (_hex(d[1:5]), self._crc_note(f)), "3"
            if self.dep_on or self._looks_like_block(f, d):
                return self._block(f, d, out)
            return "frame %s" % _hex(d), "?"
        e, self.expect = self.expect, None
        if e == "atqb" and len(d) in (12, 14) and d[0] == 0x50:
            pi = d[9:12]
            fsci = pi[1] >> 4
            fwi = pi[2] >> 4
            return "ATQB, PUPI %s, application data %s, max frame %d bytes, protocol type %s, FWI %d (FWT %.0f us), %sCID, %sNAD%s" % (
                _hex(d[1:5]), _hex(d[5:9]), _fsc(fsci), "ISO-DEP" if pi[1] & 1 else "%X" % (pi[1] & 0xF), fwi, 302.0 * (1 << fwi),
                "" if pi[2] & 1 else "no ", "" if pi[2] & 2 else "no ", self._crc_note(f)), "3"
        if e == "attrib" and len(d) == 3:
            self.dep_on = True; self.proto = "B"; self.dep = _Dep()
            return "ATTRIB answer, MBLI %d, CID %d%s" % (d[0] >> 4, d[0] & 0xF, self._crc_note(f)), "3"
        if e == "hltb" and len(d) == 3:
            return "HLTB answer%s" % self._crc_note(f), "3"
        if self.dep_on:
            return self._block(f, d, out)
        return "frame %s" % _hex(d), "?"

    # ---------------------------------------------------------------- layer 4: ISO-DEP blocks
    def _looks_like_block(self, f: FrameEvent, d: bytes) -> bool:
        """The sniff started during a session (RATS / ATTRIB not seen): take a CRC-ok frame that can only be an ISO-DEP block as the start of ISO-DEP.
        I-block PCB 02/03/12/13 (+ CID/NAD bits) with INF; R-block A2/A3/B2/B3 and S-block C2/F2 only with their exact length (an Ultralight WRITE
        also starts with A2, but is 8 bytes long)."""
        if not f.crc_ok or len(d) < 3:
            return False
        pcb, n = d[0], len(d) - 2 - (1 if d[0] & 0x08 else 0)
        if (pcb & 0xE2) == 0x02 and not pcb & 0x20 and n >= 2:
            ok = True
        elif (pcb & 0xE6) == 0xA2 and not pcb & 0x04:
            ok = n == 1
        elif (pcb & 0xF7) in (0xC2, 0xF2):
            ok = n == (2 if (pcb & 0x30) == 0x30 else 1)
        else:
            ok = False
        if ok:
            self.dep_on = True; self.dep = _Dep(); self.proto = "B" if f.type_b else "A"
        return ok

    def _block(self, f: FrameEvent, d: bytes, out: list):
        if len(d) < 3:
            return "frame %s (too short for an ISO-DEP block)" % _hex(d), "?"
        body = d[:-2]
        pcb = body[0]
        i = 1
        crc = self._crc_note(f)
        dep = self.dep
        proto = "B" if f.type_b else "A"
        who = "reader" if f.reader else "card"
        if (pcb & 0xE2) == 0x02:                                   # I-block
            chain = bool(pcb & 0x10)
            bn = pcb & 1
            cid = nad = None
            if pcb & 0x08 and i < len(body):
                cid = body[i]; i += 1
            if pcb & 0x04 and i < len(body):
                nad = body[i]; i += 1
            inf = body[i:]
            txt = "I-block bn=%d%s, %d bytes INF%s%s%s" % (bn, ", chaining" if chain else "", len(inf), (", CID %d" % (cid & 0x0F)) if cid is not None else "", (", NAD %02X" % nad) if nad is not None else "", crc)
            if not f.crc_ok:                                       # bit errors: the bytes cannot be trusted, so they are not added to an APDU (a retransmission may follow)
                return txt + "  (not used for the APDU)", "4"
            side = "r" if f.reader else "c"
            if dep.last[side] == bn:
                txt += "  (retransmission, ignored for the APDU)"
                return txt, "4"
            dep.last[side] = bn
            buf = dep.r_buf if f.reader else dep.c_buf
            if f.reader and not buf:
                dep.r_start = f.t
            if not f.reader and not buf and dep.rsp_t == 0:
                dep.rsp_t = f.t
            buf += inf
            if not chain:
                if f.reader:
                    dep.cmd = bytes(buf)
                    dep.cmd_t = dep.r_start
                    dep.rsp_t = 0
                    buf.clear()
                    txt += "\n%sC-APDU %s" % (" " * 13, A.describe_command(A.parse_command(dep.cmd)))
                else:
                    rsp = bytes(buf)
                    buf.clear()
                    if dep.cmd is not None:
                        ex = Exchange(dep.cmd_t, dep.rsp_t or f.t, dep.cmd, rsp, proto, A.parse_command(dep.cmd))
                        out.append(ex)
                        txt += "\n%sR-APDU %s" % (" " * 13, A.describe_response(ex.parsed, rsp))
                    else:
                        txt += "\n%sR-APDU without a command (the command was not seen): %s" % (" " * 13, _hex(rsp))
                    dep.cmd = None
                    dep.rsp_t = 0
            return txt, "4"
        dep.last["r" if f.reader else "c"] = None                   # an R- or S-block: a following I-block with the same number is not a retransmission
        if (pcb & 0xE6) == 0xA2:                                   # R-block
            nak = bool(pcb & 0x10)
            if pcb & 0x08 and i < len(body):
                i += 1
            return "R(%s) bn=%d%s%s" % ("NAK" if nak else "ACK", pcb & 1, " (the %s asks for the block again)" % who if nak else " (the %s acknowledges the chained block, send the next one)" % who, crc), "4"
        if (pcb & 0xC7) == 0xC2:                                   # S-block
            kind = (pcb >> 4) & 3
            if pcb & 0x08 and i < len(body):
                i += 1
            if kind == 0:
                if f.reader:
                    txt = "S(DESELECT) request%s" % crc
                else:
                    txt = "S(DESELECT) response%s" % crc
                    self.dep_on = False
                    self.dep = _Dep()
                return txt, "4"
            if kind == 3:
                wtxm = body[i] & 0x3F if i < len(body) else 0
                return "S(WTX) %s, WTXM %d%s" % ("request: the card needs more time" if not f.reader else "response", wtxm, crc), "4"
            return "S-block %02X%s" % (pcb, crc), "4"
        return "block %s (PCB %02X not recognised)%s" % (_hex(body), pcb, crc), "?"



class PresenceTracker:
    """Decides from the sniffed traffic when the card has left the field (or the session is over), so a sniff can stop by itself.
    While a card is there, the reader keeps the session going (presence checks such as R(ACK) every ~0.2 s with the ACR122) and the card answers. When
    the card is gone the reader falls back to polling (REQA / WUPA) and nobody answers. Rule: a card frame was seen, and since the last card frame at
    least MIN_GAP seconds and at least MIN_POLLS unanswered polls have passed. A single unanswered frame is not enough (the sniffer misses a card answer
    now and then; ATQA is short and decodes reliably). Note: after HLTA a card that is still in the field stays silent to REQA (only WUPA wakes it); this
    then counts as the end of the session too. idle() covers readers that switch the field off: no frames at all for IDLE seconds after a card."""
    MIN_GAP, MIN_POLLS, IDLE = 1.0, 3, 3.0

    ATQA_MAX_US = 1000              # an ATQA starts about 90 us after the end of REQA / WUPA (frame times are start times)

    def __init__(self):
        self.card_seen = False
        self.last_card_t = None
        self.polls = 0
        self.last_poll_t = None

    def _card_frame(self, f: FrameEvent) -> bool:
        """A frame that really comes from a card. Noise sometimes decodes as a short card frame (with parity / framing errors), so: no parity or
        framing error, and either a correct CRC (at least 3 bytes) or an ATQA (16 bits, no CRC) right after a REQA / WUPA."""
        if f.flags & (FL_PARITY_ERR | FL_FRAMING_ERR):
            return False
        if f.crc_ok and len(f.data) >= 3:
            return True
        return (not f.type_b and f.nbits == 16 and len(f.data) == 2 and self.last_poll_t is not None
                and 0 < (f.t - self.last_poll_t) / SAMPLES_PER_US < self.ATQA_MAX_US)

    def feed(self, f: FrameEvent):
        """Returns a reason (text) when the card is considered gone, else None."""
        if not f.reader:
            if self._card_frame(f):
                self.card_seen = True; self.last_card_t = f.t; self.polls = 0
            return None
        is_reqa = not f.type_b and f.nbits == 7 and len(f.data) == 1 and f.data[0] in (0x26, 0x52)
        self.last_poll_t = f.t if is_reqa else None
        if not self.card_seen:
            return None
        if is_reqa or (f.type_b and f.crc_ok and len(f.data) == 5 and f.data[0] == 0x05):
            self.polls += 1
            gap = (f.t - self.last_card_t) / SAMPLES_PER_US / 1e6
            if self.polls >= self.MIN_POLLS and gap >= self.MIN_GAP:
                return "card removed: %d polls without an answer, %.1f s since the last card frame" % (self.polls, gap)
        return None

    def idle(self, seconds_without_frames: float):
        if self.card_seen and seconds_without_frames >= self.IDLE:
            return "no traffic for %.0f s after the card (reader field off?)" % seconds_without_frames
        return None

def analyze(frames) -> list:
    """All notes and exchanges of a sequence of FrameEvent objects."""
    an = Analyzer()
    items = []
    for f in frames:
        items += an.feed(f)
    return items
