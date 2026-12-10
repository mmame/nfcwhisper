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
RP2040 core (`+1V1`) comes from its own regulator. History: GW1NZ-LV1 (1.2 V core) -> AGRV2KL48 (3.3 V only) -> AG10KL144; the earlier variants are in the git history and in `hardware/eda-scripts/layout/*_version`.

## FPGA pin allocation (AG10KL144, LQFP-144, symbol pin numbers)

| Function | FPGA pins | RP2040 |
|---|---|---|
| 13.56 MHz clock in (CLK2, PLL input) | 24 | - |
| FIELD_CLK (carrier comparator, plain I/O on the left package side, not used by the gateware yet) | 125 | - |
| DETUNE_SW (switched tuning capacitor of the antenna, output, static) | 127 | detune_sw |
| LOAD_MOD (card emulation: load modulation switch gate, `load_mod`) | 126 | - |
| ADC data D0..D9 | 1, 2, 3, 7, 10, 11, 28, 30, 31, 32 | - |
| ADC OTR, ADC clock (FPGA output) | 33, 34 | - |
| GAIN_A_F, GAIN_B_F (copies of the 74HC4052 gain select lines, inputs, through R58 / R59 1 k to GAIN_A / GAIN_B; register 15) | 49, 50 | GPIO0 / GPIO1 (drivers) |
| SPI CS / SCK / MOSI / MISO / IRQ | 73, 74, 75, 76, 77 | GPIO17 / 18 / 19 / 16 / 20 |
| Configuration (passive serial): DCLK, DATA0, nCONFIG, nSTATUS, CONF_DONE | 12, 13, 14, 9, 92 | GPIO10 (SPI1 SCK), GPIO11 (SPI1 TX), GPIO26, GPIO28, GPIO27 |
| nCE | 21 (GND) | - |
| MSEL0 / MSEL1 / MSEL2 (1 k to GND each: 000, check the mode table) | 94, 96, 97 | - |
| JTAG TDI / TCK / TMS / TDO (header J2) | 15, 16, 18, 20 | GPIO23 / 21 / 22 / 24 |
| VDDC (1.2 V, `+1V2_F`) | 5, 29, 45, 61, 78, 102, 116, 134 | - |
| VDDD_PLL0/1 (1.2 V), VDDA_PLL0/1 (2.5 V) | 37, 109; 35, 107 | - |
| VDDIO1..8 (3.3 V), GND, GNDA_PLL0/1 | 17, 26, 40, 47, 56, 62, 81, 93, 117, 122, 130, 139; many; 36, 108 | - |

Notes: the bitstream (335064 bytes, uncompressed, `top_sniffer_slave.rbf` of the Supra flow; the AG10K does not accept compressed bitstreams in PS mode, see `gateware/bitstream/README.md`; about 270 ms at 10 MHz) is loaded by the RP2040 at every power-up (no configuration flash), pull-ups 10 k on nCONFIG, nSTATUS and CONF_DONE.
The pin names come from the LCSC symbol (they are those of the Altera EP3C5E144, which the AGM part is said to replace); the MSEL setting for passive serial is not in the AGM data sheet.
Unused pins (ASDO 6, nCSO 8, nCEO 101, INITDONE 98, DEVOE/DEVCLRn 86/87 and all other I/O) are left open. Supra pin numbers = package pin numbers (`gateware/supra/top_sniffer.ve`).

RP2040 GPIOs in use for analog control: GPIO0/1 (gain select), GPIO29 (RSSI); for the FPGA: GPIO10/11 (configuration data/clock), GPIO16..20 (SPI, IRQ), GPIO21..24 (JTAG), GPIO26..28 (nCONFIG, CONF_DONE, nSTATUS). SWD header: SWCLK, SWDIO, GND. LED (`LED_ACT`) on GPIO21 (pin 32; GPIO25 is not connected).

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

### Board rework and measurements (2026-12-03)

Scope measurements (DHO924S) with the board sniffing on an ACR122 antenna, card answers from a Paytest probe:

* `DET_OUT` carries about 0.33 Vpp of 13.56 MHz ripple (about 12 % of the level, as expected). The 1 nF AC coupling passes it to `OPA_INP` unchanged.
* **The gain stage oscillates at x1 and x2.** At x1 (R25 = 0 ohm feedback), `OPA_OUT` shows about 0.7 Vpp near 21 MHz even with the reader field off. At x2 the
  oscillation was 0.94 Vpp and not locked to the carrier. x4.3 and x11 are stable. Probable cause: the capacitance of the 74HC4052 (U9) at `OPA_INN` together
  with the feedback resistors. C58 (footprint between `OPA_OUT` and `OPA_INN`, not fitted) would also cut the 847 kHz subcarrier at x11, so it was not used.
* Rework done on the prototype:
  * **1 k in series between `DET_OUT` and C30, plus 47 pF to GND** (RC low-pass, about 3.4 MHz): the ripple at `OPA_INP` drops from 0.37 to 0.10 Vpp.
  * **22 pF across R20** (x2 feedback): x2 is stable, with a clean 0.3 to 0.55 Vpp carrier at `OPA_OUT`.
  * x1 still oscillated. Later fix: R25 (0 ohm) replaced by **4.7 k with 47 pF (C77) in parallel**: x1.47, stable; the AGC does not use it (card side too weak next to a reader, `docs/agc.md`).
* For a next PCB revision: put the low-pass on the board, and either compensate every gain (a small capacitor across each feedback resistor) or move the
  multiplexer to the input side of the stage. A series resistor between `OPA_INN` and the multiplexer common pin is untested.
* **Grounding:** while sniffing, the board disturbs the reader-card link unless its GND has an earth connection (here the ground clip of a scope probe):
  without it the ACR122 loses the card in most activations, with it 8 of 8 complete. Likely cause: common-mode noise of the board's digital activity on
  GND, which includes the sniffer coil. To try: an earth wire, a ferrite on the USB cable, more decoupling or a ground plane split near the antenna.
* Result with the rework: reader frames decode completely (every frame CRC ok). Card frames give 12 to 40 CRC-ok frames per activation, depending on gain and
  phase (x2 reliably 12 to 23; x4.3 and x11 about 40 in 4 of 6 runs).

### Datasheet findings for the analog chain (read 2026-11-15)

* **MS9280 V1.3** (pin diagram, pin table, table 1, electrical data): the schematic matches the *mid-scale, 1 V* row of table 1 (MODE pin 23, REFTS pin 21 and REFBS pin 25 on AVDD/2 = `VMID`; REFSENSE pin 18 shorted to VREF pin 26;
  CLAMP pin 19 low, STBY pin 17 and THREE_STATE pin 16 low). CLAMPIN (pin 20, "clamp voltage setting") is left open; the datasheet does not say what to do with it when CLAMP is low, tying it to `VMID` or GND would be safe.
  A 2 V span in the same mid-scale mode needs only REFSENSE on GND instead of VREF. **Effective resolution is much lower than 10 bit:** with a 2 V span (0.5..2.5 V, external reference, 35 MHz) the datasheet gives SNR 47.8..49 dB,
  SINAD 46.5..49 dB, ENOB 7.7..7.8 bit, THD -62 dB typ. At the 1 V span used here the noise floor stays about the same in volts, so expect roughly 1 bit less (my estimate, about 6.8 bit); the programmable gain compensates by scaling the signal to full scale.
  AIN leakage is 43 uA typ (10 ohm series resistor: 0.4 mV), input capacitance 1 pF, pipeline latency 3 clocks, clock high/low at least 10 ns each. Reference decoupling in the datasheet: 0.1 uF on REFTF and REFBF, 10 uF || 0.1 uF between them, 0.1 uF + 1 uF on VREF (the board uses 1 uF instead of 0.1 uF, fine).
* **COS2353SR** (family datasheet COS1353/2353/4353 Rev 1.0): unity gain stable, GBW 50 MHz, slew 38 V/us, rail-to-rail in and out, 8 nV/rtHz at 1 kHz, 2.5..5.5 V. Application notes: more than about 100 pF at G = +1 needs an isolation resistor at the output
  (start with 1 k and check the response on the bench; the buffer is the most sensitive configuration). Parasitic capacitance at the inverting input reduces the phase margin: a small capacitor across the feedback resistor, a higher gain or smaller resistor values help.
  Consequences here: U7B (VMID buffer, G = +1) drives `C41` 1 uF directly; U7A feeds the gain network through the 74HC4052, whose common pin adds capacitance to the inverting input at 5 kohm source impedance. Both need a bench check of the step response.

### Schematic changes for the analog review (page 4, prepared 2026-11-15, **not yet in the PCB**)

* `R53` (0 ohm, 0402, C17168) between the new net `VMID_BUF` and `VMID`: pins 6 and 7 of the VMID buffer (U7B) now sit on `VMID_BUF`, all VMID loads (C41, ADC REFTS/REFBS/MODE, bias dividers, comparator) stay on `VMID` behind `R53`.
  With 0 ohm nothing changes electrically; a 10..47 ohm resistor isolates the 1 uF `C41` from the buffer if the bench shows ringing (COS2353SR datasheet: G = +1 with more than about 100 pF).
* `C58` (3.3 pF, C1565, **not in the BOM**, i.e. do not place) across the gain network (`OPA_OUT` to `OPA_INN`): optional compensation of the capacitance at the inverting input (74HC4052). Fit only if the step response rings; a smaller value (1 pF) suits the x11 setting better (100 k feedback).
* **Analog supply `+3V3A` for the ADC (island B, schematic done, PCB open):** pi filter `+3V3` -> `C59` (1 uF) -> ferrite `L3` (BLM18PG121SN1D, C14709, as L1/L2) -> net `AVDD_F` -> `R54` (2.2 ohm 0603, C22939, 1 %, 100 mW) -> `+3V3A` with `C31` (1 uF), `C33` (10 uF)
  and the new `C73` (1 uF). Assignment (final): on `+3V3A` are MS9280 AVDD (pin 28) with `C31`, `C33`, `C73`, the op-amp U7 (pin 8) with `C55`, the analog switch U9 (pin 16) with `C47` and the VMID divider `R16` (so that `VMID` = AVDD/2 as the MS9280 mid-scale mode requires).
  On `+3V3` stay: MS9280 DRVDD (pin 2) with `C32` (drives the ten data outputs), the field comparator U8 with `C49` (rail-to-rail edges at 13.56 MHz, the noisiest part next to the front end) and the clamps `D6`, `D7` (overload current into the robust rail).
  U7 matters most: the COS2353SR data sheet only gives the DC PSRR (90 dB), at 1..13 MHz the rejection is much lower (my estimate), and U7 sits directly in front of the ADC.
  Why 2.2 ohm: the CLK pin may not exceed AVDD + 0.3 V and the FPGA drives it with 3.3 V, so the drop must stay below about 0.1 V (2.2 ohm x 32..37 mA = 0.07..0.08 V, AVDD about 3.2 V); the resistor also damps the L-C resonance of the ferrite with
  the capacitors (about 0.2 uH and 12 uF, roughly 100 kHz). The ferrite gives the attenuation at 13.56 and 81 MHz that a resistor alone cannot (estimates, not measured). The ADC current at 13.56 MHz is not known (31.7 mA typ, 36.7 mA max
  at 35 MHz): measure the voltage across `R54` on the first board. Earlier part numbers I proposed were wrong (C11702 is 1 kohm): the device name was checked after placing (C22939 = 2.2 ohm, 0603).
  PCB: an L-shaped `+3V3A` pour island on L2 only (GND planes stay unbroken): the left analog strip (U9 99/10, C47 93/12, C55 95/17.5, U7 98/20, R16 93/23 mm; U8, D6, D7, C49 at y 27 to 34 stay outside), the corridor at the top (only ADC reference caps) and the analog half of U6 (pins 15 to 28); `R54`, `L3`, `C59`, `C73` in the corridor, the islands' boundary must not be crossed by tracks on L1 (their reference is L2),
  the ADC data bus leaves on the digital half of the package. The vias of the pads that moved to `+3V3A` (U6 pin 28, C31, C33, R16, C73, R54 pin 2) must get the island net; `C59`, `L3` pin 1 and R54 pin 1 side stay on `+3V3`/`AVDD_F`.
* MS9280 pin 20 (CLAMPIN) tied to `VMID` (the pin is a high impedance input, CLAMP is low).
* Importing these into the routed PCB needs: tie pin 20 to pin 21 (VMID) with a short track, split the VMID net at U7B pins 6/7 with `R53`, place `R53` and (optionally) `C58`.

### MS9945 (CCD analog front end) as an ADC replacement: not recommended

MS9945 V1.3: CDS + VGA 5.3..41.1 dB (10 bit, 0.035 dB/step) + dark pixel clamp + 12 bit ADC, 40 MSPS, 2 V full scale, DNL +-0.5 LSB, total output noise 1.2 LSB rms (about 0.6 mV rms), 3 V, 140 mW,
QFN32, serial 3-wire control, 1 ms power-up calibration, needs SHP/SHD/DATACLK/CLPOB/PBLK timing. Versus the MS9280 (SNR 48 dB at 2 V) it is roughly 13 dB better at full scale and about 19 dB better input referred (my estimate).
It was designed for CCD signals: the output is the difference of two samples (SHD minus SHP), which for a continuous envelope acts like a differentiator (about -14 dB for 847.5 kHz at one sample spacing) and defeats the gain; the clamp loops need pixel timing. A different package, five extra timing signals and a new layout near the ADC come on top.
A plain 12 bit pipeline ADC would be the cleaner upgrade if the bench shows that the ADC noise limits the range (the Schottky detector dead zone of about 0.2 to 0.3 V probably limits earlier).

## Coil

Model: Neumann integral for straight segments (`hardware/eda-scripts/coil/coil.py`), strip GMD, no parasitics.

| Outer size | w / gap | Turns | L | Rdc |
|---|---|---|---|---|
| 81 x 50 mm | 0.5 / 0.4 mm | 3 / **4** / 5 | 1.6 / **2.7** / 3.9 uH (corner-start geometry) | 0.70 / 0.94 / 1.17 ohm |

The built geometry (feed pair on the right edge, `hardware/eda-scripts/coil/gen_coil.py`) gives about 2.9 uH and 0.98 ohm.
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

`hardware/eda-scripts/placement/place.py`: simulated annealing on bounding boxes derived from pad geometry; cost = weighted half-perimeter
wire length (GND ignored, supplies low weight, analog/clock nets high), attraction of decoupling caps to their pins, soft
anchors for the big ICs, large penalty for overlaps and for the coil zone. Several seeds were run; seed 53 was applied.
The USB-C connector is fixed at the right edge centre (rotation 90; the orientation is confirmed by the prototype).

## Open points / next steps

(The list from the design phase is done: routed, USB-C orientation and footprints confirmed by the prototype, C43 / C44 decided, input capacitors placed, BOOTSEL switch SW2 fixed (schematic / layout error, 2026-12-03), stack-up, JLCPCB part classes and netlist checked (2026-12-03), gateware and firmware run on the board.)

1. Antenna tuning: not needed for now (works as built with plenty of signal); optional later (measure the coil, adjust C43 / C76). Bench 2026-12-05: removing C43 (6.8 pF) gave slightly better sniffing and unchanged emulation, adding capacitance (detune switch) was worse; C43 to be left out (DNP) in the next revision, the design files (schematic, BOM) are not changed yet.
2. Gain stage: the lowest step is now x1.47 (R25 4.7 k || C77 47 pF instead of 0 ohm, 2026-12-03) and stable; next to a reader the card side is too weak at x1.47,
   so the AGC stays at x2 (`docs/agc.md`). A lower gain without losing the card side would need a different stage design.
3. Type B sniffing on the bench.
