# HF RFID Sniffer (13.56 MHz, ISO 14443 A/B, passive; type A card emulation)

Hardware design (EasyEDA Pro) for a **passive-only** 13.56 MHz sniffer that listens to the communication between an
ISO 14443 A/B card and a reader and forwards the decoded bit streams of both sides to a PC over USB.
No RF field generation and no reader mode. Added later: **type A card emulation** (load modulation, up to the APDU layer, APDUs over USB), see `docs/card-emulation.md`; still no field generation.

Inspired by the analog HF receive path of the classic Proxmark3, but with a different digital back end:

```
 PCB coil ──► LC tank ──► diode envelope detector ──► buffer/gain (COS2353SR) ──► 10-bit ADC (MS9280, 13.56 MS/s)
                                                                                    │ D0..D9, OTR, CLK
                                                                             FPGA AGM AG10KL144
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
| Schematic | done, 6 pages (page 6: card emulation load modulator, not yet in the PCB); FPGA changed to the AGM AG10KL144 on 2026-11-14 (1.2 V and 2.5 V regulators, passive serial configuration by the RP2040, no JTAG/SWD headers); field-clock input (FIELD_CLK), software gain select (74HC4052), RSSI tap |
| PCB outline | 171.2 x 54 mm (ID-1 height, ~2x length), corner radius 3.18 mm |
| Stack-up | 4 copper layers selected (dielectric values **not** reviewed) |
| PCB coil | 4-turn rectangular spiral, ID-1 card size, rounded corners, feed pair on the right edge |
| Placement | **stale**: automatic placement for the earlier part set (GW1NZ FPGA, 1.2 V regulator); after the FPGA changes (GW1NZ -> AGRV2KL48 -> AG10KL144) run *Update PCB* and place again (layout postponed) |
| Copper pours, routing | **not done** (coil zone must stay free of copper on all layers) |
| DRC | 326 "connection errors" (= unrouted), 4 intentional markers (see below), 1 netlist note |
| Gateware / firmware | Verilog for type A and B (detectors, FIFO, SPI, level monitor) in `gateware/`, bit-exact simulation against the Python models; routes in AGM Supra for the AG10KL144 (1791 of 10960 LUTs, SPI logic on the 81 MHz PLL clock), not loaded on hardware; RP2040: only the gain control core (`firmware/agc/`, compiled for Cortex-M0+, not run on hardware), see `docs/agc.md` |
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
| AGM AG10KL144 (10K LUT, 23 multipliers, 2 PLLs, LQFP-144) | C133763 | listed by JLCPCB as C9900008472: out of stock, assembly unclear | SRAM FPGA: 1.2 V core, 2.5 V PLL, 3.3 V I/O; bitstream loaded by the RP2040 at power-up (passive serial), JTAG header, Supra tool chain (see docs/mcu-fpga-options.md) |
| RP2040 | C2040 | Extended | |
| W25Q16JVSSIQ | C131025 | Extended | QSPI flash |
| MS9280 ADC | C1509021 | see note | 10 bit, max. **35 MSPS** (datasheet V1.3), parallel |
| COS2353SR dual op-amp | C2685365 | see note | VMID buffer + gain stage |
| AMS1117-3.3 / -1.2 / -2.5 | C6186 / C347218 / C6187 | Basic / Extended / see LCSC | 3.3 V, FPGA core, PLL supply (the 2.5 V one runs from VBUS) |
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
  C43 (33 to 39 pF) may be needed. The schematic now uses C43 15 pF + C44 3.3 pF (about 37 to 41 pF with parasitics, i.e. about 15 MHz unloaded, see `docs/card-emulation.md`, antenna tuning budget); measure the coil before assembly. Tune with C43/C44 and R22 (DNP). The U.FL port was removed.
* **A passive coil near a reader loads and detunes the field.** Footprints for a damping resistor (R22, DNP) exist.
* **The coil is one component** (`ANT_PCB_COIL_4T`, designator AE1, in the project library: spiral copper inside the footprint, pad 1 = ANT_P at the outer
  start, pad 2 = GND at the inner end; both pads are tented, not in the BOM). The copper of a footprint has no net, so EasyEDA reports clearance errors where it meets
  the pads; they are intentional and covered by a constraint region with its own rule around the two pads.
* **USB-C orientation** is an assumption (mouth direction guessed from the pad layout) and must be checked.
* The AG10KL144 is an SRAM FPGA without configuration flash: the RP2040 shifts the bitstream (about 80 kB) in at every power-up (passive serial, sketch in `firmware/app/fpga_config.c`); the MSEL pins are
  strapped to 000 by resistors and the correct mode setting has to be checked (it is not in the AGM data sheet). A JTAG header (J2) is there for development. JLCPCB assembly of this part is unclear.
* Vendor datasheets (AGM AGRV2K, MS9280; earlier Gowin documents) are not included (copyright); document IDs are in
  `docs/design-notes.md`.

## Intended use

For analysing your own cards and readers (protocol research, debugging, interoperability work). Only listen to
communication you are authorised to analyse.
