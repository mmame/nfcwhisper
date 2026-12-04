"""Tests of the frame interpretation (ISO 14443-3 / -4), the APDU reassembly and the command naming with synthetic sessions of type A and type B. Run: python -m unittest discover -s tests -v"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from nfcwhisper import apdu as A                      # noqa: E402
from nfcwhisper import protocol as P                  # noqa: E402
from nfcwhisper.iso14443 import Analyzer, Exchange, Note, PresenceTracker, append_crc, crc_a, crc_b   # noqa: E402

T = [0]


def fe(reader, type_b, data, crc=True, short=False, step_us=500):
    """A frame event as the firmware reports it: data with the CRC bytes, the flags as the firmware sets them."""
    T[0] += int(step_us * P.SAMPLES_PER_US)
    d = append_crc(bytes(data), type_b) if crc else bytes(data)
    flags = (P.FL_CRC_OK if crc else 0) | (P.FL_SHORT if short else 0)
    return P.FrameEvent(T[0], reader, type_b, flags, 7 if short else len(d) * 8, d)


def run(frames):
    an = Analyzer()
    notes, ex = [], []
    for f in frames:
        for it in an.feed(f):
            (notes if isinstance(it, Note) else ex).append(it)
    return notes, ex


def hx(s):
    return bytes.fromhex(s.replace(" ", ""))


class Crc(unittest.TestCase):
    def test_check_values(self):
        self.assertEqual(crc_a(b"\x50\x00"), 0xCD57)       # HLTA
        self.assertEqual(crc_b(b"\x05\x00\x00"), 0xFF71)   # REQB


class TypeA(unittest.TestCase):
    def session(self):
        T[0] = 0
        sel = hx("93 70 08 11 22 33") + bytes([0x08 ^ 0x11 ^ 0x22 ^ 0x33])
        select_cmd = hx("00 A4 04 00 07 A0 00 00 00 04 10 10 00")
        select_rsp = hx("6F 10 84 0E 32 50 41 59 2E 53 59 53 2E 44 44 46 30 31 90 00")
        return [
            fe(True, False, b"\x26", crc=False, short=True),
            fe(False, False, hx("04 00"), crc=False),
            fe(True, False, hx("93 20"), crc=False),
            fe(False, False, hx("08 11 22 33") + bytes([0x08 ^ 0x11 ^ 0x22 ^ 0x33]), crc=False),
            fe(True, False, sel),
            fe(False, False, hx("20")),
            fe(True, False, hx("E0 80")),
            fe(False, False, hx("05 78 80 70 02")),
            fe(True, False, b"\x02" + select_cmd),
            fe(False, False, b"\x02" + select_rsp),
        ], select_cmd, select_rsp

    def test_activation_and_apdu(self):
        frames, cmd, rsp = self.session()
        notes, ex = run(frames)
        texts = [n.text for n in notes]
        self.assertTrue(texts[0].startswith("REQA"))
        self.assertIn("single (4 bytes)", texts[1])
        self.assertIn("ANTICOLLISION cascade level 1", texts[2])
        self.assertIn("UID part 08 11 22 33", texts[3])
        self.assertTrue(texts[4].startswith("SELECT cascade level 1") and "BCC wrong" not in texts[4])
        self.assertIn("UID complete", texts[5])
        self.assertIn("ISO 14443-4", texts[5])
        self.assertIn("RATS", texts[6])
        self.assertIn("FSD 256", texts[6])
        self.assertIn("ATS 05 78 80 70 02", texts[7])
        self.assertIn("FWT 38656 us", texts[7])
        self.assertTrue(texts[8].startswith("I-block bn=0"))
        self.assertEqual([n.layer for n in notes], ["3"] * 8 + ["4"] * 2)
        self.assertEqual(len(ex), 1)
        e = ex[0]
        self.assertEqual((e.command, e.response, e.protocol), (cmd, rsp, "A"))
        self.assertIn("SELECT by DF name (AID) AID A0000000041010 = Mastercard", e.description)
        self.assertIn("SW=9000 OK", e.description)
        self.assertAlmostEqual(e.latency_us, 500, delta=1)
        self.assertEqual(e.to_dict()["capdu"], cmd.hex())

    def test_chaining_wtx_retransmission_deselect(self):
        frames, _, _ = self.session()
        c1, c2 = hx("00 D6 00 00 08 11 22 33 44"), hx("55 66 77 88")
        r1, r2 = hx("AA BB CC"), hx("DD EE 90 00")
        frames += [
            fe(True, False, b"\x13" + c1),                 # reader, bn=1, chaining
            fe(False, False, hx("A3")),                    # R(ACK) bn=1
            fe(True, False, b"\x02" + c2),                 # last block, bn=0
            fe(False, False, hx("F2 0A")),                 # S(WTX) request
            fe(True, False, hx("F2 0A")),                  # S(WTX) response
            fe(False, False, b"\x12" + r1),                # card, bn=0, chaining
            fe(True, False, hx("A3")),                     # R(ACK) bn=1
            fe(False, False, b"\x03" + r2),                # last block, bn=1
            fe(True, False, b"\x03" + hx("00 B0 00 00 04")),   # next command, bn=1
            fe(False, False, hx("B2")),                    # R(NAK) bn=0: the card did not receive... (ignored)
            fe(True, False, b"\x03" + hx("00 B0 00 00 04")),   # repeated (retransmission)
            fe(False, False, b"\x03" + hx("01 02 03 04 90 00")),
            fe(True, False, hx("C2")),                     # DESELECT
            fe(False, False, hx("C2")),
        ]
        notes, ex = run(frames)
        self.assertEqual(len(ex), 3)
        self.assertEqual(ex[1].command, c1 + c2)           # chained command reassembled
        self.assertEqual(ex[1].response, r1 + r2)          # chained response reassembled
        self.assertIn("UPDATE BINARY", ex[1].description)
        self.assertEqual(ex[2].command, hx("00 B0 00 00 04"))
        self.assertEqual(ex[2].response, hx("01 02 03 04 90 00"))
        texts = [n.text for n in notes]
        self.assertTrue(any("retransmission" in t for t in texts))
        self.assertTrue(any("S(WTX) request" in t and "WTXM 10" in t for t in texts))
        self.assertTrue(any("R(NAK)" in t for t in texts))
        self.assertTrue(any("S(DESELECT) request" in t for t in texts))
        self.assertTrue(any("S(DESELECT) response" in t for t in texts))

    def test_errors_do_not_stop_the_analyzer(self):
        frames, cmd, rsp = self.session()
        bad = P.FrameEvent(T[0] + 100, True, False, 0, 16, hx("02 00 00 00"))      # block with a CRC error flag
        an = Analyzer()
        out = []
        for f in frames[:8] + [bad]:
            out += an.feed(f)
        self.assertIn("[CRC error]", out[-1].text)
        junk = P.FrameEvent(T[0] + 200, False, False, 0, 8, b"\x55")
        self.assertEqual(an.feed(junk)[0].layer, "?")                              # a one byte frame is no ISO-DEP block: noted, no exception


class TypeB(unittest.TestCase):
    def test_session(self):
        T[0] = 0
        pupi = hx("DE AD BE EF")
        atqb = hx("50") + pupi + hx("00 00 00 00") + hx("00 81 71")           # protocol info: FSCI 8, ISO-DEP, FWI 7, NAD and CID not supported / supported (bit0)
        attrib = hx("1D") + pupi + hx("00 08 01 00")
        cmd = hx("00 A4 04 00 07 D2 76 00 00 85 01 01 00")
        rsp = hx("6A 82")
        frames = [
            fe(True, True, hx("05 00 00")),
            fe(False, True, atqb),
            fe(True, True, attrib),
            fe(False, True, hx("00")),
            fe(True, True, b"\x02" + cmd),
            fe(False, True, b"\x02" + rsp),
            fe(True, True, hx("50") + pupi),
        ]
        notes, ex = run(frames)
        t = [n.text for n in notes]
        self.assertTrue(t[0].startswith("REQB") and "1 slot" in t[0])
        self.assertIn("ATQB, PUPI DE AD BE EF", t[1])
        self.assertIn("ISO-DEP", t[1])
        self.assertIn("max frame 256 bytes", t[1])
        self.assertIn("ATTRIB, PUPI DE AD BE EF", t[2])
        self.assertIn("ATTRIB answer", t[3])
        self.assertTrue(t[4].startswith("I-block bn=0"))
        self.assertTrue(t[6].startswith("HLTB"))
        self.assertEqual(len(ex), 1)
        e = ex[0]
        self.assertEqual((e.command, e.response, e.protocol), (cmd, rsp, "B"))
        self.assertIn("NFC Forum type 4 tag", e.description)
        self.assertIn("file or application not found", e.description)

    def test_wupb_and_slot_marker(self):
        T[0] = 0
        notes, _ = run([fe(True, True, hx("05 00 08")), fe(True, True, hx("15"))])
        self.assertTrue(notes[0].text.startswith("WUPB"))
        self.assertTrue(notes[1].text.startswith("slot marker 1"))


class Apdu(unittest.TestCase):
    def test_cases(self):
        c = A.parse_command(hx("00 A4 04 00"))
        self.assertEqual((c.case, c.data, c.le), ("1", b"", None))
        c = A.parse_command(hx("00 B0 00 00 00"))
        self.assertEqual((c.case, c.le), ("2", 256))
        c = A.parse_command(hx("00 D6 00 00 03 01 02 03"))
        self.assertEqual((c.case, c.data), ("3", hx("01 02 03")))
        c = A.parse_command(hx("00 A4 04 00 02 01 02 20"))
        self.assertEqual((c.case, c.data, c.le), ("4", hx("01 02"), 32))
        c = A.parse_command(bytes([0x00, 0xD6, 0, 0, 0, 1, 0]) + bytes(256))      # extended: Lc = 256
        self.assertEqual((c.case, len(c.data)), ("3E", 256))
        c = A.parse_command(hx("00 B0 00 00 00 01 00"))
        self.assertEqual((c.case, c.le), ("2E", 256))
        c = A.parse_command(hx("00 A4 04 00 05 01 02"))
        self.assertEqual(c.case, "?")

    def test_names(self):
        d = A.describe_command(A.parse_command(hx("00 A4 00 0C 02 E1 03")))
        self.assertIn("by file ID", d)
        self.assertIn("capability container", d)
        self.assertIn("no response data", d)
        self.assertIn("READ BINARY offset 0", A.describe_command(A.parse_command(hx("00 B0 00 00 0F"))))
        self.assertIn("GET PROCESSING OPTIONS (EMV)", A.describe_command(A.parse_command(hx("80 A8 00 00 02 83 00 00"))))
        self.assertIn("GetVersion (DESFire wrapped)", A.describe_command(A.parse_command(hx("90 60 00 00 00"))))
        self.assertIn("PPSE", A.describe_command(A.parse_command(bytes([0, 0xA4, 4, 0, 14]) + b"2PAY.SYS.DDF01" + b"\x00")))
        self.assertIn("INS 77", A.describe_command(A.parse_command(hx("00 77 00 00"))))

    def test_status_words(self):
        self.assertEqual(A.status_word_text(0x90, 0x00), "OK")
        self.assertIn("5 more bytes", A.status_word_text(0x61, 5))
        self.assertIn("correct Le = 16", A.status_word_text(0x6C, 16))
        self.assertIn("2 tries left", A.status_word_text(0x63, 0xC2))
        self.assertIn("authentication error (DESFire)", A.status_word_text(0x91, 0xAE))
        self.assertEqual(A.status_word_text(0x6A, 0x82), "file or application not found")


class Cli(unittest.TestCase):
    def test_decode_file(self):
        import io, json, tempfile, contextlib
        from nfcwhisper.cli import main
        frames, cmd, rsp = TypeA().session()
        path = os.path.join(tempfile.mkdtemp(), "s.jsonl")
        with open(path, "w") as f:
            for e in frames:
                f.write(json.dumps({"t": e.t, "time_us": e.time_us, "dir": "R" if e.reader else "T", "type": "B" if e.type_b else "A", "flags": e.flags, "nbits": e.nbits, "data": e.data.hex()}) + chr(10))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["decode", path]), 0)
        self.assertIn("REQA (request type A)", out.getvalue())
        self.assertIn("SELECT by DF name (AID) AID A0000000041010 = Mastercard", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["decode", path, "--apdu"])
        self.assertIn("C-APDU " + cmd.hex(" ").upper(), out.getvalue())
        self.assertNotIn("REQA", out.getvalue())


class BadCrc(unittest.TestCase):
    def test_block_with_crc_error_is_not_an_apdu(self):
        """A card answer with a CRC error (a bit flip: 6A 82 seen as 4A 82) must not become an R-APDU; the clean retransmission does."""
        cmd = hx("02 00A4040007A0000000041010")
        fr = [fe(True, False, cmd), fe(False, False, hx("02 4A82"), crc=False), fe(False, False, hx("02 6A82"))]
        notes, ex = run(fr)
        self.assertEqual(len(ex), 1)
        self.assertEqual(ex[0].response, hx("6A82"))
        self.assertIn("not used for the APDU", notes[1].text)


class LateStart(unittest.TestCase):
    def test_apdu_without_rats(self):
        """The sniff starts during a session: the first frames are ISO-DEP blocks, RATS / ATS were not seen."""
        cmd = hx("00A4040007A000000004101000")
        fr = [fe(True, False, hx("B2")), fe(False, False, hx("A3")),              # presence check R(ACK) and the card's R(ACK)
              fe(True, False, hx("02") + cmd), fe(False, False, hx("02 6F 05 84 03 01 02 03 90 00"))]
        notes, ex = run(fr)
        self.assertEqual(len(ex), 1)
        self.assertEqual(ex[0].command, cmd)

    def test_no_iso_dep_from_other_frames(self):
        """An Ultralight WRITE starts with A2 (like an R-block) but is longer: not taken as ISO-DEP."""
        an = Analyzer()
        an.feed(fe(True, False, hx("A2 04 01 02 03 04")))
        self.assertFalse(an.dep_on)


class Presence(unittest.TestCase):
    def _session(self, n_checks, miss_every=0):
        """Activation, then presence checks every 214 ms answered by the card (every miss_every-th answer lost by the sniffer)."""
        fr = [fe(True, False, hx("26"), crc=False, short=True), fe(False, False, hx("0400"), crc=False)]
        for i in range(n_checks):
            fr.append(fe(True, False, hx("B2"), step_us=214000))
            if not (miss_every and i % miss_every == miss_every - 1):
                fr.append(fe(False, False, hx("A3")))
        return fr

    def test_present_card_does_not_stop(self):
        pt = PresenceTracker()
        self.assertTrue(all(pt.feed(f) is None for f in self._session(40, miss_every=5)))

    def test_removed_card_stops(self):
        pt = PresenceTracker()
        for f in self._session(10):
            self.assertIsNone(pt.feed(f))
        polls = [fe(True, False, hx("26"), crc=False, short=True, step_us=150000) for _ in range(12)]
        why = [pt.feed(f) for f in polls]
        first = next(i for i, w in enumerate(why) if w)
        self.assertGreaterEqual(first + 1, 3)                    # at least 3 polls
        self.assertIn("card removed", why[first])
        self.assertTrue(first <= 8)                              # within about 1.3 s

    def test_no_stop_before_a_card(self):
        pt = PresenceTracker()
        self.assertTrue(all(pt.feed(fe(True, False, hx("26"), crc=False, short=True, step_us=150000)) is None for _ in range(30)))
        self.assertIsNone(pt.idle(10))

    def test_noise_is_not_a_card(self):
        """Seen on the bench without a card: noise decoded as card frames with parity / framing errors (one of them 2 bytes long, like an ATQA)."""
        pt = PresenceTracker()
        bad = P.FL_PARITY_ERR | P.FL_FRAMING_ERR
        for i in range(40):
            self.assertIsNone(pt.feed(fe(True, False, hx("26"), crc=False, short=True, step_us=60000)))
            if i % 5 == 2:
                T[0] += int(15000 * P.SAMPLES_PER_US)
                for d in (hx("044169c00488"), hx("2052"), hx("060001")):
                    self.assertIsNone(pt.feed(P.FrameEvent(T[0], False, False, bad, len(d) * 8, d)))
        clean = fe(False, False, hx("2052"), crc=False, step_us=20000)        # 2 clean bytes, but 20 ms after the poll: not an ATQA
        self.assertIsNone(pt.feed(clean))
        self.assertFalse(pt.card_seen)

    def test_idle_after_card(self):
        pt = PresenceTracker()
        for f in self._session(2):
            pt.feed(f)
        self.assertIsNone(pt.idle(1.0))
        self.assertIn("no traffic", pt.idle(3.5))

if __name__ == "__main__":
    unittest.main()
