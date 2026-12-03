# nfcwhisper (host tools)

Python tools for the NFCwhisper sniffer / card emulator. The device has no text console; it is operated only through its binary USB protocol (`docs/usb-protocol.md`), which these tools speak. Needs Python 3.8+ and `pyserial`.

    cd tools/nfcwhisper
    pip install -e .            # or: python -m nfcwhisper ... from this folder (pip install pyserial)

| Command | |
|---|---|
| `nfcwhisper ports` | list NFCwhisper devices (USB VID `0x2E8A`, PID `0x119B`, requested from Raspberry Pi, not confirmed yet; a board with firmware older than 2026-12-03 has the placeholder PID `0x117A`: update it once with `nfcwhisper --port COMx flash ...`) |
| `nfcwhisper info` | protocol, firmware and FPGA versions, features, board id |
| `nfcwhisper status` | state, gain, FIFO level, overflows, protocol evidence counters, RSSI |
| `nfcwhisper bootsel` | reboot the RP2040 into its USB bootloader (BOOTSEL command, or the 1200 baud touch if the firmware does not answer); no button needed |
| `nfcwhisper flash <file.uf2\|file.bin>` | `bootsel`, copy the image to the `RPI-RP2` drive, wait until the device is back (`firmware/build.ps1` writes `firmware/app/build/rfid_sniffer.bin`) |
| `nfcwhisper sniff --mode a\|b\|dual\|auto [--gain auto\|0..3] [--os2] [--os3] [--detune] [--duration s] [--annotate] [--apdu] [--pcap file] [--jsonl file] [--continuous]` | listen to reader and card, print the frames (`--gain`: auto or index 0 = x2, 1 = x1.47 (card side weak, for very strong fields only), 2 = x4.3, 3 = x11); `--annotate` explains every frame, `--apdu` prints only the complete APDU exchanges; optionally write a PCAP file for Wireshark (ISO 14443 link type) and JSON lines (frames with their annotation and the APDU exchanges) |
| `nfcwhisper decode <file.jsonl> [--apdu]` | annotate a recorded JSON lines file offline (the same analysis as `sniff --annotate`) |
| `nfcwhisper emulate <uid hex> [--atqa hex] [--sak hex] [--response hex]` | emulate a type A card (ISO-DEP); every C-APDU is answered with the given R-APDU (default `9000`) |
| `nfcwhisper reg <address> [value]` | read or write an FPGA register (debug) |

`--port COM5` (or `/dev/ttyACM0`) overrides the automatic search. Example:

    nfcwhisper sniff --mode auto --gain auto --pcap session.pcap

Typical use: put the NFCwhisper on the reader's antenna, start `nfcwhisper sniff --apdu`, tap the card. The sniff stops by itself about 1 s after the card
has been removed: once a card has been seen, the reader polls (REQA / WUPA) at least 3 times without an answer for at least 1 s, or there is no traffic
at all for 3 s (reader field off). It never stops before a card was seen. `--continuous` keeps sniffing (several cards in a row, long observations).
The analysis also works when the sniff starts during a session (RATS not seen): a CRC-ok frame that can only be an ISO-DEP block switches it on.

## What is decoded

The firmware delivers frames (the bytes of one transmission with CRC and parity flags). `nfcwhisper/iso14443.py` interprets them, type A and type B:

* **ISO/IEC 14443-3:** REQA / WUPA, ATQA (UID size), anticollision and SELECT per cascade level (BCC check), SAK (card type), HLTA, RATS and ATS (FSC, FWI / FWT, SFGI, CID / NAD, historical bytes), PPS; REQB / WUPB, slot markers, ATQB (PUPI, protocol info, FSC, FWI), ATTRIB (PUPI, FSD, CID) with its answer, HLTB.
* **ISO/IEC 14443-4 (ISO-DEP):** I-, R- and S-blocks, block numbers, chaining in both directions, WTX, DESELECT, retransmission (the same block number again is not added twice).
* **APDUs:** the blocks of a command and of its response are reassembled; `nfcwhisper/apdu.py` splits the command (CLA INS P1 P2, Lc, data, Le; short and extended length) and names it: ISO 7816-4 commands, EMV (GET PROCESSING OPTIONS, GENERATE AC, ...), DESFire native commands (wrapped, CLA 90), well known applications (payment AIDs, PPSE, NFC Forum type 4 tag) and the status word (`SW=9000 OK`, `61xx`, `6Cxx`, `63Cx tries left`, DESFire `91xx`).

Not covered: the content of the data fields (TLV of EMV, NDEF messages, DESFire secure messaging), secure channels (encrypted payload is shown as bytes), MIFARE Classic and other non ISO-DEP protocols (the frames are listed, not interpreted), and frames the sniffer lost (the analysis tolerates gaps but an APDU with a missing block is not reported). The naming is best effort: the same INS can mean something else in a proprietary application.

Frame lines show the time in microseconds since the first frame of the sniff (common time base of type A and B; the same in the PCAP and JSON lines files; the Python API below gives the raw device time since boot), the direction (`R->T` reader to card, `T->R`), the type, the bytes and flags.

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

Tried on the board: sniffing a physical card through a desktop reader (APDU view, automatic stop) and card emulation.
