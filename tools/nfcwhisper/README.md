# nfcwhisper (host tools)

Python tools for the NFCwhisper sniffer / card emulator. The device has no text console; it is operated only through its binary USB protocol (`docs/usb-protocol.md`), which these tools speak. Needs Python 3.8+ and `pyserial`.

    cd tools/nfcwhisper
    pip install -e .            # or: python -m nfcwhisper ... from this folder (pip install pyserial)

| Command | |
|---|---|
| `nfcwhisper ports` | list NFCwhisper devices (USB VID `0x2E8A`, PID `0x117A` = placeholder until the assigned PID is known) |
| `nfcwhisper info` | protocol, firmware and FPGA versions, features, board id |
| `nfcwhisper status` | state, gain, FIFO level, overflows, protocol evidence counters, RSSI |
| `nfcwhisper sniff --mode a\|b\|dual\|auto [--gain auto\|0..3] [--os2] [--os3] [--detune] [--duration s] [--pcap file] [--jsonl file]` | listen to reader and card, print the frames, optionally write a PCAP file for Wireshark (ISO 14443 link type) and JSON lines |
| `nfcwhisper emulate <uid hex> [--atqa hex] [--sak hex] [--response hex]` | emulate a type A card (ISO-DEP); every C-APDU is answered with the given R-APDU (default `9000`) |
| `nfcwhisper reg <address> [value]` | read or write an FPGA register (debug) |

`--port COM5` (or `/dev/ttyACM0`) overrides the automatic search. Example:

    nfcwhisper sniff --mode auto --gain auto --pcap session.pcap

Frame lines show the time in microseconds since the boot of the device (common time base of type A and B), the direction (`R->T` reader to card, `T->R`), the type, the bytes and flags.

## Use as a library

```python
from nfcwhisper import Device, FrameEvent

with Device.open() as dev:               # finds the port by its USB ID
    print(dev.info())
    dev.start("auto", gain="auto")       # a, b, dual, auto
    for ev in dev.events(duration=10):
        if isinstance(ev, FrameEvent):
            print(ev.time_us, ev.reader, ev.data.hex(), ev.crc_ok)
```

`nfcwhisper/protocol.py` is a complete, dependency free description of the wire format (framing, packets, events) and can be ported to other languages (C#, ...); `firmware/usbproto` is the C implementation.

## Tests

    python -m unittest discover -s tests -v

The tests need no hardware: they check the framing against the C code of the firmware (compiled with `gcc` or `python -m ziglang cc`, skipped if no compiler is found), the device class against a fake firmware (`tests/fake_device.py`) and the PCAP writer.

Not tried on a real device yet (the firmware was never run on hardware).
