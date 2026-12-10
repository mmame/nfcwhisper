# NFCwhisper

**Passive ISO 14443 A/B sniffer and type A card emulator, open source hardware** (13.56 MHz, RP2040 + FPGA, USB-C)

NFCwhisper is a hardware design (EasyEDA Pro) for a **passive-only** 13.56 MHz sniffer that listens to the communication between an
ISO 14443 A/B card and a reader and forwards the decoded bit streams of both sides to a PC over USB.
No RF field generation and no reader mode. Added later: **type A card emulation** (load modulation, up to the APDU layer, APDUs over USB), see `docs/card-emulation.md`; still no field generation.

Inspired by the analog HF receive path of the classic Proxmark3, but with a different digital back end:

![Signal path](docs/img/block_diagram.png)

**Status: first prototype built and working.** Sniffing of type A (reader and card side, up to the APDU layer) and type A card emulation run on the board:
with a physical payment card on a desktop reader, 22 of 22 APDU exchanges were sniffed with correct CRCs; the emulated card was detected by the reader in 321 of 321 attempts.
The schematic (6 pages) is complete, the 4-layer PCB is routed, the EasyEDA DRC is clean (2026-12-03) and the current Gerbers, BOM and placement file are in `manufacturing/`.
Type B **sniffing** is implemented (checked in the Verilog simulation only) but not yet tested on the bench; card emulation is type A only; analog values were tuned only as far as needed (see *Things to know* below).

| Area | State |
|---|---|
| Schematic | done, 6 pages: power/USB, RP2040, FPGA (AGM AG10KL144, passive serial configuration by the RP2040), ADC and analog stage (MS9280, COS2353SR, 74HC4052 gain select, RSSI tap, analog supply `+3V3A` with a pi filter), RF front end (PCB coil as component `ANT_PCB_COIL_4T`, tuning C43 6.8 pF (C44 not fitted) + switched capacitor C76, envelope detector, field clock comparator), load modulator for card emulation (type A, C62 + R49 + Q1/Q2), low-pass C9 / C10 / R11 |
| PCB outline | 171.2 x 54 mm (ID-1 height, ~2x length), corner radius 3.18 mm |
| Stack-up | 4 copper layers (reviewed 2026-12-03): L1 signals + GND pour, L2 `+3V3` plane with an L-shaped `+3V3A` island, L3 GND, L4 signals + GND pour |
| PCB coil | 4-turn rectangular spiral, ID-1 card size, one footprint (`ANT_PCB_COIL_4T`, 0.7 mm tented pads); no copper pours under it |
| Placement, routing | done by hand, routed (Freerouting helper scripts in `hardware/eda-scripts/layout/` were used for part of it) |
| DRC | clean in EasyEDA (a constraint region with its own rule covers the intended markers where the coil copper meets its pads); the DRC does not rebuild pours, rebuild them (Shift+B) before exporting |
| Manufacturing files | `manufacturing/`: Gerber zip (4 layers + drills), BOM and placement file (JLCPCB format, export of 2026-12-03), design rules; see `manufacturing/README.md` |
| Gateware / firmware | **runs on the board.** Gateware (`gateware/`, version 10): type A and B detectors, field locked sampling with a phase filter, FIFO, SPI, level monitor, card emulation (`emu_*.v`), protocol detection and dual mode, sample capture for debugging; bit-exact simulation; AGM Supra: about 4800 of 10960 LUTs, Fmax 86 MHz in the 81 MHz domain, bitstreams in `gateware/bitstream/`. Firmware (`firmware/`, Pico SDK 2.2): FPGA configuration, frame decoders (`proto/`), gain control (`agc/`), ISO-DEP card side (`emu/`), binary USB protocol; host tool in `tools/nfcwhisper/` (sniffing with APDU decoding, PCAP / JSON export, card emulation, firmware update) |
| Model | `model/`: Python signal-chain model + Proxmark3-style type A detector for comparison (first results in `docs/firmware-plan.md`, section 8) |

![PCB 3D view](docs/img/pcb_3d.png)

![PCB overview](docs/img/pcb_overview.png)

Top side, rendered from the Gerber files. Logo and name are vector silkscreen (`docs/img/logo.svg`).

## Project files

The repository root is the EasyEDA Pro project folder (`Documents/PlatformIO/Projects/RFIdSniffer`) and
`NFCwhisper.eprj2` is **the** project (schematic + PCB). It is EasyEDA Pro's local project file: a SQLite database with
version history, written by EasyEDA on every save (about 12.5 MB, so every commit of it adds that much). Do not edit it by
hand and do not move it while EasyEDA has the project open.

If a portable copy is ever needed: File > Export in EasyEDA Pro writes an `.epro2` that File > Open can read.

## Repository layout

| Path | Content |
|---|---|
| `NFCwhisper.eprj2` | the EasyEDA Pro project (schematic + PCB) |
| `manufacturing/` | Gerber zip (4 layers + drills), BOM, CPL (JLCPCB format) and design rules of the routed board; not ordered yet |
| `docs/design-notes.md` | design decisions, pin allocation, numbers and open points |
| `docs/firmware-plan.md`, `docs/gateware-spec.md` | analysis against the Proxmark3 approach, gateware/firmware plan |
| `docs/img/` | screenshots of the schematic pages, the PCB (3D and top view) and the logo (`logo.svg`) |
| `tools/nfcwhisper/` | host tool of the device: Python package and command line (sniffing, APDU decoding, PCAP export, card emulation, firmware update) |
| `firmware/`, `gateware/` | RP2040 firmware and FPGA gateware |
| `model/` | Python model of the analog chain and detectors (type A first) |
| `hardware/eda-scripts/layout/` | schematic layout helper (placement of symbols, named wires, GND symbols) + one spec per page |
| `hardware/eda-scripts/placement/` | PCB placement optimiser (`place.py`) and the final result |
| `hardware/eda-scripts/coil/` | coil model (Neumann integral), generator for the spiral geometry |
| `hardware/eda-scripts/pcb/`, `hardware/eda-scripts/schematic_blocks/` | one-off scripts used to build the board and the schematic blocks |

The scripts talk to EasyEDA Pro through the *Run API Gateway* extension (bridge on `127.0.0.1:49620`,
`POST /execute` with a JavaScript body); see `hardware/eda-scripts/layout/run_on_gateway.ps1`. They are a record of how the design was
built, not a polished tool. Unit conventions: the EasyEDA PCB API uses mil, scripts convert from mm.

## Main parts

| Part | LCSC | JLCPCB class | Remark |
|---|---|---|---|
| AGM AG10KL144 (10K LUT, 23 multipliers, 2 PLLs, LQFP-144) | C133763 | see LCSC | SRAM FPGA: 1.2 V core, 2.5 V PLL, 3.3 V I/O; bitstream loaded by the RP2040 at power-up (passive serial), no JTAG header, Supra tool chain (see docs/mcu-fpga-options.md) |
| RP2040 | C2040 | Extended | |
| W25Q16JVSSIQ | C131025 | Extended | QSPI flash |
| MS9280 ADC | C1509021 | Extended | 10 bit, max. **35 MSPS** (datasheet V1.3), parallel |
| COS2353SR dual op-amp | C2685365 | Extended | VMID buffer + gain stage |
| AMS1117-3.3 / -1.2 / -2.5 | C6186 / C347218 / C347221 | Basic / Extended / see LCSC | 3.3 V, FPGA core, PLL supply (the 2.5 V one runs from VBUS) |
| 13.56 MHz oscillator | C295517 | Extended | |
| BAT54WS | C5251553 | Extended | detector and clamp diodes |

Resistors and decoupling capacitors are 0402, decoupling uses 1 uF
0402 (C52923) instead of 100 nF. Bulk parts: 22 uF 1206 (C1..C3), 10 uF 0805 (C33, C39).

## Things to know before using this

* **Analog values only partly validated.** The analog values (22 pF coupling, 100 pF || 10 k detector load, gain 2 around VMID) were
  taken from the classic Proxmark3 Eagle schematic as a starting point. Type A sniffing and emulation work with them; type B (10 % ASK, BPSK subcarrier)
  was not yet tested on the bench. Check the values before ordering a new batch.
* **Gain.** The automatic gain control uses x11, x4.3 and x2 (`docs/agc.md`). The lowest step is x1.47 (R25 4.7 k || C77 47 pF), stable, but next to a reader the card
  side is too weak there, so it is a manual choice (`--gain 1`) for very strong fields where the ADC clips at x2.
* **Coil.** The estimate (~2.9 uH, 0.98 ohm DC) comes from a simple Neumann-integral model without parasitics or the feed
  crossing. With 47 pF the tank would be at 13.56 MHz without parasitics; with typical 10 to 15 pF of parasitics a smaller
  C43 (33 to 39 pF) may be needed. The schematic uses C43 6.8 pF with C44 not fitted and a switched capacitor C76 (about 30 pF in total, about 17 MHz for sniffing, about 16 MHz with the capacitor switched in for the card emulation); the prototype was tested without C43 (about 19 MHz / 18 MHz, slightly better sniffing, emulation unchanged, bench 2026-12-05), so C43 is to be left out in the next revision, see `docs/card-emulation.md`, antenna tuning budget; measure the coil before assembly. Tune with C43/C44 and R22 (DNP). The U.FL port was removed.
* **A passive coil near a reader loads and detunes the field.** Footprints for a damping resistor (R22, DNP) exist.
* **The coil is one component** (`ANT_PCB_COIL_4T`, designator AE1, in the project library: spiral copper inside the footprint, pad 1 = ANT_P at the outer
  start, pad 2 = GND at the inner end; both pads are tented, not in the BOM). The copper of a footprint has no net, so EasyEDA reports clearance errors where it meets
  the pads; they are intentional and covered by a constraint region with its own rule around the two pads.
* The AG10KL144 is an SRAM FPGA without configuration flash: the RP2040 shifts the bitstream (335 kB, uncompressed as the AG10K requires for PS mode, about 270 ms) in at every power-up (passive serial, `firmware/app/fpga_config.c`); the MSEL pins are
  strapped to 000 by resistors (works on the prototype; the mode setting is not in the AGM data sheet). There is no JTAG/SWD header on the board.
* Vendor datasheets (AGM AGRV2K, MS9280; earlier Gowin documents) are not included (copyright); document IDs are in
  `docs/design-notes.md`.

## Intended use

For analysing your own cards and readers (protocol research, debugging, interoperability work). Only listen to
communication you are authorised to analyse.

## Licence

Open source, compatible with the Proxmark3 project this design builds on (credits in [NOTICE.md](NOTICE.md)):

| Part | Licence |
|---|---|
| Software and gateware (`firmware/`, `gateware/`, `model/`, `tools/`, `hardware/eda-scripts/`) | GPL-3.0-or-later |
| Hardware design (`NFCwhisper.eprj2`, `manufacturing/`, board images) | CERN-OHL-S-2.0 (Open Source Hardware) |
| Documentation | CC-BY-SA-4.0 |

Details and the full licence texts: [LICENSE](LICENSE) and [LICENSES/](LICENSES/).

"NFC" in the name describes the radio technology (13.56 MHz, ISO/IEC 14443). The device makes no claim of conformity to NFC Forum specifications; NFC is a trademark of its owner.
