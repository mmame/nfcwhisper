# NFCwhisper

**Passive ISO 14443 A/B sniffer and type A card emulator, open source hardware.**

NFCwhisper is a card-sized analysis tool for 13.56 MHz (ISO/IEC 14443 type A and B). It listens **passively** to the communication between a card and a reader and forwards the decoded frames of both sides to a PC over USB-C, where the tools explain them (ISO 14443-3 and -4) and reassemble named APDUs. It can also answer a real reader as a **type A card** (load modulation, APDUs handled on the PC). The board never generates an RF field and has no reader mode. The PCB itself is the antenna: a 4-turn spiral coil in ID-1 format.

> **Status: first prototype built and working.** Type A sniffing (22 of 22 APDU exchanges of a payment card captured with correct CRCs) and type A card emulation (321 of 321 detections by the reader) run on the board. Type B sniffing is implemented but not yet tested on the bench.

## What it is for

- Protocol research, debugging and interoperability work with **your own** cards and readers.
- Capturing both directions of a transaction (reader side and tag side) with timestamps on one common time base, as PCAP for Wireshark or as decoded APDUs.
- Prototyping type A card behaviour with the APDUs handled on a PC.
- Use it only on communication you are authorised to analyse. The rules of your country apply.

## Highlights

- **Passive only:** no field generation, no reader mode. Power comes from USB-C.
- **PCB antenna:** 4-turn rectangular spiral, ID-1 card size, tuned with two 0402 capacitors.
- **Analog front end:** diode envelope detector, COS2353SR op-amp stage (VMID buffer and gain), 74HC4052 gain select (x1.47, x2, x4.3, x11), RSSI tap, field comparator, separately filtered analog supply.
- **10-bit ADC:** MS9280 at 13.56 MS/s, parallel to the FPGA, optional oversampling (27.12 MS/s with two samples averaged; an experimental 40.68 MS/s mode above the datasheet maximum). The datasheet gives about 7.7 effective bits at a 2 V span.
- **FPGA:** AGM AG10KL144 (10K LUT, LQFP-144). Sniffer for type A and B with field locked sampling, type A card emulation and the oversampling modes use about 4800 of 10960 LUTs (gateware version 10). The RP2040 loads the bitstream at every power-up (passive serial, 335 kB, about 270 ms), so no configuration flash is needed.
- **RP2040:** USB device, gain control, ISO-DEP card side, FPGA configuration and the SPI link to the FPGA.
- **USB protocol and host tools:** one CDC port with a binary protocol (no text console); a Python tool sniffs, annotates frames, reassembles APDUs with named commands and status words (ISO 7816-4, EMV, DESFire), writes PCAP for Wireshark, decodes recordings and emulates a card.
- **Card emulation (type A):** load modulator with two back-to-back 2N7002, frame delay and bit level in the gateware, ISO 14443-4 and APDUs over USB.
- **Manufacturing friendly:** 4 layers, 0402 passives, GND via stitching, mostly JLCPCB basic parts, BOM and placement file included.

## Block diagram

**Signal path:** PCB coil → LC tank → envelope detector → buffer/gain → 10-bit ADC → FPGA → RP2040 → USB-C → host PC (the load modulator for card emulation sits on the LC tank and is driven by the FPGA).

## Key numbers

| Item | Value |
|---|---|
| Board | 171.2 x 54 mm, 4 layers, corner radius 3.18 mm |
| Carrier | 13.56 MHz, ISO/IEC 14443 type A (106 kbit/s) and B |
| ADC | MS9280, 10 bit (about 7.7 effective bits per datasheet at 2 V), 13.56 MS/s, optional 27.12 MS/s averaging (35 MS/s maximum) |
| FPGA | AGM AG10KL144, about 4800 of 10960 LUTs (gateware version 10) |
| MCU | RP2040 with W25Q16 QSPI flash |
| Antenna | 4-turn PCB spiral, about 2.9 uH (model estimate), C43 6.8 pF (C44 not fitted), switched capacitor C76 |
| Power | USB-C 5 V; AMS1117 regulators for 3.3 V, 1.2 V (FPGA core) and 2.5 V (PLL) |
| Estimated USB current | about 120 to 320 mA (estimate, to be measured) |

## Project status in detail

| Area | State |
|---|---|
| Schematic | done, 6 pages |
| PCB | routed, EasyEDA DRC clean (2026-12-03) |
| Manufacturing files | Gerber, BOM and placement file (JLCPCB format), export of 2026-12-03 with the changes found on the prototype |
| Gateware | version 10, runs on the board (sniffer type A, card emulation type A); type B sniffing checked in the Verilog simulation only |
| Firmware | Pico SDK 2.2, runs on the board |
| USB protocol and host tools | binary protocol, Python tool: sniffing with APDU decoding and automatic stop, PCAP / JSON, card emulation, firmware update over USB; tried on the board |
| Analog values | type A works with the current values; antenna not tuned yet |

### Known risks and open points

- **Antenna tuning:** not tuned yet (C43 6.8 pF, switched capacitor C76 as designed); it works. The prototype tested without C43 sniffed slightly better and emulated the same, so C43 is to be left out (DNP) in the next revision (the files here still contain it).
- **Gain:** the lowest gain step is x1.47 (stable after a rework of R25), but the card side is too weak there next to a reader, so the automatic gain control stops at x2; very close to a strong reader the ADC can clip at x2.
- **BOOTSEL switch SW2:** was a hard short on the first prototype (schematic / layout error); fixed in the current design files (2026-12-03). The bootloader can also be reached over USB without a button.
- **No debug header:** neither JTAG nor SWD is on the board. USB is the only link.
- **USB product ID:** PID `0x119B` (vendor ID 0x2E8A) is requested from Raspberry Pi, not confirmed yet.
- Check the pad rotation of the ICs in the JLCPCB assembly preview.

## Files

Everything is in the GitHub repository: <https://github.com/mmame/nfcwhisper>

- EasyEDA Pro project `NFCwhisper.eprj2` (schematic and PCB)
- `manufacturing/`: Gerber zip, BOM, placement file, design rules
- `gateware/`: Verilog sources, simulation, AGM Supra scripts, bitstreams
- `firmware/`: RP2040 sources (gain control, ISO-DEP card side, FPGA configuration, USB protocol)
- `tools/nfcwhisper/`: Python host tools (sniff, APDU decoding, PCAP export, card emulation), protocol in `docs/usb-protocol.md`
- `docs/`: design notes, card emulation, AGC, USB protocol, images (and the planning documents of the design phase)

## Licence

- **Hardware design** (schematic, PCB, library parts, manufacturing files, board images): CERN-OHL-S-2.0
- **Software and gateware** (firmware, HDL, models, scripts): GPL-3.0-or-later
- **Documentation:** CC-BY-SA-4.0

## Credits

The design is inspired by the analog HF receive path of the **Proxmark3** project, with a different digital back end. Thanks to Jonathan Westhues and all Proxmark3 contributors, and to the RfidResearchGroup/Iceman maintainers. NFCwhisper is an independent project and is not endorsed by them. "NFC" describes the radio technology (13.56 MHz, ISO/IEC 14443); no conformity to NFC Forum specifications is claimed.
