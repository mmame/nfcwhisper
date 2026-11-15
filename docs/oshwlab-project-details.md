# NFCwhisper

**Passive ISO 14443 A/B sniffer and type A card emulator, open source hardware.**

NFCwhisper is a card-sized analysis tool for 13.56 MHz (ISO/IEC 14443 type A and B). It listens **passively** to the communication between a card and a reader and forwards the decoded bit streams of both sides to a PC over USB-C. It can also answer a real reader as a **type A card** (load modulation, APDUs handled on the PC). The board never generates an RF field and has no reader mode. The PCB itself is the antenna: a 4-turn spiral coil in ID-1 format.

> **Status: prototype stage.** Schematic, 4-layer PCB, gateware and firmware are complete and simulated, and the manufacturing files are exported. **Nothing has been built or measured yet.** All analog values are first guesses that need the bench.

## What it is for

- Protocol research, debugging and interoperability work with **your own** cards and readers.
- Capturing both directions of a transaction (reader side and tag side) with timestamps.
- Prototyping type A card behaviour with the APDUs handled on a PC.
- Use it only on communication you are authorised to analyse. The rules of your country apply.

## Highlights

- **Passive only:** no field generation, no reader mode. Power comes from USB-C.
- **PCB antenna:** 4-turn rectangular spiral, ID-1 card size, tuned with two 0402 capacitors.
- **Analog front end:** diode envelope detector, COS2353SR op-amp stage (VMID buffer and gain), 74HC4052 gain select (x1, x2, x4.3, x11), RSSI tap, field comparator, separately filtered analog supply.
- **10-bit ADC:** MS9280 at 13.56 MS/s, parallel to the FPGA.
- **FPGA:** AGM AG10KL144 (10K LUT, LQFP-144). Sniffer for type A and B plus type A card emulation use 3004 of 10960 LUTs (27 %). The RP2040 loads the bitstream at every power-up (passive serial, 335 kB, about 270 ms), so no configuration flash is needed.
- **RP2040:** USB device, gain control, ISO-DEP card side, FPGA configuration and the SPI link to the FPGA.
- **Card emulation (type A):** load modulator with two back-to-back 2N7002, frame delay and bit level in the gateware, ISO 14443-4 and APDUs over USB.
- **Manufacturing friendly:** 4 layers, 0402 passives, mostly JLCPCB basic parts, BOM and CPL included.

## Block diagram

```
 PCB coil -> LC tank -> diode envelope detector -> buffer/gain (COS2353SR) -> 10-bit ADC (MS9280, 13.56 MS/s)
                                                                                 | D0..D9, OTR, CLK
                                                                          FPGA AGM AG10KL144
                                                                       (sampling, thresholds, demod A/B)
                                                                                 | SPI + IRQ (+ configuration lines)
                                                                           RP2040 (+ W25Q16 flash)
                                                                                 | USB-C (full speed)
                                                                                Host PC
```

## Key numbers

| Item | Value |
|---|---|
| Board | 171.2 x 54 mm, 4 layers, corner radius 3.18 mm |
| Carrier | 13.56 MHz, ISO/IEC 14443 type A (106 kbit/s) and B |
| ADC | MS9280, 10 bit, 13.56 MS/s used (35 MS/s maximum) |
| FPGA | AGM AG10KL144, 3004 of 10960 LUTs, 1496 registers |
| MCU | RP2040 with W25Q16 QSPI flash |
| Antenna | 4-turn PCB spiral, about 2.9 uH (model estimate), C43 15 pF + C44 3.3 pF |
| Power | USB-C 5 V; AMS1117 regulators for 3.3 V, 1.2 V (FPGA core) and 2.5 V (PLL) |
| Estimated USB current | about 120 to 320 mA (estimate, to be measured) |

## Project status in detail

| Area | State |
|---|---|
| Schematic | done, 6 pages |
| PCB | placed and routed by hand, EasyEDA DRC clean |
| Manufacturing files | Gerber, BOM and CPL (JLCPCB format) exported, **not ordered yet** |
| Gateware | simulated bit-exactly against Python models, routed in AGM Supra, never ran on hardware |
| Firmware | written, partly unit-tested on the PC, never built with the Pico SDK |
| Analog values | first guesses, to be tuned with a NanoVNA or LC meter and a real reader |

### Known risks and open points

- **Antenna tuning:** the coil resonance (about 15 MHz unloaded in the model) is an estimate. Measure the coil and adjust C43 and C44.
- **FPGA configuration mode:** MSEL is strapped to 000 (passive serial). This follows the Cyclone III convention and is not confirmed by an AGM table.
- **JLCPCB assembly of the AG10KL144** is unclear (stock and assembly). Check at the order.
- **No debug header:** neither JTAG nor SWD is on the board. USB is the only link.
- **Type B (10 % ASK, BPSK):** best effort, needs tuning with this ADC and coil.
- Check the USB-C orientation and the pad rotation of the ICs in the JLCPCB assembly preview.

## Files

Everything is in the GitHub repository: <https://github.com/mmame/nfcwhisper>

- EasyEDA Pro project `NFCwhisper.eprj2` (schematic and PCB)
- `manufacturing/`: Gerber zip, BOM, CPL, design rules
- `gateware/`: Verilog sources, simulation, AGM Supra scripts, bitstreams
- `firmware/`: RP2040 sources (gain control, ISO-DEP card side, FPGA configuration)
- `docs/`: design notes, gateware and firmware plans, card emulation, images

## Licence

- **Hardware design** (schematic, PCB, library parts, manufacturing files, board images): CERN-OHL-S-2.0
- **Software and gateware** (firmware, HDL, models, scripts): GPL-3.0-or-later
- **Documentation:** CC-BY-SA-4.0

## Credits

The design is inspired by the analog HF receive path of the **Proxmark3** project, with a different digital back end. Thanks to Jonathan Westhues and all Proxmark3 contributors, and to the RfidResearchGroup/Iceman maintainers. NFCwhisper is an independent project and is not endorsed by them. "NFC" describes the radio technology (13.56 MHz, ISO/IEC 14443); no conformity to NFC Forum specifications is claimed.
