# Design notes

## Sources used (and what is *not* verified)

| Source | Used for | Verification state |
|---|---|---|
| Proxmark3 (classic) Eagle schematic, `pcb/proxmark3_fix/CAD/proxmark3.sch` (read via model-assisted summary of the file) | HF receive path topology and starting values | not compared with the RDV4/Easy hardware, values not validated |
| Proxmark3 FPGA/ARM sources (RfidResearchGroup) | which analog path the 14a sniffer uses (peak-detected, `ADC_MUXSEL_HIPKD`), ADC clock = 13.56 MHz | partly read verbatim, partly summarised |
| Gowin UG842 v1.6.8 (GW1NZ-1 pinout) | QN48 pins, supply ranges | read (Chinese, translated) |
| Gowin UG293 v1.3.4 (schematic guide) | decoupling, MODE, READY/DONE/RECONFIG_N, power-up | read |
| Gowin UG290 v2.9.2 (programming) | internal flash via JTAG only, TCK 1.3 .. 30 MHz, do not toggle RECONFIG_N | read only the relevant parts |
| MS9280 datasheet V1.3 | modes, reference decoupling, 35 MSPS max | read; 2026-11-14: pin table and the mid-supply / 1 V mode (table 1: MODE, REFTS, REFBS = AVDD/2, REFSENSE shorted to VREF) compared with the schematic and PCB nets of U6: identical. Reference caps (figure 3) use 1 uF where the datasheet shows 0.1 uF (larger, fine). Series resistor at AIN must be <= 20 ohm (R21 = 10 ohm). |
| Reference RP2040 design (BOM + netlist of another EasyEDA project) | USB-C, ESD, 22 ohm, crystal, flash, LDO | netlist compared with this design, deviations listed below |

Not included in the repo: vendor PDFs. IDs: Gowin DS841, UG842, UG843, UG293, UG290; Relmon MS9280 V1.3; LCSC C1509021.

## Power (changed 2026-11-14: FPGA is now the AGM AG10KL144)

`VBUS_RAW` (USB-C) -> PTC F1 (0.5 A) -> ferrite L1 -> `VBUS` -> AMS1117-3.3 -> `+3V3` -> AMS1117-1.2 (U2) -> `+1V2` -> ferrite L2 -> `+1V2_F` (FPGA core VCCINT 1.2 V and PLL digital supply);
`VBUS` -> AMS1117-2.5 (U10; the 2.5 V regulator needs an input of at least 3.6 V, so it is fed from VBUS, not from 3.3 V) -> `+2V5` (PLL analog supply VCCA 2.5 V). I/O banks: `+3V3`.
RP2040 core (`+1V1`) comes from its own regulator. History: GW1NZ-LV1 (1.2 V core) -> AGRV2KL48 (3.3 V only) -> AG10KL144; the earlier variants are in the git history and in `tools/layout/*_version`.

## FPGA pin allocation (AG10KL144, LQFP-144, symbol pin numbers)

| Function | FPGA pins | RP2040 |
|---|---|---|
| 13.56 MHz clock in (CLK2, PLL input) | 24 | - |
| FIELD_CLK (carrier comparator, plain I/O on the left package side, not used by the gateware yet) | 125 | - |
| LOAD_MOD (card emulation: load modulation switch gate, `load_mod`) | 126 | - |
| ADC data D0..D9 | 1, 2, 3, 7, 10, 11, 28, 30, 31, 32 | - |
| ADC OTR, ADC clock (FPGA output) | 33, 34 | - |
| SPI CS / SCK / MOSI / MISO / IRQ | 73, 74, 75, 76, 77 | GPIO17 / 18 / 19 / 16 / 20 |
| Configuration (passive serial): DCLK, DATA0, nCONFIG, nSTATUS, CONF_DONE | 12, 13, 14, 9, 92 | GPIO10 (SPI1 SCK), GPIO11 (SPI1 TX), GPIO26, GPIO28, GPIO27 |
| nCE | 21 (GND) | - |
| MSEL0 / MSEL1 / MSEL2 (1 k to GND each: 000, check the mode table) | 94, 96, 97 | - |
| JTAG TDI / TCK / TMS / TDO (header J2) | 15, 16, 18, 20 | GPIO23 / 21 / 22 / 24 |
| VDDC (1.2 V, `+1V2_F`) | 5, 29, 45, 61, 78, 102, 116, 134 | - |
| VDDD_PLL0/1 (1.2 V), VDDA_PLL0/1 (2.5 V) | 37, 109; 35, 107 | - |
| VDDIO1..8 (3.3 V), GND, GNDA_PLL0/1 | 17, 26, 40, 47, 56, 62, 81, 93, 117, 122, 130, 139; many; 36, 108 | - |

Notes: the bitstream (about 107 kB, `top_sniffer_slave.rbf` of the Supra flow) is loaded by the RP2040 at every power-up (no configuration flash), pull-ups 10 k on nCONFIG, nSTATUS and CONF_DONE.
The pin names come from the LCSC symbol (they are those of the Altera EP3C5E144, which the AGM part is said to replace); the MSEL setting for passive serial is not in the AGM data sheet.
Unused pins (ASDO 6, nCSO 8, nCEO 101, INITDONE 98, DEVOE/DEVCLRn 86/87 and all other I/O) are left open. Supra pin numbers = package pin numbers (`gateware/supra/top_sniffer.ve`).

RP2040 GPIOs in use for analog control: GPIO0/1 (gain select), GPIO29 (RSSI); for the FPGA: GPIO10/11 (configuration data/clock), GPIO16..20 (SPI, IRQ), GPIO21..24 (JTAG), GPIO26..28 (nCONFIG, CONF_DONE, nSTATUS). SWD header: SWCLK, SWDIO, GND. LED on GPIO25.

## Analog chain

* Detector (Proxmark3 values as a start): ANT_P -> 22 pF -> BAT54WS rectifier -> 100 pF || 10 k to GND, clamps to GND on both
  nodes, extra clamp to 3V3 (own addition).
* `DET_OUT` -> 1 nF AC coupling -> COS2353SR unit A, gain 2 around `VMID` -> 10 ohm -> MS9280 `AIN`.
* `VMID` = 3V3/2 from 10 k/10 k, buffered by COS2353SR unit B.
* MS9280 in **mid-scale mode, internal 1 V reference**: MODE, REFTS, REFBS on `VMID`; REFSENSE tied to VREF;
  CLAMP/STBY/THREE_STATE low; input range VMID +/- 0.5 V (so about +/- 0.25 V at the detector output after the x2 gain).
* COS2353SR: GBW 50 MHz, slew 38 V/us; fine for the envelope path, only about 0.9 Vpp usable at 13.56 MHz if it were used
  as a raw path (not implemented).
* The Proxmark3 raw path, relay and CD4066 mux were deliberately left out: the firmware sniff modes that were read use only
  the peak-detected path.

## Coil

Model: Neumann integral for straight segments (`tools/coil/coil.py`), strip GMD, no parasitics.

| Outer size | w / gap | Turns | L | Rdc |
|---|---|---|---|---|
| 81 x 50 mm | 0.5 / 0.4 mm | 3 / **4** / 5 | 1.6 / **2.7** / 3.9 uH (corner-start geometry) | 0.70 / 0.94 / 1.17 ohm |

The built geometry (feed pair on the right edge, `tools/coil/gen_coil.py`) gives about 2.9 uH and 0.98 ohm.
Resonance: f = 1/(2 pi sqrt(L C)); 2.9 uH needs about 47.5 pF total including parasitics.

Geometry: start at the middle of the right outer edge, wind inward 4 turns, end on the same side 3.6 mm from the start.
The inner end is pad 2 of the coil component AE1 (GND, 0.7/0.4 mm, tented) and a bottom-layer track leads back under three windings to the GND plane; the start
is pad 1 (ANT_P) with a feed track to the circuit. Corner radius 4.0 mm outside, decreasing to 1.0 mm inside.
The coil zone (x < 85.6 mm) must carry no copper pours or parts on any layer.

## Deviations from the reference RP2040 design

* extra 100 nF -> 1 uF decoupling per RP2040 power pin (more capacitors than the reference),
* 10 k pull-up on QSPI_SS (not in the reference) kept,
* reset button removed on request (RUN keeps its 10 k pull-up), BOOTSEL button kept.

## Placement method

`tools/placement/place.py`: simulated annealing on bounding boxes derived from pad geometry; cost = weighted half-perimeter
wire length (GND ignored, supplies low weight, analog/clock nets high), attraction of decoupling caps to their pins, soft
anchors for the big ICs, large penalty for overlaps and for the coil zone. Several seeds were run; seed 53 was applied.
The USB-C connector is fixed at the right edge centre (rotation 90, its orientation is an assumption).

## Open points / next steps

1. Route (4 layers), GND/3V3 planes only in the electronics zone, keep the coil zone free on all layers.
2. Check the USB-C orientation and the footprints (U.FL, RP2040, FPGA exposed pads), 3D check.
3. Fix C43/C44 after measuring the coil (the fixed caps sum to about 18 pF with the parasitics of the load modulator and detector, see the tuning budget in `docs/card-emulation.md`), consider DNP options.
4. Input capacitors: U10 (VBUS) and U2 (+3V3) got a 10 uF cap each (C56, C57) next to the AMS1117 input; the PCB parts still have to be placed.
4. Gateware: ADC sampling, thresholds/edge detection for ISO 14443A (106 kbit/s Miller / Manchester + 847.5 kHz subcarrier)
   and B (BPSK subcarrier), SPI read-out; RP2040: programming/debug link and SPI master for the AGRV2KL48, USB device protocol.
5. Review the JLCPCB class of MS9280, COS2353SR and the pin headers; look for Basic alternatives for the Extended parts.
6. Re-run "Update PCB from schematic" once to clear the netlist note (the reset button was removed from both sides by hand).
