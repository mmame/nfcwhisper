"""Tests of the host side: framing (also against the C implementation of the firmware), the device class against a fake firmware, the PCAP writer.
Run from tools/nfcwhisper:  python -m unittest discover -s tests -v"""
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from nfcwhisper import protocol as P            # noqa: E402
from nfcwhisper.device import Device, DeviceError   # noqa: E402
from nfcwhisper.pcap import PcapWriter          # noqa: E402
from fake_device import FakeTransport           # noqa: E402

FIRMWARE = os.path.join(HERE, "..", "..", "..", "firmware")


class Framing(unittest.TestCase):
    def test_crc_check_value(self):
        self.assertEqual(P.crc16(b"123456789"), 0x29B1)

    def test_cobs_examples(self):
        self.assertEqual(P.cobs_encode(b"\x00"), b"\x01\x01")
        self.assertEqual(P.cobs_encode(b"\x11\x22\x00\x33"), b"\x03\x11\x22\x02\x33")
        for n in (0, 1, 253, 254, 255, 256, 508, 509, 1200):
            for fill in (0, 1, 7):
                d = bytes([fill]) * n
                self.assertEqual(P.cobs_decode(P.cobs_encode(d)), d)
                self.assertNotIn(0, P.cobs_encode(d))

    def test_roundtrip_random(self):
        rnd = random.Random(1)
        p = P.Parser()
        for _ in range(300):
            n = rnd.randrange(0, 400)
            data = bytes(rnd.choice((0, rnd.randrange(256))) for _ in range(n))
            t = rnd.randrange(1, 0x80)
            got = p.feed(P.pack(t, data))
            self.assertEqual(got, [(t, data)])

    def test_resync_and_damage(self):
        rnd = random.Random(2)
        p = P.Parser()
        good = P.pack(0x41, b"hello")
        for _ in range(500):
            w = bytearray(P.pack(0x40, bytes(rnd.randrange(256) for _ in range(30))))
            at = rnd.randrange(len(w) - 1)
            w[at] ^= 1 << rnd.randrange(8)
            if w[at] != 0:
                self.assertEqual(p.feed(bytes(w)), [])           # a damaged packet is dropped
            self.assertEqual(p.feed(good), [(0x41, b"hello")])     # and the next one is fine
        self.assertGreater(p.bad, 0)
        self.assertEqual(P.Parser().feed(b"\x00\x00" + good), [(0x41, b"hello")])    # empty packets are ignored

    def test_split_reads(self):
        p = P.Parser()
        w = P.pack(0x40, bytes(range(1, 200))) + P.pack(0x45, b"x")
        out = []
        for i in range(0, len(w), 7):
            out += p.feed(w[i:i + 7])
        self.assertEqual([t for t, _ in out], [0x40, 0x45])

    def test_against_c(self):
        """The firmware code (firmware/usbproto) packs a set of packets; the Python side must produce the same bytes and decode them."""
        src = [os.path.join(FIRMWARE, "test", "test_usbproto.c"), os.path.join(FIRMWARE, "usbproto", "usbproto.c")]
        cc = shutil.which("gcc") or shutil.which("cc")
        cmd = [cc] if cc else [sys.executable, "-m", "ziglang", "cc"]
        tmp = tempfile.mkdtemp()
        exe = os.path.join(tmp, "t.exe")
        try:
            r = subprocess.run(cmd + ["-O1", "-I" + os.path.join(FIRMWARE, "usbproto")] + src + ["-o", exe], capture_output=True, text=True)
        except OSError as e:
            self.skipTest("no C compiler: %s" % e)
        if r.returncode != 0:
            self.skipTest("no usable C compiler: %s" % r.stderr[:200])
        out = subprocess.run([exe, "--emit"], capture_output=True, text=True, check=True).stdout.split("\n")
        n = 0
        for line in out:
            if not line.strip():
                continue
            parts = line.split(" ")
            ptype, payload, wire = int(parts[0], 16), bytes.fromhex(parts[1]), bytes.fromhex(parts[2])
            self.assertEqual(P.pack(ptype, payload), wire, "packet type %02x, %d bytes" % (ptype, len(payload)))
            self.assertEqual(P.Parser().feed(wire), [(ptype, payload)])
            n += 1
        self.assertGreater(n, 50)
        r = subprocess.run([exe], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeTransport()
        self.dev = Device(self.fake)

    def test_info_status(self):
        i = self.dev.info()
        self.assertEqual((i.protocol_version, i.firmware_version, i.fpga_id, i.fpga_version), (P.PROTOCOL_VERSION, (1, 0), 0xA5, 10))
        self.assertIn("card emulation", i.feature_names)
        self.assertEqual(i.board_id, "0102030405060708")
        s = self.dev.status()
        self.assertEqual((s.state, s.rssi), (0, 1234))

    def test_start_stop_and_frames(self):
        self.dev.start("dual", gain=2, os3=True, detune=True)
        self.assertEqual(self.fake.log[-1], (P.CMD_START, bytes([2, 7, 2])))        # os3 implies os2: flags 1 | 2 | 4
        self.assertEqual(self.dev.status().state, 1)
        self.fake.frame(13560000, True, False, P.FL_SHORT, b"\x26", nbits=7)
        self.fake.frame(13560000 + 13560, False, False, P.FL_CRC_OK, bytes.fromhex("0400"))
        self.fake.event(P.EVT_OVERFLOW, struct.pack("<I", 1))
        self.fake.event(P.EVT_GAIN, struct.pack("<BBH", 3, 1, 900))
        evs = list(self.dev.events(0.3))
        self.assertEqual(len(evs), 4)
        f = evs[0]
        self.assertTrue(f.reader and not f.type_b and f.nbits == 7 and f.data == b"\x26")
        self.assertAlmostEqual(f.time_us, 1e6, delta=1)
        self.assertTrue(evs[1].crc_ok and abs(evs[1].time_us - 1001000) < 1)
        self.assertEqual(evs[2].count, 1)
        self.assertEqual((evs[3].gain, evs[3].agc, evs[3].rssi), (3, True, 900))
        self.dev.stop()
        self.assertEqual(self.dev.status().state, 0)

    def test_errors(self):
        with self.assertRaises(ValueError):
            self.dev.start("a", gain=7)
        with self.assertRaises(DeviceError):
            self.dev.set()                       # not sniffing: wrong state
        with self.assertRaises(DeviceError):
            self.dev.emu_respond(b"\x90\x00")    # nothing pending
        bad = Device(FakeTransport(fpga_ok=False))
        bad.info()
        with self.assertRaises(DeviceError):
            bad.start("a")

    def test_events_interleaved_with_responses(self):
        self.dev.start("a")
        self.fake.frame(100, True, False, 0, b"\x93\x20")
        self.assertEqual(self.dev.reg_read(4), 0xA5)           # the frame arrives while the request waits: it must stay queued
        ev = self.dev.next_event(0.2)
        self.assertEqual(ev.data, b"\x93\x20")

    def test_emulation(self):
        self.dev.emu_start(bytes.fromhex("08aabbcc"), sak=0x20)
        c = self.fake.log[-1]
        self.assertEqual(c[0], P.CMD_EMU_START)
        self.assertEqual(c[1][0], 4)
        self.assertEqual(c[1][1:5], bytes.fromhex("08aabbcc"))
        self.fake.event(P.EVT_EMU_STATE, b"\x01")
        self.fake.emu_pending = True
        self.fake.event(P.EVT_EMU_APDU, bytes.fromhex("00a4040007a0000000041010"))
        evs = list(self.dev.events(0.2))
        self.assertEqual(evs[0].name, "field on")
        self.assertEqual(evs[1].apdu, bytes.fromhex("00a4040007a0000000041010"))
        self.dev.emu_respond(bytes.fromhex("9000"))
        with self.assertRaises(ValueError):
            self.dev.emu_start(b"\x01\x02\x03")


class Pcap(unittest.TestCase):
    def test_file(self):
        path = os.path.join(tempfile.mkdtemp(), "t.pcap")
        with PcapWriter(path) as w:
            w.frame(P.FrameEvent(13560000, True, False, P.FL_SHORT, 7, b"\x26"))
            w.frame(P.FrameEvent(13560000 + 1356, False, False, P.FL_CRC_OK, 16, b"\x04\x00"))
            w.field(2 * 13560000, False)
        d = open(path, "rb").read()
        magic, vmaj, vmin, _, _, snap, link = struct.unpack("<IHHiIII", d[:24])
        self.assertEqual((magic, vmaj, vmin, link), (0xA1B23C4D, 2, 4, 264))
        recs, o = [], 24
        while o < len(d):
            sec, ns, cap, orig = struct.unpack("<IIII", d[o:o + 16])
            body = d[o + 16:o + 16 + cap]
            recs.append((sec, ns, body))
            o += 16 + cap
        self.assertEqual(len(recs), 3)
        self.assertEqual(recs[0][:2], (1, 0))
        self.assertEqual(recs[0][2], bytes([0, 0xFE, 0, 1, 0x26]))              # reader -> card, 1 byte, length big endian
        self.assertEqual(recs[1][:2], (1, 100000))                              # 1356 samples = 100 us
        self.assertEqual(recs[1][2], bytes([0, 0xFF, 0, 2, 4, 0]))
        self.assertEqual(recs[2][2], bytes([0, 0xFD, 0, 0]))


if __name__ == "__main__":
    unittest.main()


class TestFlash(unittest.TestCase):
    def test_uf2_family_and_layout(self):
        from nfcwhisper import flash as F
        u = F.bin_to_uf2(bytes(range(256)) * 3 + b"xyz")
        self.assertEqual(F.uf2_check(u), 4)
        self.assertEqual(F.RP2040_FAMILY, 0xE48BFF56)          # value written by `picotool uf2 convert`; a wrong id is silently ignored by the ROM
        import struct
        self.assertEqual(struct.unpack_from("<IIIIIIII", u, 512)[3:], (0x10000100, 256, 1, 4, 0xE48BFF56))

    def test_bootsel_command_id(self):
        self.assertEqual(P.CMD_BOOTSEL, 0x06)
