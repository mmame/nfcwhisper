# NFCwhisper

**Passive ISO 14443 A/B sniffer and type A card emulator, open source hardware.**

NFCwhisper is a card-sized analysis tool for 13.56 MHz (ISO/IEC 14443 type A and B). It listens **passively** to the communication between a card and a reader and forwards the decoded frames of both sides to a PC over USB-C, where the tools explain them (ISO 14443-3 and -4) and reassemble named APDUs. It can also answer a real reader as a **type A card** (load modulation, APDUs handled on the PC). The board never generates an RF field and has no reader mode. The PCB itself is the antenna: a 4-turn spiral coil in ID-1 format.

> **Status: prototype stage.** Schematic, 4-layer PCB, gateware and firmware are complete and simulated, and the manufacturing files are exported. **Nothing has been built or measured yet.** All analog values are first guesses that need the bench.

## What it is for

- Protocol research, debugging and interoperability work with **your own** cards and readers.
- Capturing both directions of a transaction (reader side and tag side) with timestamps on one common time base, as PCAP for Wireshark or as decoded APDUs.
- Prototyping type A card behaviour with the APDUs handled on a PC.
- Use it only on communication you are authorised to analyse. The rules of your country apply.

## Highlights

- **Passive only:** no field generation, no reader mode. Power comes from USB-C.
- **PCB antenna:** 4-turn rectangular spiral, ID-1 card size, tuned with two 0402 capacitors.
- **Analog front end:** diode envelope detector, COS2353SR op-amp stage (VMID buffer and gain), 74HC4052 gain select (x1, x2, x4.3, x11), RSSI tap, field comparator, separately filtered analog supply.
- **10-bit ADC:** MS9280 at 13.56 MS/s, parallel to the FPGA, optional oversampling (27.12 MS/s with two samples averaged; an experimental 40.68 MS/s mode above the datasheet maximum). The datasheet gives about 7.7 effective bits at a 2 V span.
- **FPGA:** AGM AG10KL144 (10K LUT, LQFP-144). Sniffer for type A and B, type A card emulation and the oversampling modes use 3645 of 10960 LUTs (33 %). The RP2040 loads the bitstream at every power-up (passive serial, 335 kB, about 270 ms), so no configuration flash is needed.
- **RP2040:** USB device, gain control, ISO-DEP card side, FPGA configuration and the SPI link to the FPGA.
- **USB protocol and host tools:** one CDC port with a binary protocol (no text console); a Python tool sniffs, annotates frames, reassembles APDUs with named commands and status words (ISO 7816-4, EMV, DESFire), writes PCAP for Wireshark, decodes recordings and emulates a card.
- **Card emulation (type A):** load modulator with two back-to-back 2N7002, frame delay and bit level in the gateware, ISO 14443-4 and APDUs over USB.
- **Manufacturing friendly:** 4 layers, 0402 passives, GND via stitching, mostly JLCPCB basic parts, BOM and CPL included.

## Block diagram

**Signal path:** PCB coil → LC tank → envelope detector → buffer/gain → 10-bit ADC → FPGA → RP2040 → USB-C → host PC (the load modulator for card emulation sits on the LC tank and is driven by the FPGA).

## Key numbers

| Item | Value |
|---|---|
| Board | 171.2 x 54 mm, 4 layers, corner radius 3.18 mm |
| Carrier | 13.56 MHz, ISO/IEC 14443 type A (106 kbit/s) and B |
| ADC | MS9280, 10 bit (about 7.7 effective bits per datasheet at 2 V), 13.56 MS/s, optional 27.12 MS/s averaging (35 MS/s maximum) |
| FPGA | AGM AG10KL144, 3645 of 10960 LUTs, 1766 registers |
| MCU | RP2040 with W25Q16 QSPI flash |
| Antenna | 4-turn PCB spiral, about 2.9 uH (model estimate), C43 6.8 pF (C44 not fitted), switched capacitor C76 |
| Power | USB-C 5 V; AMS1117 regulators for 3.3 V, 1.2 V (FPGA core) and 2.5 V (PLL) |
| Estimated USB current | about 120 to 320 mA (estimate, to be measured) |

## Project status in detail

| Area | State |
|---|---|
| Schematic | done, 6 pages |
| PCB | placed and routed by hand, EasyEDA DRC clean |
| Manufacturing files | Gerber, BOM and CPL (JLCPCB format) exported, **not ordered yet** |
| Gateware | simulated bit-exactly against Python models, routed in AGM Supra, never ran on hardware |
| Firmware | written, partly unit-tested on the PC, builds with the Pico SDK 2.2, not run on hardware |
| USB protocol and host tools | specified, implemented (C and Python), 22 tests without hardware; not tried with a real device or real recordings |
| Analog values | first guesses, to be tuned with a NanoVNA or LC meter and a real reader |

### Known risks and open points

- **Antenna tuning:** the coil resonance (about 17 MHz for sniffing and about 16 MHz with the switched capacitor in, in the model) is an estimate. Measure the coil and adjust C43 and C44.
- **FPGA configuration mode:** MSEL is strapped to 000 (passive serial). This follows the Cyclone III convention and is not confirmed by an AGM table.
- **JLCPCB assembly of the AG10KL144** is unclear (stock and assembly). Check at the order.
- **No debug header:** neither JTAG nor SWD is on the board. USB is the only link.
- **USB product ID:** PID `0x117A` (vendor ID 0x2E8A) is a placeholder until the PID requested from Raspberry Pi is assigned.
- **Type B (10 % ASK, BPSK):** best effort, needs tuning with this ADC and coil.
- Check the USB-C orientation and the pad rotation of the ICs in the JLCPCB assembly preview.

## Files

Everything is in the GitHub repository: <https://github.com/mmame/nfcwhisper>

- EasyEDA Pro project `NFCwhisper.eprj2` (schematic and PCB)
- `manufacturing/`: Gerber zip, BOM, CPL, design rules
- `gateware/`: Verilog sources, simulation, AGM Supra scripts, bitstreams
- `firmware/`: RP2040 sources (gain control, ISO-DEP card side, FPGA configuration, USB protocol)
- `tools/nfcwhisper/`: Python host tools (sniff, APDU decoding, PCAP export, card emulation), protocol in `docs/usb-protocol.md`
- `docs/`: design notes, gateware and firmware plans, card emulation, images

## Licence

- **Hardware design** (schematic, PCB, library parts, manufacturing files, board images): CERN-OHL-S-2.0
- **Software and gateware** (firmware, HDL, models, scripts): GPL-3.0-or-later
- **Documentation:** CC-BY-SA-4.0

## Credits

The design is inspired by the analog HF receive path of the **Proxmark3** project, with a different digital back end. Thanks to Jonathan Westhues and all Proxmark3 contributors, and to the RfidResearchGroup/Iceman maintainers. NFCwhisper is an independent project and is not endorsed by them. "NFC" describes the radio technology (13.56 MHz, ISO/IEC 14443); no conformity to NFC Forum specifications is claimed.
