# HF RFID Sniffer (13.56 MHz, ISO 14443 A/B, passive)

Hardware design (EasyEDA Pro) for a **passive-only** 13.56 MHz sniffer that listens to the communication between an
ISO 14443 A/B card and a reader and forwards the decoded bit streams of both sides to a PC over USB.
No RF field generation, no modulation, no card simulation.

Inspired by the analog HF receive path of the classic Proxmark3, but with a different digital back end:

```
 PCB coil ──► LC tank ──► diode envelope detector ──► buffer/gain (COS2353SR) ──► 10-bit ADC (MS9280, 13.56 MS/s)
                                                                                    │ D0..D9, OTR, CLK
                                                                             FPGA GW1NZ-LV1QN48
                                                                          (sampling, thresholds, demod A/B)
                                                                                    │ SPI + IRQ (+ JTAG/config lines)
                                                                              RP2040 (+ W25Q16 flash)
                                                                                    │ USB-C (full speed)
                                                                                   Host PC
```

**Status: work in progress.** Schematic (5 pages) is complete and the PCB is placed but **not routed**.
Nothing has been built or measured. The FPGA gateware and the RP2040 firmware do not exist yet.

| Area | State |
|---|---|
| Schematic | done, 5 pages, 95 parts, 70 nets, cross-page nets verified by importing into the PCB |
| PCB outline | 171.2 x 54 mm (ID-1 height, ~2x length), corner radius 3.18 mm |
| Stack-up | 4 copper layers selected (dielectric values **not** reviewed) |
| PCB coil | 4-turn rectangular spiral, ID-1 card size, rounded corners, feed pair on the right edge |
| Placement | automatic (simulated annealing), DRC shows no clearance errors from placement |
| Copper pours, routing | **not done** (coil zone must stay free of copper on all layers) |
| DRC | 326 "connection errors" (= unrouted), 4 intentional markers (see below), 1 netlist note |
| Gateware / firmware | not started |

![PCB overview](docs/img/pcb_overview.png)

## Project files

The repository root is the EasyEDA Pro project folder (`Documents/PlatformIO/Projects/RFIdSniffer`).

| File | What it is |
|---|---|
| `RFIdSniffer.eprj2` | EasyEDA Pro's **local working file** (SQLite database with version history, ~4 MB). Written by EasyEDA on every save, so it changes with every commit. Do not edit by hand. It was reported that EasyEDA cannot open this file directly via the open dialog; use the export below for that. |
| `hardware/easyeda/RFIdSniffer.epro2` | **Export** of the project (File > Open in EasyEDA Pro opens this one). Re-export after changes. |
| `RFIdSniffer_backup/` | EasyEDA's automatic backups, not tracked (see `.gitignore`). |

Both project files are committed so that there is a restorable state either way; if they ever differ, the one that was
saved last in EasyEDA is the newer one.

## Repository layout

| Path | Content |
|---|---|
| `hardware/easyeda/RFIdSniffer.epro2` | EasyEDA Pro project (schematic + PCB) |
| `hardware/manufacturing/` | BOM (CSV) and a Gerber export of the **unrouted** placement (for reference only, not for ordering) |
| `docs/design-notes.md` | design decisions, pin allocation, numbers and open points |
| `docs/img/` | screenshots of the schematic pages and the PCB |
| `tools/layout/` | schematic layout helper (placement of symbols, named wires, GND symbols) + one spec per page |
| `tools/placement/` | PCB placement optimiser (`place.py`) and the final result |
| `tools/coil/` | coil model (Neumann integral), generator for the spiral geometry |
| `tools/pcb/`, `tools/schematic_blocks/` | one-off scripts used to build the board and the schematic blocks |

The scripts talk to EasyEDA Pro through the *Run API Gateway* extension (bridge on `127.0.0.1:49620`,
`POST /execute` with a JavaScript body); see `tools/layout/run_on_gateway.ps1`. They are a record of how the design was
built, not a polished tool. Unit conventions: the EasyEDA PCB API uses mil, scripts convert from mm.

## Main parts

| Part | LCSC | JLCPCB class | Remark |
|---|---|---|---|
| GW1NZ-LV1QN48C6/I5 FPGA | C5799569 | Extended | 1.2 V core, on-chip flash, JTAG-programmed by the RP2040 |
| RP2040 | C2040 | Extended | |
| W25Q16JVSSIQ | C131025 | Extended | QSPI flash |
| MS9280 ADC | C1509021 | see note | 10 bit, max. **35 MSPS** (datasheet V1.3), parallel |
| COS2353SR dual op-amp | C2685365 | see note | VMID buffer + gain stage |
| AMS1117-3.3 / AMS1117-1.2 | C6186 / C347218 | Basic / Extended | |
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
* The FPGA bitstream is lost at power-down when loaded via JTAG (SRAM). Programming the internal flash needs the sequence
  from Gowin UG290; `RECONFIG_N` must stay high while the flash is written.
* Vendor datasheets (Gowin UG842/UG293/UG290/DS841, MS9280) are not included (copyright); document IDs are in
  `docs/design-notes.md`.

## Intended use

For analysing your own cards and readers (protocol research, debugging, interoperability work). Only listen to
communication you are authorised to analyse.
