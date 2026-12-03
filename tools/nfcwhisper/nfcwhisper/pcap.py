"""PCAP export of the sniffed frames for Wireshark (link type LINKTYPE_ISO_14443 = 264, the ISO 14443 dissector).

Record layout (Wireshark epan/dissectors/packet-iso14443.c): a pseudo header of 4 bytes {version = 0, event, length (16 bit big endian) of the payload} followed by the frame bytes.
Events: 0xFE data reader -> card (PCD to PICC), 0xFF data card -> reader, 0xFD field off, 0xFC field on. The frame bytes include the CRC bytes as received.
The file uses the nanosecond pcap format (magic 0xA1B23C4D); the record time is the frame time of the event (13.56 samples per microsecond; `sniff` makes it relative to the first frame)."""
import struct
from . import protocol as P

LINKTYPE_ISO_14443 = 264
EVT_PCD_TO_PICC, EVT_PICC_TO_PCD, EVT_FIELD_OFF, EVT_FIELD_ON = 0xFE, 0xFF, 0xFD, 0xFC


class PcapWriter:
    def __init__(self, path):
        self.f = open(path, "wb")
        self.f.write(struct.pack("<IHHiIII", 0xA1B23C4D, 2, 4, 0, 0, 65535, LINKTYPE_ISO_14443))

    def _record(self, t_samples: int, event: int, data: bytes = b""):
        ns = int(t_samples * 1000 / P.SAMPLES_PER_US)
        body = struct.pack(">BBH", 0, event, len(data)) + data
        self.f.write(struct.pack("<IIII", ns // 1_000_000_000, ns % 1_000_000_000, len(body), len(body)) + body)

    def frame(self, ev: P.FrameEvent):
        self._record(ev.t, EVT_PCD_TO_PICC if ev.reader else EVT_PICC_TO_PCD, ev.data)

    def field(self, t_samples: int, on: bool):
        self._record(t_samples, EVT_FIELD_ON if on else EVT_FIELD_OFF)

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
