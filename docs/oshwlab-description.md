# NFCwhisper: OSHWLab project description

Text for the OSHWLab project page (prototype stage). Copy the sections you need.

## Title

NFCwhisper

## Subtitle

Passive ISO 14443 A/B sniffer and type A card emulator, open source hardware

## Short description (one paragraph)

NFCwhisper is a 13.56 MHz analysis tool for ISO/IEC 14443 type A and B. It listens passively to the
communication between a card and a reader and forwards the decoded bit streams of both sides to a PC over USB-C. It can also act as a
type A card (load modulation, up to the APDU layer) so that an APDU handler on the PC can answer a real reader. The board never
generates an RF field and has no reader mode. The PCB itself is the card-sized antenna: a 4-turn spiral coil in ID-1 format.

## What it is for

* Protocol research, debugging and interoperability work with **your own** cards and readers.
* Capturing both directions of a transaction (reader and tag side) with timestamps.
* Prototyping type A card behaviour with the APDUs handled on the PC.
* Use it only on communication you are authorised to analyse. The rules of your country apply.

## Highlights

* **Passive only:** no field generation, no reader mode. Power comes from USB-C.
* **PCB coil:** 4-turn rectangular spiral in ID-1 card size, one footprint (`ANT_PCB_COIL_4T`), tuning with two 0402 capacitors.
* **Analog front end:** diode envelope detector, COS2353SR op-amp stage (VMID buffer and gain), 74HC4052 gain select (x1, x2, x4.3, x11),
  RSSI tap, field comparator, separate filtered analog supply.
* **10-bit ADC:** MS9280, 13.56 MS/s, parallel to the FPGA.
* **FPGA:** AGM AG10KL144 (10K LUT, LQFP-144). The sniffer for type A and B and the type A card emulation take 3004 of 10960 LUTs (27 %) in AGM Supra.
  The RP2040 loads the bitstream at every power-up (passive serial, 335 kB, about 270 ms), so no configuration flash is needed.
* **RP2040:** USB device, gain control, ISO-DEP card side, FPGA configuration and the SPI link to the FPGA.
* **Card emulation (type A):** load modulator (two back-to-back 2N7002), frame delay and bit level in the gateware, ISO 14443-4 and APDUs over USB.
* **Manufacturing friendly:** 4 layers, 0402 passives, mostly JLCPCB basic parts, BOM and CPL included.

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
| Board size | 171.2 x 54 mm, 4 layers, corner radius 3.18 mm |
| Carrier | 13.56 MHz, ISO/IEC 14443 type A (106 kbit/s) and B |
| ADC | MS9280, 10 bit, 13.56 MS/s used (35 MS/s max) |
| FPGA | AGM AG10KL144, 3004 of 10960 LUTs used (27 %), 1496 registers |
| MCU | RP2040 with W25Q16 QSPI flash |
| Antenna | 4-turn PCB spiral, about 2.9 uH (model estimate), tuned with C43 15 pF + C44 3.3 pF |
| Power | USB-C, 5 V; AMS1117 for 3.3 V, 1.2 V (FPGA core) and 2.5 V (PLL) |
| Estimated current | about 120 to 320 mA from USB (estimate, to be measured) |

## Project status (honest version)

**Prototype stage: the files are complete, nothing has been built or measured yet.**

* Schematic (6 pages) is complete. The 4-layer PCB is placed and routed by hand, and the EasyEDA DRC is clean.
* Gerbers, BOM and CPL (JLCPCB format) are exported but **not ordered yet**.
* The FPGA gateware is simulated bit-exactly against Python models and routed in AGM Supra, but never ran on hardware.
* The RP2040 firmware is written and partly unit-tested on the PC, but was never built with the Pico SDK.
* Every analog value (tuning, thresholds, detector time constant, gain) is a first guess. Expect to tune with a NanoVNA or LC meter and a real reader.

### Known risks and open points

* **Antenna tuning:** the coil resonance (about 15 MHz unloaded in the model) is an estimate. Measure the coil and adjust C43/C44.
* **FPGA configuration mode:** the MSEL pins are strapped to 000 (passive serial). This follows the Cyclone III convention and is not confirmed by an AGM table.
* **JLCPCB assembly of the AG10KL144** is unclear (out of stock or not assemblable). Check at the order.
* **No debug header:** neither JTAG nor SWD is on the board. USB is the only link.
* **Type B (10 % ASK, BPSK):** best effort. It needs tuning with this ADC and coil.
* USB-C orientation and the pad rotation of the ICs should be checked in the JLCPCB assembly preview.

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

`manufacturing/NFCwhisper_BOM.csv` (43 positions), `manufacturing/NFCwhisper_CPL.csv` (JLCPCB format), `manufacturing/NFCwhisper_Gerber.zip`.
Excluded from assembly: AE1 (the coil), C58 and R22 (not fitted by design). See `manufacturing/README.md` for the order notes.
