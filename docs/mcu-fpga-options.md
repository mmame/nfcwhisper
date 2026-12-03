# Options for the FPGA/MCU part (comparison, 2026-11-14)

> **Historical document** (design phase, before the hardware existed): kept for the reasoning. The current state is in the main `README.md`, `gateware/README.md` and `docs/firmware-architecture.md`.

Trigger: the gateware (`gateware/`) functionally works in simulation but `top_sniffer` does not place in the GW1NZ-LV1 (LUT4 1038 of 1152, 90 %),
and the type B tag demodulator is still missing. Three ways forward are compared. Nothing in the schematic was changed.

Sources: AGM *AGRV2K datasheet* (18 pages, szlcsc copy) and AGM *AG32 MCU data sheet* revision 1.0 (108 pages, agm-micro.com, `AG32_DATASHEET_202303.pdf`), both read as
text (pypdf); LCSC listing C7541224 (AG32VF303CCT6) for price/stock (a snapshot, 20 pieces in stock when seen, 1.12 to 1.85 USD); web search for the tool chain.
Items marked *(not verified)* were not found in a document.

## A. Stay with GW1NZ-LV1QN48 and optimise (current design)

* Open flow works (Yosys, nextpnr-himbaechel, Apicula, smoke-tested; no hardware loaded). Gowin EDA was not tried.
* Savings must come from architecture: share the A/B paths (only one protocol at a time), drop the 120-FF delay line, narrower accumulators.
  8-bit samples alone only save about 90 LUT4. The type B tag demodulator still has to fit.
* No hardware change. Chip about 5.56 USD (old BOM estimate), plus 1.2 V LDO/ferrite, RP2040 (0.82 USD), W25Q16 (0.92 USD).

## B. AGRV2KL48 (AGM 2K-LUT CPLD, LQFP-48 7x7) next to the RP2040

Facts from the AGRV2K datasheet:

* 2K LUT4 (the text also says "2K slices"), 4 block RAMs of 8 kbit (M9K), 1 PLL (5 output counters), up to 4 global clock pins (on the LQFP-48 only
  one pin is marked as global clock: pin 2), instant-on from internal flash, 3.3 V only (VDD33), JTAG/ISP, on-chip oscillator 8 MHz, -40 to 85 C.
* LQFP-48 pinout: 5 VDD33, 4 GND, 4 NC, NRST (7), TMS (34), TCK (37), the other 32 pins are user I/O. TDI/TDO are not listed *(not verified how programming
  uses them)*. Needed here: ADC 10 + OTR + clock out + clock in + 5 SPI + FIELD_CLK = about 19 pins.
* Timing (max): LUT 1.11 ns, register setup 0.66 ns, clock-to-out 0.46 ns, routing 0.4 to 0.7 ns: 13.56 MHz is far inside the limits.
* PLL clock inputs must come from the clock pins on the same side, not from general I/O: with one clock pin on the L48 the 13.56 MHz oscillator takes it,
  FIELD_CLK would be an ordinary logic input.
* Ordering: the datasheet says the AGRV2K name is only used in AGM software and that the part is ordered under the AG32VF MCU number of the same package.
  LCSC also lists an "AGRV2KL48" (C41397168); price and stock *(not verified)*.

Consequences: new footprint (LQFP-48 instead of QFN-48) and new pin map, 1.2 V rail and Gowin configuration pins (RECONFIG_N/DONE/READY, MODE0/1, JTAGSEL_N)
disappear, bitstream loading by the RP2040 needs AGM's protocol *(not verified; an open USB-Blaster clone on an AGRV2KQ32 was mentioned in web results, not checked)*.
Tool chain: AGM "Supra" (proprietary, Windows/Linux). No open flow found for the AGRV2K fabric (Yosys/nextpnr work exists only for other AGM parts according to web results).
Verilog and the Icarus testbenches remain valid; synthesis and timing numbers would have to be redone in Supra.

## C. AG32VF303 (RISC-V MCU + the same 2K CPLD fabric in one chip), LQFP-48

Facts from the AG32 data sheet:

* AG32VF303: RISC-V, 208 MHz (this data sheet; other pages say 200 or 248 MHz), 128 KB SRAM, flash 256 KB or 1 MB depending on the variant (LCSC lists the CCT6 with 256 KB),
  USB full speed + OTG, 5 UART, 2 I2C, SPI, CAN, 3 x 12-bit 1 MSPS ADC, 2 DAC, 2 comparators, RTC. Single 3.0 to 3.6 V supply, internal regulator for the 1.2 V domain.
* The FPGA core is only described by its I/O structure (programmable drive, slew, pull-up, Schmitt trigger). The memory map has an "External AHB" window
  0x6000_0000 to 0x7FFF_FFFF, which suggests that the fabric appears as a memory-mapped peripheral. How fast, with which signals, and which pins are shared between
  MCU peripherals and fabric is *not in this data sheet*.
* LQFP-48 pins: 7 power/analog supply, OSC_IN/OSC_OUT, OSC32_IN/OUT, NRST, BOOT0, and about 35 pins marked IO (including JTAG TMS/TCK/TDI/TDO/NJTRST and USB DM/DP on pins 32/33).
  The oscillator pins probably do not serve as general I/O *(not verified)*.
* The LUT count is stated differently: the AGM product page says 2K CPLD, another AGM-affiliated page says 6K LUT *(conflict, not resolved)*.
* Price/stock on LCSC (C7541224): 1.12 to 1.85 USD, only about 20 pieces in stock at the time *(snapshot)*.

If it works, one chip would replace GW1NZ, RP2040, W25Q16 and the 1.2 V rail, and the SPI link between FPGA and MCU would turn into an internal bus (the SPI bandwidth
limit of about 2.2 MHz disappears). Risks: unknown FPGA-MCU interface details, unknown number of pins left after USB/JTAG, the firmware tool chain (AGM SDK, reportedly PlatformIO
based *(not verified)*) and the Supra flow are new for this project, a dependency on one vendor, the existing firmware plan (RP2040, PIO) would change.

## Summary table

| | A: GW1NZ + RP2040 | B: AGRV2KL48 + RP2040 | C: AG32VF303 alone |
|---|---|---|---|
| Logic | 1152 LUT4 (full at 90 %) | 2K LUT4 | 2K (6K?) |
| Hardware change | none | footprint, pins, programming path | whole MCU/FPGA section |
| Tools | open flow (tested), Gowin EDA | Supra (not tried) | Supra + AGM SDK (not tried) |
| Supplies | 3.3 V + 1.2 V | 3.3 V | 3.3 V |
| Chips | 3 + LDO | 3 | 1 |
| Biggest unknown | will the optimised design fit | programming from the RP2040 | FPGA-MCU interface, free pins |

## Proposed next step (not started)

Get the AGM Supra tool and the AG32 documentation for the FPGA/MCU interface (SDK examples), synthesise `iq_corr` + detectors in Supra to see the real LUT
numbers, and decide between B and C only then. Option A remains the fallback without any hardware change.

## Option B in detail (check of 2026-11-14, after option C was dropped for availability reasons)

Availability (web snapshot, not a reliable stock figure):
* LCSC C41397168 (AGRV2KL48, LQFP-48 7x7): 174 pieces in stock, 1.84 USD at 1 piece to 1.12 USD at 1000+, tray of 250. Chipmall: 51 pieces. One distributor via RFQ: 119 pieces.
* JLCPCB lists the part under a different number (C9900044963) as "unavailable for purchase, usable for assembly" with 0 stock, i.e. JLCPCB assembly of this chip is
  unclear and would have to be asked (consigned parts or other assembly service). Single manufacturer (AGM), stocks in the low hundreds.
  Compared with the GW1NZ (about 489 pieces seen earlier) that is the same order of magnitude, not a clear improvement.

Programming and board circuit:
* AGM's guide (2023-05-14) programs the AGRV2K with a **J-Link or AGM DAP-Link (CMSIS-DAP) from Supra, Tools > Program, BIN file**, device ID check 40200001. The USB-Blaster path is
  *not* for the AGRV2K. The page does not name the interface (SWD or JTAG), the pin assignment or the needed resistors, so a header with TMS, TCK, NRST, 3V3 and GND
  is a reasonable guess *(not verified)*.
* The bitstream is stored in the chip's own flash (instant-on). The RP2040 no longer has to load a bitstream at boot, which removes the Gowin JTAG/RECONFIG/DONE/READY wiring.
  Programming the chip from the RP2040 itself would need AGM's protocol *(not documented, not verified)*; during development an external DAP-Link/J-Link on a header is the documented way.

Tool chain (forum reports, partly one user's opinion):
* Supra: download from a Baidu share or an archive.org mirror (unofficial, verify before running), a licence file is imported into Supra. The native flow uses Yosys for synthesis (forum),
  but users report place-and-route errors and a missing-file error in the native flow with Supra 2025.03, and a working combination of Supra 2023.02 with Quartus 13.1 (Standard edition required,
  Lite does not work). Verilog is the safe language; VHDL/SystemVerilog only through Quartus. IP such as the PLL was optimised away by Quartus in one report.
* No fmax numbers other than the slice timing table in the datasheet; the claim "13.56 MHz is easy" rests on the LUT/routing delays (about 2 to 3 ns per level).
* I have not installed or run Supra. Whether `iq_corr` and the detectors synthesise in it, and the real LUT count, is unknown.

Pin plan on the LQFP-48 (proposal only): the 13.56 MHz oscillator on pin 2 (the only clock pin), ADC data D0..D9 and OTR, ADC clock out, 5 SPI pins, FIELD_CLK, 4 spares on the
remaining 32 user pins; NC pins 3 to 6 stay open.

Verdict: electrically and pin-wise option B fits and removes the 1.2 V rail. The risks are the tool chain (Supra maturity, unofficial download, Quartus dependency in the fallback flow),
programming from the RP2040 (undocumented) and JLCPCB assembly availability. A cheap way to reduce the main risk before touching the schematic: synthesise the existing Verilog in Supra.

### Supra test result (same day)

Supra 2026.03 (unofficial archive.org copy, hash equal to the archive's list) was unpacked outside the repository and driven from the command line (`gateware/supra/run_supra.sh`).
The complete `top_sniffer` maps (Yosys inside Supra, 1 M9K block inferred for the FIFO), places and routes for AGRV2KL48 and produces `top_sniffer.bin`:
**968 of 2112 LUTs (45 %), 582 registers (27 %), Fmax 43.7 to 45.1 MHz at a 13.57 MHz constraint.** That leaves about 1100 LUTs for the type B tag demodulator and more.
One routing failure (carry chains of signed 12-bit arithmetic in `reader_a_det`) had to be worked around in the RTL; this suggests that arithmetic-heavy code needs checking in Supra
with every change. From the vendor's application guide (OCR text, `MANUAL_AGRV2K_4.2_Native`): 3.3 V supply (separate supply through a ferrite bead recommended), programming through
the two-wire Compact-JTAG (TCK/TMS) with a J-Link or the AGM DAP-Link (CMSIS-DAP), NRST optional (internal pull-up), global clock and PLL input only on the IO_GB pin, M9K RAM at most 4 KB in total,
Native flow accepts Verilog only, PLL IP is generated by Supra, internal 8 MHz oscillator available. The device is programmed through the debug port of the AG32 core (OpenOCD is part of Supra);
the flash of the die holds the configuration (log line `agrv2k.FLASH size = 1024kbytes`). Still unknown: programming from the RP2040 (a CMSIS-DAP firmware on the RP2040 may work with Supra/OpenOCD, not tried),
JLCPCB assembly availability.

## Decision (2026-11-14)

Option B (AGRV2KL48 next to the RP2040) was implemented in the schematic: page 3 now carries the AGRV2KL48 (LQFP-48) with VDD33 through ferrite L2 (`+3V3_F`), a 6-pin
programming header (3V3, TMS, TCK, NRST, free, GND), the 13.56 MHz oscillator on the global clock pin 2 and the interfaces on the pins of `gateware/supra/top_sniffer.ve`; page 1 lost the
1.2 V regulator; page 2 lost the Gowin-specific nets (TDI, TDO, DONE, READY, MODE) and carries FPGA_NRST on GPIO26. The PCB was not touched (run *Update PCB* and place again).
Open: programming from the RP2040, JLCPCB assembly of the AGRV2KL48, a possible second ADC footprint (12 bit), gain control by the FPGA.

## Option D: AG10KL144 (AGM, 10K LUT, LQFP-144), checked 2026-11-14

Facts from the AGM FPGA data sheet (rev 1.1, 18 pages, LCSC copy C133763) and the LCSC page; AGM markets it as a replacement for Altera EP3C5E144 / EP4CE6E22 / EP3C10E144 (reseller page, pin
compatibility not verified):

* SRAM-based FPGA, AG6K 6400 LUTs / AG10K 10K LUTs (Supra reports 10960 LUT sites), 414 kbit block RAM (M9K), **up to 23 embedded 18 x 18 multipliers** (each as two 9 x 9), **2 PLLs**, 3 + 4 dedicated
  clock pins (PLL input only from the clock pins of the same side), up to 179 user I/O for the family (the LQFP-144 has fewer; the pin map of the similar AG16KL144A lists 92), LVDS and 3.3/2.5/1.8/1.5 V I/O,
  junction temperature -40 to 100 C.
* **Supplies:** VCCINT 1.2 V (1.15 to 1.25), VCCIO 3.3 V, VCCA 2.5 V for the PLL regulator: **three rails again** (the 1.2 V regulator removed with the GW1NZ would come back, plus 2.5 V).
* **Configuration:** SRAM, loaded at every power-up: active serial from an SPI flash, passive serial from a host (the RP2040 could do that, bitstream in its own flash) or JTAG (USB-Blaster, supported by Supra
  for this family; the AGRV2K needs J-Link/DAP-Link). The pin-out printout and the configuration pin names are *not in the data sheet* (not verified; if the part is pin compatible with the EP3C5E144 the
  Cyclone III handbook would apply).
* **Price / stock (snapshots, unreliable):** LCSC C133763 about 2.6 to 3.4 USD (84 to 728 pieces); JLCPCB lists it as C9900008472, "unavailable for purchase, usable for assembly" (as for the AGRV2KL48).
* **Our gateware in Supra** (current RTL without the PLL, placeholder pins): **LUTs 1795 of 10960 (16 %)**, registers 958, Fmax 45 MHz at the 13.56 MHz constraint, bitstream generated. The 84 % packing limit of the
  AGRV2KL48 disappears; the PLL IP would have to be generated for this family (not tried).

What it would buy: the LUT/packing pressure goes away (type B phase tracking, more registers, idle suppression are no longer a problem), multipliers for a real NCO/I-Q mixer (direct sampling, section 8.5/8.6 of
`firmware-plan.md`), RAM for raw sample capture (414 kbit is about 40000 10-bit samples = 3 ms at 13.56 MS/s), 2 PLLs, enough pins for a second ADC. What it costs: a new schematic page and footprint
(LQFP-144, 20 x 20 mm), the 1.2 V and 2.5 V regulators, configuration (flash or loader), the missing pin-out documentation, and more board area. Price and tool chain (Supra) are the same class as for the AGRV2KL48.
Recommendation: worth it if direct sampling / raw capture / DSP are on the roadmap; for the passive A/B sniffer alone the AGRV2KL48 fits (84 %) but has no reserve.


## Decision 2 (2026-11-14): AG10KL144

The schematic was changed again, now to the AG10KL144 (option D): page 1 (1.2 V and 2.5 V regulators), page 3 (LQFP-144 symbol, decoupling, passive serial configuration nets, JTAG header, MSEL resistors) and page 2
(RP2040 nets DCLK, DATA0, nCONFIG, CONF_DONE, nSTATUS, TDI, TDO). No configuration flash: the RP2040 loads the bitstream (user decision). Gateware: the same RTL, PLL type **PLLV** at 81.36 MHz
(6 x 13.56 MHz; the PLL and PLLVE types crash af.exe on this device in Supra 2026.03; a 108.48 MHz PLL gave only 0.4 ns setup slack, 81 MHz gives about 3.8 ns), pin file for the LQFP-144.
Supra result: **1791 of 10960 LUTs (16 %), 958 registers, PLL 1 of 2, bitstream (slave file 81 kB), fast domain Fmax about 118 MHz against 81.4 MHz (setup slack 3.8 ns)**; both top-level testbenches pass.
The AGRV2KL48 variant (files in `gateware/supra/agrv2k_version` and `hardware/eda-scripts/layout/agrv2k_version`) is kept for reference.
