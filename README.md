# HF RFID Sniffer (13.56 MHz, ISO 14443 A/B, passive)

Hardware design (EasyEDA Pro) for a **passive-only** 13.56 MHz sniffer that listens to the communication between an
ISO 14443 A/B card and a reader and forwards the decoded bit streams of both sides to a PC over USB.
No RF field generation, no modulation, no card simulation.

Inspired by the analog HF receive path of the classic Proxmark3, but with a different digital back end:

```
 PCB coil ──► LC tank ──► diode envelope detector ──► buffer/gain (COS2353SR) ──► 10-bit ADC (MS9280, 13.56 MS/s)
                                                                                    │ D0..D9, OTR, CLK
                                                                             FPGA AGM AGRV2KL48
                                                                          (sampling, thresholds, demod A/B)
                                                                                    │ SPI + IRQ (+ JTAG/config lines)
                                                                              RP2040 (+ W25Q16 flash)
                                                                                    │ USB-C (full speed)
                                                                                   Host PC
```

**Status: work in progress.** Schematic (5 pages) is complete; the PCB placement predates the latest schematic changes and is
**not routed**. Nothing has been built or measured. The FPGA gateware and the RP2040 firmware do not exist yet; a Python model
and a gateware spec draft are in progress.

| Area | State |
|---|---|
| Schematic | done, 5 pages; FPGA changed to the AGM AGRV2KL48 on 2026-11-14 (1.2 V regulator and Gowin configuration parts removed, DAP-Link header); field-clock input (FIELD_CLK), software gain select (74HC4052), RSSI tap |
| PCB outline | 171.2 x 54 mm (ID-1 height, ~2x length), corner radius 3.18 mm |
| Stack-up | 4 copper layers selected (dielectric values **not** reviewed) |
| PCB coil | 4-turn rectangular spiral, ID-1 card size, rounded corners, feed pair on the right edge |
| Placement | **stale**: automatic placement for the earlier part set (GW1NZ FPGA, 1.2 V regulator); after the FPGA change run *Update PCB* and place again (layout postponed) |
| Copper pours, routing | **not done** (coil zone must stay free of copper on all layers) |
| DRC | 326 "connection errors" (= unrouted), 4 intentional markers (see below), 1 netlist note |
| Gateware / firmware | Verilog for type A and B (detectors, FIFO, SPI, level monitor) in `gateware/`, bit-exact simulation against the Python models; routes in AGM Supra (1791 of 2112 LUTs, SPI logic on the 108 MHz PLL clock), not loaded on hardware; RP2040: only the gain control core (`firmware/agc/`, compiled for Cortex-M0+, not run on hardware), see `docs/agc.md` |
| Model | `model/`: Python signal-chain model + Proxmark3-style type A detector for comparison (first results in `docs/firmware-plan.md`, section 8) |

![PCB overview](docs/img/pcb_overview.png)

## Project files

The repository root is the EasyEDA Pro project folder (`Documents/PlatformIO/Projects/RFIdSniffer`) and
`RFIdSniffer.eprj2` is **the** project (schematic + PCB). It is EasyEDA Pro's local project file: a SQLite database with
version history, written by EasyEDA on every save (about 4 MB, so every commit of it adds that much). Do not edit it by
hand and do not move it while EasyEDA has the project open.

`RFIdSniffer_backup/` holds EasyEDA's automatic backups (`.epro2`, a zip archive) and is not tracked. If a portable copy is
ever needed: File > Export in EasyEDA Pro writes an `.epro2` that File > Open can read.

## Repository layout

| Path | Content |
|---|---|
| `RFIdSniffer.eprj2` | the EasyEDA Pro project (schematic + PCB) |
| `manufacturing/` | BOM (CSV) and a Gerber export of the **unrouted** placement (for reference only, not for ordering) |
| `docs/design-notes.md` | design decisions, pin allocation, numbers and open points |
| `docs/firmware-plan.md`, `docs/gateware-spec.md` | analysis against the Proxmark3 approach, gateware/firmware plan |
| `docs/img/` | screenshots of the schematic pages and the PCB |
| `tools/layout/` | schematic layout helper (placement of symbols, named wires, GND symbols) + one spec per page |
| `tools/placement/` | PCB placement optimiser (`place.py`) and the final result |
| `tools/coil/` | coil model (Neumann integral), generator for the spiral geometry |
| `model/` | Python model of the analog chain and detectors (type A first) |
| `tools/pcb/`, `tools/schematic_blocks/` | one-off scripts used to build the board and the schematic blocks |

The scripts talk to EasyEDA Pro through the *Run API Gateway* extension (bridge on `127.0.0.1:49620`,
`POST /execute` with a JavaScript body); see `tools/layout/run_on_gateway.ps1`. They are a record of how the design was
built, not a polished tool. Unit conventions: the EasyEDA PCB API uses mil, scripts convert from mm.

## Main parts

| Part | LCSC | JLCPCB class | Remark |
|---|---|---|---|
| AGM AGRV2KL48 (2K LUT, LQFP-48) | C41397168 | not in the JLCPCB catalogue under this number (C9900044963: out of stock, assembly unclear) | 3.3 V only, internal flash, 2-wire (TMS/TCK) programming with an AGM DAP-Link or J-Link, Supra tool chain (see docs/mcu-fpga-options.md) |
| RP2040 | C2040 | Extended | |
| W25Q16JVSSIQ | C131025 | Extended | QSPI flash |
| MS9280 ADC | C1509021 | see note | 10 bit, max. **35 MSPS** (datasheet V1.3), parallel |
| COS2353SR dual op-amp | C2685365 | see note | VMID buffer + gain stage |
| AMS1117-3.3 | C6186 | Basic | the 1.2 V regulator was removed with the change of the FPGA |
| 13.56 MHz oscillator | C295517 | Extended | |
| BAT54WS | C388592 | Extended | detector and clamp diodes |
| U.FL connector | C434808 | Extended | unpopulated measuring port at the antenna |

"see note": the class was not looked up for these two. Resistors and decoupling capacitors are 0402, decoupling uses 1 uF
0402 (C52923) instead of 100 nF. Bulk parts: 22 uF 1206 (C1..C3), 10 uF 0805 (C33, C39).

## Things to know before using this

* **Unverified electronics.** The analog values (22 pF coupling, 100 pF || 10 k detector load, gain 2 around VMID) were
  taken from the classic Proxmark3 Eagle schematic as a starting point; they are **not** validated for ISO 14443B
  (10 % ASK, BPSK subcarrier) with this ADC and coil. Expect to tune.
* **Coil.** The estimate (~2.9 uH, 0.98 ohm DC) comes from a simple Neumann-integral model without parasitics or the feed
  crossing. With 47 pF the tank would be at 13.56 MHz without parasitics; with typical 10 to 15 pF of parasitics a smaller
  C43 (33 to 39 pF) may be needed. Tune with C44 / R22 and the U.FL port.
* **A passive coil near a reader loads and detunes the field.** Footprints for a damping resistor (R22, DNP) exist.
* **DRC markers that are intentional:** the coil copper has no net of its own. It touches the GND via at its inner end and
  the ANT_P pad of AE1, which EasyEDA reports as 4 clearance errors.
* **USB-C orientation** is an assumption (mouth direction guessed from the pad layout) and must be checked.
* The AGRV2KL48 holds its configuration in internal flash (instant-on). Programming works with AGM Supra and a J-Link or AGM DAP-Link over TMS/TCK (header J2); whether the RP2040 can do it
  itself is not verified. The pin map is in `docs/design-notes.md`; JLCPCB assembly of this part is unclear.
* Vendor datasheets (AGM AGRV2K, MS9280; earlier Gowin documents) are not included (copyright); document IDs are in
  `docs/design-notes.md`.

## Intended use

For analysing your own cards and readers (protocol research, debugging, interoperability work). Only listen to
communication you are authorised to analyse.
