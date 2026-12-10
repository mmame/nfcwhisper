# NFCwhisper: OSHWLab project description

Text for the OSHWLab project page (first prototype working). Copy the sections you need; `oshwlab-project-details.md` is the complete page body.

## Title

NFCwhisper

## Subtitle

Passive ISO 14443 A/B sniffer and type A card emulator, open source hardware

## Short description (one paragraph)

NFCwhisper is a 13.56 MHz analysis tool for ISO/IEC 14443 type A and B. It listens passively to the
communication between a card and a reader and forwards the decoded frames of both sides to a PC over USB-C. The PC tools explain the frames (ISO 14443-3 and -4, type A and B)
and reassemble them into named APDUs. The board can also act as a type A card (load modulation, up to the APDU layer) so that an APDU handler on the PC can answer a real reader. The board never
generates an RF field and has no reader mode. The PCB itself is the card-sized antenna: a 4-turn spiral coil in ID-1 format.

## What it is for

* Protocol research, debugging and interoperability work with **your own** cards and readers.
* Capturing both directions of a transaction (reader and tag side) with timestamps on one common time base, as PCAP for Wireshark or as decoded APDUs (command and status word named).
* Prototyping type A card behaviour with the APDUs handled on the PC.
* Use it only on communication you are authorised to analyse. The rules of your country apply.

## Highlights

* **Passive only:** no field generation, no reader mode. Power comes from USB-C.
* **PCB coil:** 4-turn rectangular spiral in ID-1 card size, one footprint (`ANT_PCB_COIL_4T`), tuning with two 0402 capacitors.
* **Analog front end:** diode envelope detector, COS2353SR op-amp stage (VMID buffer and gain), 74HC4052 gain select (x1.47, x2, x4.3, x11),
  RSSI tap, field comparator, separate filtered analog supply.
* **10-bit ADC:** MS9280, 13.56 MS/s, parallel to the FPGA. Optional oversampling: 27.12 MS/s with two samples averaged (about 3 dB less ADC noise in the model) and an
  experimental 40.68 MS/s mode (above the 35 MS/s of the datasheet, effect on the real part unknown). The datasheet gives about 7.7 effective bits at a 2 V span.
* **FPGA:** AGM AG10KL144 (10K LUT, LQFP-144). The sniffer for type A and B, the type A card emulation, the oversampling modes and the protocol detection take about 4800 of 10960 LUTs in AGM Supra.
  The RP2040 loads the bitstream at every power-up (passive serial, 335 kB, about 270 ms), so no configuration flash is needed.
* **RP2040:** USB device, gain control (the two gain select lines are also readable by the FPGA), ISO-DEP card side, FPGA configuration and the SPI link to the FPGA (DMA bursts).
* **USB protocol and host tools:** one USB CDC port with a binary protocol (no text console, `docs/usb-protocol.md`). The Python tool `nfcwhisper` sniffs (frames, `--annotate`, `--apdu`),
  writes PCAP files for Wireshark and JSON lines, decodes recordings and emulates a card; `iso14443.py` / `apdu.py` name the ISO 14443 steps, the commands (ISO 7816-4, EMV, DESFire) and the status words.
* **Card emulation (type A):** load modulator (two back-to-back 2N7002), frame delay and bit level in the gateware, ISO 14443-4 and APDUs over USB.
* **Manufacturing friendly:** 4 layers, 0402 passives, GND via stitching, mostly JLCPCB basic parts, BOM and placement file included.

## Block diagram

**Signal path:** PCB coil → LC tank → envelope detector → buffer/gain → 10-bit ADC → FPGA → RP2040 → USB-C → host PC (the load modulator for card emulation sits on the LC tank and is driven by the FPGA).

## Key numbers

| Item | Value |
|---|---|
| Board size | 171.2 x 54 mm, 4 layers, corner radius 3.18 mm |
| Carrier | 13.56 MHz, ISO/IEC 14443 type A (106 kbit/s) and B |
| ADC | MS9280, 10 bit (about 7.7 effective bits per datasheet at 2 V), 13.56 MS/s, optional 27.12 MS/s averaging (35 MS/s max) |
| FPGA | AGM AG10KL144, about 4800 of 10960 LUTs used (gateware version 10) |
| MCU | RP2040 with W25Q16 QSPI flash |
| Antenna | 4-turn PCB spiral, about 2.9 uH (model estimate), tuned with C43 6.8 pF (C44 not fitted) and a switched capacitor C76 |
| Power | USB-C, 5 V; AMS1117 for 3.3 V, 1.2 V (FPGA core) and 2.5 V (PLL) |
| Estimated current | about 120 to 320 mA from USB (estimate, not measured) |

## Project status (honest version)

**First prototype built and working** (2026-12-03).

* Sniffing type A works on the board: with a physical payment card on a desktop reader (ACR122), 22 of 22 APDU exchanges were captured with correct CRCs and decoded to named commands.
* Card emulation type A works: the reader detected the emulated card in 321 of 321 polls; ISO-DEP exchanges with chained APDUs up to 200 bytes run end to end.
* Gateware (version 10) and firmware (Pico SDK 2.2) run on the board; the Python host tool sniffs, decodes APDUs, writes PCAP / JSON, emulates a card and updates the firmware over USB.
* Type B sniffing is implemented (checked in the Verilog simulation only) but not yet tested on the bench.
* Schematic (6 pages) and the 4-layer PCB are complete, the EasyEDA DRC is clean; the manufacturing files in `manufacturing/` are the export of 2026-12-03 (with the changes found on the prototype).

### Known risks and open points

* **Antenna tuning:** the antenna was not tuned yet (C43 6.8 pF, switched capacitor C76 as designed). It works; the prototype tested without C43 sniffed slightly better and emulated the same, so C43 is to be left out (DNP) in the next revision (the files here still contain it).
* **Gain:** the lowest gain step is x1.47 (stable after a rework of R25), but the card side is too weak there next to a reader, so the automatic gain control stops at x2; very close to a strong reader the ADC can clip at x2.
* **BOOTSEL switch SW2:** was a hard short on the first prototype (schematic / layout error); fixed in the current design files (2026-12-03). The bootloader can also be reached over USB (`nfcwhisper bootsel` / `flash`) without a button.
* **No debug header:** neither JTAG nor SWD is on the board. USB is the only link.
* **USB product ID:** `0x119B` (vendor ID 0x2E8A, Raspberry Pi) is requested, not confirmed yet.
* The pad rotation of the ICs should be checked in the JLCPCB assembly preview.

## Licence

* Hardware design (schematic, PCB, library parts, manufacturing files, board images): **CERN-OHL-S-2.0**
* Software and gateware (firmware, HDL, models, scripts): **GPL-3.0-or-later**
* Documentation: **CC-BY-SA-4.0**

Credits to the Proxmark3 project are in `NOTICE.md`. The design is inspired by the analog HF receive path of the Proxmark3, with a different digital
back end. It is an independent project and is not endorsed by the Proxmark3 authors. "NFC" describes the radio technology (13.56 MHz, ISO/IEC 14443);
no conformity to NFC Forum specifications is claimed.

## Repository

Source, files and documentation: https://github.com/mmame/nfcwhisper (EasyEDA Pro project `NFCwhisper.eprj2`, gateware, firmware, manufacturing files).

## Suggested tags

`NFC`, `RFID`, `13.56MHz`, `ISO14443`, `sniffer`, `card-emulation`, `FPGA`, `RP2040`, `PCB-antenna`, `USB-C`, `open-source-hardware`

## Suggested images (in `docs/img/`)

1. `pcb_3d.png`: 3D view (cover image)
2. `pcb_overview.png`: top view rendered from the Gerber files
3. `logo.svg`: vector logo
4. `sch_*.png`: schematic pages (these were made before the last schematic changes; regenerate them before uploading if you want them current)

## Bill of materials and ordering

`manufacturing/BOM_Board1_PCB1_2026-12-03.xlsx` (47 positions, 153 placed parts), `manufacturing/PickAndPlace_PCB1_2026_12_03.xlsx` (JLCPCB format), `manufacturing/NFCwhisper_Gerber.zip`.
Excluded from assembly: AE1 (the coil), C44, C58 and R22 (not fitted by design). See `manufacturing/README.md` for the order notes.
