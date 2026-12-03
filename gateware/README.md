# Gateware (Verilog, own design)

**Current state (2026-12-03): version 10 runs on the board** (sniffer type A with field locked sampling, card emulation type A; type B sniffing implemented, checked in the Verilog simulation only, not yet tested on the bench); AGM Supra about 4800 of 10960 LUTs,
Fmax 86 MHz in the 81 MHz domain; bitstreams in `bitstream/`. The sections below are the development log in order; LUT counts and "not on hardware" remarks in older sections are history.

* `rtl/iq_corr.v` - I/Q correlator for the 847.5 kHz subcarrier (16-sample window, output |I|+|Q|).
* `sim/tb_iq_corr.v` - testbench, compares bit-exactly with the Python model (`model/gen_vectors.py`).

Run (OSS CAD Suite on the PATH, from `gateware/sim`):

    python ../../model/gen_vectors.py .          # writes vec_codes.hex, vec_amp.hex, prints the sample count
    iverilog -g2012 -DNSAMP=<samples> -o tb.vvp ../rtl/iq_corr.v tb_iq_corr.v && vvp tb.vvp
* `rtl/tag_a_det.v` - type A tag detector stage: 16-window idle calibration, thr = mean + 2*(max-mean) + margin, one tick bit per window.
  Testbench `sim/tb_tag_a_det.v` (`-DNWIN=971`) matches the integer model `model/iq_a_hw.py` (955 ticks, 0 errors).

Yosys `synth_gowin` (not placed): `iq_corr` about 49 LUT4 + 109 ALU + 50 FF, `tag_a_det` about 16 LUT4 + 83 ALU + 57 FF, out of 1152 LUT4 on
the device (ALU cells are carry-chain LUTs, counted here as LUTs). Expect roughly 300 LUT for the two blocks.
* `rtl/reader_a_det.v` - type A reader (pause) detector: baseline from 256 idle samples, hysteresis `drop_on`/`drop_off` relative to the baseline,
  per-sample `carrier` and per-window `win_pause`. Testbench `sim/tb_reader_a_det.v` (`-DNSAMP=15536`) is bit-exact with `model/reader_a_hw.py`.
  Against the generator's ground truth the window flags match 100 % at gains x1..x11 (thresholds scaled with the gain; ideal levels, one REQA frame).
  Synthesis estimate: about 17 LUT4 + 75 ALU + 47 FF.
* `rtl/reader_b_edge.v` - type B reader edge detector (10 % ASK): d = x[n] - x[n-12], idle noise calibration (samples 24..255), threshold from the
  first edge, outputs edge events (16-bit sample time, direction). NRZ reconstruction is left to the downstream stage (RP2040 or a later block).
  Testbench `sim/tb_reader_b_edge.v` (`-DNSAMP=7656 -DNEXP=16`, vectors from `model/gen_vectors_b.py`) is bit-exact with `model/readerb_hw.py`,
  which finds the same 16 edge times as the float detector `readerb.py` (REQB-like frame of 3 bytes, gain x2, 1 mV noise, ideal levels).
  Synthesis estimate: about 65 LUT4 + 139 ALU + 215 FF (120 of them are the 12-sample delay line).

## Place and route result (`syn/`, open flow, GW1NZ-LV1QN48C6/I5)

`syn/top_test.v` puts the four blocks on the real pins (ADC data 10 bit, OTR, clock pin 47, ADC clock output pin 21, one folded output on pin 38).
Flow: `yosys synth_gowin -json` then `nextpnr-himbaechel --device GW1NZ-LV1QN48C6/I5 --vopt family=GW1NZ-1 --vopt cst=top_test.cst --freq 13.56`.
Result (2026-11-14): **LUT4 799 of 1152 (69 %)**, of which 462 are ALU (carry) cells, DFF 383 of 864, IOB 14 of 48, no BSRAM used;
timing passes at 13.56 MHz, maximum frequency reported 43.6 MHz (one run 61.5 MHz; the router result varies). Not included yet: type B tag
(BPSK) demodulator, FIFO (BSRAM is free), SPI slave, register file, timestamps. About 350 LUT4 are left for these, so width/sharing
optimisations (8 bit samples instead of 10, shared delay line, narrower accumulators) are likely needed. No bitstream was loaded on hardware.

Experiment (not committed as code): the same top with 8-bit samples (top 8 of the 10 ADC bits, thresholds divided by 4) gives LUT4 709 of 1152
(61 %), i.e. only about 90 LUT4 less, and 44 MHz maximum frequency. The tag detector port width was not narrowed in that run. Using 8 bits alone
does not solve the budget and costs resolution; the larger savings have to come from architecture (sharing the delay line and accumulators,
time-multiplexing the A/B paths since only one protocol is sniffed at a time).

## Top level with FIFO and SPI (2026-11-14)

* `rtl/event_pack.v` - mode A: per 4 windows a byte `{reader[3:0], tag[3:0]}`, two bytes per 16-bit word; mode B: reader edge words `{1, dir, time[13:0]}`
  plus sync words `{0, n[15:1]}` every 8192 samples.
* `rtl/fifo16.v` - 512 x 16 FIFO (first-word-fall-through, overflow flag). `rtl/spi_slave.v` - SPI mode 0, 16-bit words, commands: FIFO stream read,
  register read, register write; everything in the 13.56 MHz domain (SCK below about 2.2 MHz; a faster internal clock/PLL would allow more).
* `rtl/top_sniffer.v` - register file (mode, run, flush, margin, drop thresholds, IRQ level, id 0xA5, version), detector blocks, packer, FIFO, SPI.
* `sim/tb_top_sniffer.v` - end-to-end test with an SPI master model: register write (run), 15536 ADC samples of the REQA/ATQA scenario, read id and level,
  read 119 FIFO words over SPI. Result: **119 of 119 words identical** to the Python model (`model/gen_vectors.py`, `vec_spi_words.hex`).
  Run: `iverilog -g2012 -DNSAMP=15536 -DNEXP=119 -o tb5.vvp ../rtl/*.v tb_top_sniffer.v && vvp tb5.vvp` from `sim/` after generating the vectors.
  Mode B through the top level is not tested yet.

**Place and route of `top_sniffer` fails** (nextpnr, `syn/top_sniffer.cst`): LUT4 1038 of 1152 (90 %), ALU 544, DFF 605, "unable to find legal placement
for all cells". Yosys per-module numbers (LUT4 + ALU): reader_b_edge 212, iq_corr 158, tag_a_det 96, reader_a_det 92, event_pack 54, fifo16 46,
top 37, spi_slave 20 (sum about 715; nextpnr adds pass-through LUTs in front of flip-flops, which is why its count is higher).
Next steps are either optimisation (share the A/B paths, narrower accumulators, remove the 120-FF delay line by reusing the correlator samples) or a larger
FPGA (not decided; a larger part means a new schematic symbol, pin map and layout).

## AGM Supra flow for the AGRV2KL48 (option B in `docs/mcu-fpga-options.md`), 2026-11-14

`supra/run_supra.sh <work dir>` runs, without the Supra GUI, the same steps as Supra's Native mode: Yosys (inside Supra) maps `rtl/*.v`, `af.exe` places, routes and
writes `top_sniffer.bin` (plus `_master.bin`, `.prg`, `.svf`). Inputs: `supra/top_sniffer.ve` (pin file, proposal for the LQFP-48: clock on PIN_2 = the only global clock
pin, ADC data PIN_10..19, OTR 20, ADC clock 21, SPI 22/25/26/27, IRQ 28) and `supra/top_sniffer.sdc` (13.56 MHz). Supra 2026.03 (from an unofficial archive.org copy whose SHA1
matches the archive's file list; vendor binary, trialware licence file inside the zip) is unpacked outside the repository; set `SUPRA=` to its folder.

Result for `top_sniffer` (everything of `rtl/`): **LUTs 968 of 2112 (45 %), registers 582 of 2112 (27 %), 1 M9K block (the FIFO); Fmax 43.7 to 45.1 MHz against the
13.57 MHz constraint; bitstream generated.** Not done: loading it into a chip (no hardware, no DAP-Link/J-Link), simulation of the routed netlist, the type B tag demodulator.
Two things had to be changed in the Verilog for the router: `reader_a_det` now uses unsigned comparisons with registered thresholds (a signed 12-bit subtraction
produced carry chains that `af.exe` could not route: "None dedicated carry chain" / "Out of order carry chain", reproduced and fixed with a small test module). Pause evaluation
now starts with sample 257 instead of 256; `model/reader_a_hw.py` was adapted, all testbenches still match bit-exactly (A reader 971 windows, top level 119 SPI words).
The nextpnr/GW1NZ numbers above are not comparable one to one: the Supra mapper reports 964 LUT4 for the same design before packing.


## Type B tag demodulator (2026-11-14)

* `rtl/tag_b_demod.v` - BPSK demodulator on the per-window I/Q values (`iq_corr` now also outputs signed `i_out`/`q_out`) and the tick of `tag_a_det`:
  burst detection, reference vector from 6 windows of the unmodulated burst (reduced to 5 bit signed by shifts), SOF found by the dot product against the reference
  (first window with `d < -T`), then one decision per ETU (8 windows). The reference set-up takes about 40 clocks, so the next 3 windows are dropped: a burst must last
  at least 12 windows (ISO 14443-2 asks for far more). A `hold` input (56 windows after every reader edge, about the minimum TR0 guard time) suppresses false locks on the decaying
  AC-coupling transients of the reader frame (found in the combined test: without it the demodulator produced spurious SOF/bit events inside the reader frame).
* `rtl/event_pack.v` mode B words changed to `{type[2:0], payload[12:0]}`: 000 sync (n[14:2], every 8192 samples), 010/011 reader edge falling/rising (time[12:0]),
  100 tag SOF (window index mod 512 times 16), 101 eight ETU decisions (oldest bit in the MSB), 110 end of frame (bit count and the remaining bits).
* Tests, all bit-exact against the Python models: `sim/tb_tag_b_demod.v` (94 events of a 7-byte frame, 0 errors), `sim/tb_top_sniffer_b.v` (type B reader frame + tag frame through the
  top level and SPI: 16 reader edges, 13 tag words, sync words, 0 errors; vectors from `model/gen_vectors_bm.py`), mode A top test unchanged (119 words).
  Models: `model/tagb2.py` (frame generator and integer demodulator), `model/run_b_tag2.py` (sweeps): 0 bit errors of 92 for tag modulation 3 % and above at all gains,
  1 % from gain x2, 0.3 % only at x11; sample-clock offset up to 300 ppm, fails at 1000 ppm (no phase tracking yet); alignment independent.
* Supra (`supra/run_supra.sh`, now with this module): **LUTs 1529 of 2112 (72 %), registers 909 (43 %), Fmax about 50 MHz at 13.57 MHz, bitstream generated.**
  The first versions of the demodulator did not fit (2045 LUTs) or failed in the router (signed 27-bit compare); the current one uses LSB-first shift-and-add with one adder,
  in-place normalisation by single shifts, and no variable shifts. Remaining free: about 580 LUTs.
* Known limits: no phase tracking (fixed reference from the burst), SOF accepts the first strongly negative window (grid error up to about 1/8 ETU), tag frames are not checked
  for start/stop bits or CRC (the RP2040 does that), the reader-side `hold` delay is a guess, signal levels in the model are guesses.


## Differential detection in `tag_b_demod` (2026-11-14)

The fixed reference vector of the type B demodulator failed at sample-clock offsets of 600 ppm and more (the subcarrier phase rotates by 2*pi*ppm*1e-6 per window). Variants in
`model/tagb_track.py` / `model/run_track.py` (type B, m 3 %, gain x4.3, bit errors of 92): fixed reference 0 up to 300 ppm and 41..62 from 600 ppm; decision-directed reference tracking
0 up to 3000 ppm (13 errors at 5000 ppm with a slow filter); **differential detection 0 errors up to 5000 ppm**. Sensitivity is identical for all three (the limit is the subcarrier detection:
0.2 % at x11, 0.5 % at x4.3, 1.5 % at x2 in 8 seeds), so the simplest variant was implemented: each ETU's I/Q vector (sum of 8 windows) is compared with the previous ETU's vector
(reduced to 5 bit signed): same sign of the dot product = same bit as before. The first ETU is compared with the burst reference (logic 1). The ETU-end calculation (about 25 clocks, one
shared multiplier, one more shift loop) runs in parallel to the accumulation of the next ETU; the last bit of a frame is delivered before the end event.
Tests (bit-exact against `model/tagb2.py`): `sim/tb_tag_b_demod.v` with 100, 2000 and -3000 ppm (94 events, 0 errors each), `sim/tb_top_sniffer_b.v` (16 edges, 13 tag words), mode A unchanged.
Supra: see the numbers in the README section on the type B demodulator (about 1.6k LUTs).


## Level monitor for the gain control, re-arm bit, delay line in block RAM (2026-11-14)

* `rtl/agc_mon.v` + registers 9 and 10 of `top_sniffer.v` (version 2), control bit 3 = re-arm: see `docs/agc.md`. Test `sim/tb_agc_mon.v` (model `model/agc_mon_model.py`, 21761 cycles with injected rail samples
  and activity pulses): 0 errors. The module had to be made very small (4-bit clip counter, two interval flags instead of a 15-bit hold counter) because the AGRV2KL48 was nearly full:
  with a first version (+140 LUTs) the place-and-route failed ("not enough logic tiles, 136 > 132").
* `rtl/reader_b_edge.v`: the 12-sample delay line (120 flip-flops, which pack badly into the logic tiles) is now a 16 x 10 bit RAM with read-first behaviour (depth 11 plus the registered read gives x[n-12]);
  still bit-exact (16 edges). The Supra mapper reports two block RAMs (FIFO and delay line).
* Supra result of the complete design: **LUTs 1713 of 2112 (81 %), registers 874, Fmax about 44 MHz at the 13.57 MHz constraint, bitstream generated**; mode A (119 SPI words) and mode B tests unchanged.
  The router fails somewhere above about 1700 LUTs because of the logic-tile packing, so little room is left; further blocks need savings elsewhere.


## Idle suppression in mode A and 4096-sample sync words (2026-11-14)

* `rtl/event_pack.v` mode A now packs **7 windows per word** `{2'b00, reader[6:0], tag[6:0]}` and suppresses idle periods: the first 5 idle groups after activity are sent (the decoders need them), further ones are counted
  and sent as a gap word `{2'b01, count[13:0]}` before the next activity (or at 16380 windows). Model `model/apack.py`; the top-level test (`sim/tb_top_sniffer.v`, REQA/ATQA, 46 words) is bit-exact, a second
  run with 300000 idle samples (6 words, including a maximum gap word of 16380) too (the testbench memory was enlarged to 524288 samples for that).
* Mode B: sync words at n = 0 and every 4096 samples (before: 8192, none at n = 0); the receiver places the 13-bit event times within -4096 .. +4095 of the last sync. Test `sim/tb_top_sniffer_b.v` adapted (6 syncs, 0 errors).
* Supra: **LUTs 1827 of 2112 (86 %), registers 903, Fmax about 46 MHz, bitstream generated** (the idle suppression costs about 120 LUTs).


## SPI from the PLL clock (2026-11-14, gateware version 3)

* **Two clock domains.** The detectors and the packer stay on the 13.56 MHz clock; the FIFO, the SPI slave and the register file run on the **108.48 MHz PLL clock** (8 x, generated with
  `generate_pll pll1 -pll_type PLLVE -input_freq 13.56 -output_freqs {{108.48}} -fb_mode EXT_FEEDBACK`, files `supra/pll1.v`, `supra/pll1.ip`; the input is the global clock pin 2). SCK is oversampled,
  so it can be up to about 12 MHz (8 MHz in the firmware) instead of 2 MHz: 16-bit words at 8 MHz are 500 k words/s against 121 k words/s of the type A stream.
* **Crossings** (all in `rtl/top_sniffer.v`): packer words -> FIFO by a toggle plus a data holding register (16 FF; the first version without the holding register lost words that follow each other
  directly, found by the testbench); run/mode (2 FF), margin and pause thresholds (1 FF, quasi static), re-arm (toggle, 3 FF), activity/clip/sequence status (2 FF).
* **Simulation** uses `sim/pll1_model.v` (clkout0 = 8 x clkin, phase aligned, lock after 6 clocks); the testbenches run SCK at 10.8 MHz (period 92 ns). Both top-level tests pass bit-exactly
  (A: 46 words, B: 16 edges and 13 tag words). Testbench change: the start of the detectors is now `negedge dut.rst_d` (it follows the run bit by a few slow clocks).
* **Idle gap words count groups of 7 windows** now (a 12 bit counter instead of a 14 bit adder, saves LUTs); the IRQ level register was removed to save LUTs: **IRQ = FIFO holds at least 32 words** (register 7 reads 32).
* **Space (Supra): LUTs 1791 of 2112 (84 %), registers 958, PLL 1 of 1, bitstream generated.** The first version of the two-clock design did not fit (2 to 6 logic slices too many, the packer
  counts lonely flip-flops as slices): it was brought back by the group counter, one synchroniser stage for the thresholds and the fixed IRQ level. About 320 LUTs are left, but the packing limit is
  reached with little margin.
* **Timing (Supra, typical corner):** the 13.56 MHz domain Fmax 41 MHz, the **108.5 MHz domain Fmax only about 121 MHz (setup slack about 1 ns)**, slow -> fast crossing setup slack 1.7 ns. The report also lists a
  hold violation of -2.1 ns for fast -> slow paths; these are the asynchronous quasi-static control signals (flip-flop to flip-flop, the value is either the old or the new one, no correctness issue by design), but the
  constraint is not declared: a false-path or asynchronous clock group could not be added to the SDC because the generated clock is only created later by Supra (`Can not find clock u_pll|pll1|clkout0`).
  If the fast domain timing turns out too tight on the real chip, a PLL factor of 6 (81 MHz, SCK up to about 13 MHz) is the fallback.


## AG10KL144 (2026-11-14, gateware version 3)

* Target changed to the AGM AG10KL144 (10960 LUT sites, 23 multipliers, 2 PLLs, 414 kbit RAM). Pin file `supra/top_sniffer.ve` with the package pins of the schematic, device name `AG10KL144` in `supra/run_supra.sh`.
* PLL: `generate_pll pll1 -pll_type PLLV -input_freq 13.56 -output_freqs {{81.36}} -fb_mode EXT_FEEDBACK -output_phases {{0}} -output_duties {{50}}` (files `supra/pll1.v`, `supra/pll1.ip`); instance with the PLLV ports in
  `rtl/top_sniffer.v` (`clkout0en` tied high: polarity assumed, not verified), simulation model `sim/pll1_model.v` (6 x). The PLL and PLLVE types make `af.exe` crash (segmentation fault) on this device.
* **Result (Supra 2026.03): LUTs 1791 of 10960 (16 %), registers 958, multipliers 0 of 23, PLL 1 of 2; fast domain (81.36 MHz) Fmax about 118 MHz, setup slack 3.8 ns, clock crossing slack 4.2 ns; 13.56 MHz domain Fmax 44.6 MHz;
  bitstream `top_sniffer_slave.rbf` 81 kB.** The reported hold violation of -2.8 ns on fast -> slow paths concerns the asynchronous quasi-static control signals (see the AGRV2KL48 section). Both top-level
  testbenches (A: 46 words, B: 16 edges and 13 tag words, SCK 10.8 MHz) pass bit-exactly with the PLL model.
* With 10K LUTs the packing pressure is gone: the savings made for the 2K device (idle suppression, fixed IRQ level) could be reverted, and 23 multipliers (18 x 18) are available for an NCO/I-Q mixer.
* Not done: the real chip, PLL lock behaviour, the configuration sequence (sketch `firmware/app/fpga_config.c`), the pin-compatibility claim to the EP3C5E144.


## Card emulation (type A tag), version 4

`rtl/emu_rx.v` (Miller decoder), `rtl/emu_tx.v` (Manchester/OOK encoder, load modulation gate), `rtl/emu_core.v` (ISO 14443-3 state machine, answer buffer, FIFO forwarding), new registers 16..31 in `top_sniffer.v`, new output `load_mod` on pin 126, SPI register writes may now follow each other in one chip select. Tests `sim/tb_emu_core.v` and `sim/tb_top_emu.v` (0 errors), details in `docs/card-emulation.md`. The `NEXP` of the old top test is now 46 (the README text above says 119, from an earlier model version).


## Protocol detection, detection only (2026-11-15, gateware version 5)

* `rtl/proto_detect.v` observes the two reader detectors that run in parallel anyway (`reader_a_det`, `reader_b_edge`) and counts evidence for the protocol on the air:
  type A = a short pause (`car` low for 16 to 64 samples, about 1.2 to 4.7 us), type B = the long low level of the reader's start/end of frame (10 to 11 etu, counted when `car` is low for 1240 to 1440 samples
  or when two consecutive `reader_b_edge` events, falling then rising, are 1240 to 1440 samples apart). Counters saturate at 255, are kept in Gray code (one bit changes per count, so the 81 MHz domain reads them through a plain two flip-flop synchroniser) and are cleared by the re-arm bit.
  It does not change what the packer sends: the mode bit (register 0) still selects the stream.
* Registers: 11 `{4'b0, valid, last, seen B, seen A}` (last: 1 = the latest evidence was type B), 12 type A count, 13 type B count. The RP2040 decides (`firmware/app/fpga_if.h`: `REG_PD_FLAGS`, `REG_PD_A`, `REG_PD_B`; the `?` command prints them).
* Tests: `sim/tb_proto_detect.v` (`-DNCYC=26436`) is cycle-exact against `model/proto_detect_model.py` (pause widths at the limits, edge pairs, time counter wrap-around, same-cycle coincidence, saturation, reset): 0 errors. Through the top level
  (`sim/tb_top_sniffer.v` with `-DNSAMP=15536 -DNEXP=46`): type A frame -> flags 1001, A evidence 6, B evidence 0; (`sim/tb_top_sniffer_b.v` with `-DNSAMP=21761 -DNE=16 -DNT=13`): type B frame -> flags 1110, A evidence 0, B evidence 3. Mode A, mode B and the card emulation tests are unchanged and pass.
  Simulation: `iverilog -g2012 ... ../rtl/*.v pll1_model.v tb_top_sniffer.v` (oss-cad-suite, `PATH` needs its `bin` and `lib` folders).
* Supra: 3148 of 10960 LUTs (28 %, +144), 1604 registers, Fmax 37 to 42 MHz at the 13.57 MHz constraint (81 MHz domain 91 to 98 MHz). New bitstreams in `bitstream/` (still uncompressed, 335064 bytes).
* Limits: the thresholds (pause widths 16 to 64 samples, start of frame 1240 to 1440 samples) are first guesses from the standard's timing and need real signals; strong-field AC-coupling effects, noise bursts, ISO 15693 and FeliCa are not handled (a frame check by CRC/parity in the RP2040 should confirm the detection).
  Not done yet: a protocol tag in the FIFO words (needed to send A and B at the same time) and the automatic choice of the tag demodulator.


## Protocol tag: dual mode (2026-11-15, gateware version 6)

* Control register bit 4 (`dual`, firmware `CTRL_DUAL`, console command `d`): the type A and the type B packer run side by side and `rtl/stream_mux.v` merges their words into one FIFO stream. Both word formats stay as they are;
  a **marker word precedes every change of the stream**: `0xF000` = the following words are type A words, `0xF001` = type B words. The top nibble `0xF` occurs neither in the A format (top two bits 00/01) nor in the B format
  (top three bits 000, 010, 011, 100, 101, 110) nor in the card emulation words (`0xE...`). The first word after a flush is always preceded by a marker; the receiver drops words before the first marker (`firmware/proto`: `dual_feed_word`).
  Without bit 4 the FIFO carries exactly the words of the single modes (register 0 bit 0 selects A or B), which are unchanged bit for bit.
* Each stream has an 8 word queue in the mux (the B packer writes up to 5 words on consecutive clocks, the A packer up to 2; the waiting stream must be buffered while the other one is sent). A sticky overflow flag is register 9 bit 2 (never set in the tests).
* What the tag does not do: it does not decide which stream is "right". In dual mode the A packer also produces words while a type B tag answers (the BPSK subcarrier looks like activity to the type A tag detector: 177 A words
  next to 16 B edges and 13 B tag words in the type B test), and the B detector reports edges for type A pauses. The RP2040 should use the evidence counters (registers 11 to 13) to ignore the stream that has no valid frames.
* The known limitation that was found while designing this (the type B edge detector locking its threshold on a type A pause) is fixed, see the next section.
* Tests: `sim/tb_stream_mux.v` (random bursts of both streams, 80000 words, order and content checked via the markers: 0 errors, no overflow); `sim/tb_top_dual.v` through the top level and SPI with the signals of the single mode tests
  (`-DDUAL_A -DNSAMP=15536 -DNEXP=46`: the type A stream is identical to the single mode result, 46 words, plus 16 type B words and 19 markers; `-DDUAL_B -DNSAMP=21761 -DNE=16 -DNT=13`: the type B stream is identical, 16 edges, 13 tag words, 6 syncs, plus 177 type A words and 66 markers).
  Single mode A and B (`tb_top_sniffer*.v`) and the card emulation tests are unchanged and pass. Host test `firmware/test/test_proto.c`: both single mode vectors and a dual stream built from them in chunks of 3 and 5 words with markers (7/7 type A and 4/4 type B frames).
* Supra: 3251 of 10960 LUTs (29 %), 1666 registers, Fmax 42 to 43 MHz at 13.57 MHz (81 MHz domain 106 to 108 MHz); new bitstreams in `bitstream/`.
* Not done at this point: automatic choice of the tag side, the threshold fix, a test with a mixed A+B signal (all three are in the next section).


## Threshold fix and automatic choice of the tag side (2026-11-15, gateware version 7)

**Edge detector threshold (`rtl/reader_b_edge.v`).** The detector took its working threshold from the first edge it saw (half of its size). With a type A pause (100 % ASK, clipped at the ADC rails, about 513 counts at every gain) as the first edge the
threshold went to about 450 and the 10 % steps of a later type B frame (40 to 410 counts depending on the gain) were never seen; in the mixed test signal (type A session, then type B session, gain 2) the old detector reported 12 edges, all in the type A session and none of
the 16 edges of the type B frame. Now: (1) `unlock` from `proto_detect` (a type A pause was recognised) puts the threshold back to the noise based start value and sets `first` again; (2) for 255 samples after an unlock no edge may set the threshold (the unlock comes
after the falling edge of the pause, the rising edge of the same pause would set it again: found in the simulation); (3) an edge sets the threshold only if it is at least four times the start threshold (`big`): the 847.5 kHz subcarrier of a type A answer (about 15 to 160 counts for 3 % modulation at gain 1 to 11) must not lower the threshold to 13, where the ringing after every real
edge of a later type B frame is reported as edges (found in the simulation). Rule (3) is also in `model/readerb_hw.py`; the type B vectors are unchanged (bit-exact, 16 edges).
Price: in a type A session the edge detector reports the steps of the type A answer as edges (31 words around the pauses and the answer in the mixed signal; a 3 % answer at gain 2 is about 30 counts, the start threshold is 18). They are reader side noise: the firmware must ignore type B edges that do not form a start of frame.
Tried and dropped: muting reader edges while the tag detector sees activity (the pauses of the reader make the tag detector fire briefly, so the first edge was muted and the mute never ended).

**Window of the evidence.** Found with the mixed signal: type B evidence from the edge pair counted the gap between the last edge of a type A reader frame and the first edge of the answer (1104 samples, the frame delay time is 1172 or 1236 clocks), so the window is 1240 to 1440 samples
(10 to 11 etu = 1280 to 1408, measured 1275 in the model); the type A window is 16 to 64 samples (35 to 38 measured; a low level of 93 samples inside a type B frame at gain 2 counted as a pause with the old window of 8 to 96).

**Automatic choice of the tag side (control bit 5 `auto`, dual mode only, firmware `CTRL_AUTO`, console command `D`).** `proto_detect` keeps a state (register 11 bits 5:4: 0 unknown, 1 type A, 2 type B) = type of the last reader frame: set by the evidence, back to unknown after 2^21 samples (about 155 ms) without evidence; type B evidence
does not take over from type A within 4095 samples of the last type A evidence. With `auto`: while the state is type B the type A tag detector is muted (its `tick` is forced to 0, so the type A packer sees no tag activity and its idle suppression removes the words), while it is type A the type B tag demodulator is muted (SOF, bit and end events dropped).
The reader side is never gated. The answer of a card always follows its reader frame, whose evidence is complete before the answer starts (type A: the first pause, type B: the start of frame), so the frame start cannot be lost.
Result in the simulation: mixed signal: type A words 210 -> 54, the type B edges of the type B session (16, exact) and its 13 tag words unchanged; type B signal alone: type A words 177 -> 52; type A signal alone: the type A stream is identical (46 words), the state reads type A.
Limits: after a type A frame a type B frame within 0.3 ms gets its tag side muted (state still A); an evidence error flips the state; thresholds are first guesses.

Tests (`sim/`): `tb_top_dual.v` with `-DDUAL_MIX -DNSAMP=28397 -DNE=16 -DNT=13` (type A session followed by a type B session, vectors from `model/gen_vectors_mix.py`: the last 16 type B edge words must be exactly those of the type B session, computed by the integer model `readerb_hw` on the B part with its own idle lead; 13 tag words, the data and end words equal the single mode test) and `-DAUTO` for the automatic choice; `tb_proto_detect.v`
(`-DNCYC=26464`, vectors from `model/proto_detect_model.py`) with the new windows; all earlier tests unchanged and passing. Supra (gateware version 7): 3354 of 10960 LUTs (30 %), 1716 registers, Fmax 40 to 45 MHz at 13.57 MHz, 87 to 95 MHz in the 81 MHz domain (thin: 7 % above the constraint in the worst run); bitstreams in `bitstream/`.


## Detune pin (2026-11-15, gateware version 8)

Output `detune_sw` on pin 127 (`gateware/supra/top_sniffer.ve`) drives the switched tuning capacitor of the antenna (schematic page 6, `docs/card-emulation.md`): high = connected. It is `ctrl[6] | r_em[0]` (control register bit 6, or the card emulation is enabled), a static output without synchroniser;
low after reset and while the FPGA is unconfigured (the gates are held low by R56). Test `sim/tb_detune.v`: low after reset, high with ctrl bit 6, high with the emulation enabled, low again afterwards, 0 errors. Register 0 reads back `{1'b0, bit6, bit5, bit4, 2'b0, run, mode}`.
Version 8 also changes nothing else; all earlier tests pass. Supra: 3412 of 10960 LUTs (31 %), 1717 registers, Fmax 41 to 45 MHz at 13.57 MHz, 102 to 106 MHz in the 81 MHz domain; bitstreams of version 8 in `bitstream/`.

## ADC oversampling x2 (2026-11-16, gateware version 9)

Control bit 7 (`os2`) of register 0 switches the ADC clock (FPGA pin 34, net `ADC_CLK`, checked against the PCB: U5.34 - U6.15, no part in between) from 13.56 MHz to 27.12 MHz (`clk_f / 3`, rising edges at phase 0 and 3 of a 6 phase counter, high 12 ns,
low 25 ns; the MS9280 needs at least 10 ns each, maximum 35 MS/s). Two consecutive samples are averaged (rounded, 10 bit) to one sample per detector clock, so the detectors and all their time windows are unchanged. The phase counter is aligned to `clk` once after
configuration; every sample is taken 25 ns after the edge that launched it; the average changes 2 or 4 fast clocks away from the `clk` edge that takes it over. After changing the bit, re-arm (the clock mux may glitch once). Default off (pin 34 = `clk` as before).
Expected gain about 3 dB of ADC noise (`docs/firmware-plan.md` 8.9). Test `sim/tb_os2.v`: 200 edges of `adc_clk` per 100 `clk`, the detector sample advances by exactly 2 per clock for an ADC counter (no sample lost or repeated), 100 edges again after clearing the bit.
Experimental x3: register 14 bit 0 (`REG_OS3`) together with ctrl bit 7: `adc_clk` = 40.68 MHz (`clk_f / 2`, 50 %, 12.3 ns each phase), launch edges at phase 0, 2, 4, three samples (taken 25 ns after their launch edges) summed and scaled by 683/2048. 40.68 MS/s is 16 % above the 35 MS/s of the MS9280 datasheet:
the ENOB at that rate is unknown and may eat the gain (model: 4.8 dB instead of 3 dB over 1x, `docs/firmware-plan.md` 8.9); bench experiment only. `tb_os2.v` also checks it (300 edges per 100 clk, `s` advances by 3 per clock).
All earlier tests pass unchanged. Supra: 3639 of 10960 LUTs (33 %), 1756 registers, Fmax 39 to 43 MHz at 13.57 MHz, 93 to 94 MHz in the 81 MHz domain (the x3 scaling costs about 260 LUTs). Firmware: command `o` toggles x2 (`CTRL_OS2 0x80`, re-arm), `x` toggles x3 (`REG_OS3`); not tried on hardware.

## Gain select lines as FPGA inputs (2026-11-16, gateware version 10)

The two select lines of the gain multiplexer (74HC4052, `GAIN_A` / `GAIN_B`, driven by RP2040 GPIO0/1) are also connected to FPGA pins 49 / 50 (top side of the package, close to the RP2040; plain IO pins, first tried on 137 / 138 and moved because the routing is shorter here) (nets `GAIN_A_F` / `GAIN_B_F`, through R58 / R59 1 k, added to the schematic by `hardware/eda-scripts/layout/add_gain_to_fpga.js`; pin file `supra/top_sniffer.ve`). At the moment they are read only: register 15 (bit0 GAIN_A, bit1 GAIN_B, two flip-flop synchroniser), console `?` prints them (check of the wiring at bring-up). Possible later uses: thresholds that follow the gain without a firmware write, a gain per phase (low gain for the reader frame, high gain for the tag answer 86 us later) or AGC in the FPGA; for the last two the FPGA would have to drive the pins (the 1 k resistors limit the current if both drive; the RP2040 would switch its pins to inputs). Test: `sim/tb_detune.v` reads register 15 for the four combinations.

## Sniffer fixes for field locked sampling (2026-12-03, gateware version 10 unchanged)

* `rtl/spi_slave.v`: the FIFO word was popped when it was loaded into the shift register, so the word after the last one of every SPI burst got lost (decoding
  only worked when extra host traffic made the bursts longer). The pop now happens when the word has been clocked out. Test `sim/tb_spi_fifo.v`: a continuous
  writer and bursts sized by the FIFO level; the old slave gives 2 errors, the new one 0.
* `rtl/reader_a_det.v`, relative pause thresholds (`frac`, register 39 bit 5, used by the sniffer with field locked sampling): a pause must stay low for 16 samples.
  Before, the dips of the card's subcarrier were reported as reader pauses. Test `sim/tb_frac.v`: card modulation gives 0 pauses, a 2 us pause gives 1.
* Debug capture (`rtl/sample_cap.v`): writing register 43 sets the post-trigger length to 64 + 8 * value samples for 0..127 and 64 + 256 * (value - 128)
  for 128..255, up to 2.4 ms, which reaches card answers long after the reader frame (test `sim/tb_cap_post.v`). Reads of 43..47 are still the emulation
  counters. Register 42 trigger 4 = end of a reader frame seen by the sniffer's type A detector. Triggers 5 and 6 (frame end with at least 6 / 14 pauses) never
  fired on the board; the cause was not found.
* All top level tests pass (`tb_top_sniffer` 46 words, 0 errors; `tb_top_emu` 0 errors; `tb_top_sniffer_b` ok). Supra: 4813 LUTs, Fmax 91.2 MHz in the 81 MHz domain.

## Field locked sampling: phase filter (2026-12-03, gateware version 10 unchanged)

`rtl/fl_sampler.v` followed the comparator edge as soon as two successive edges agreed. While the slow drift between the local clock and the reader
carrier crosses the boundary between two of the six phases, the comparator jitter gives a mix of both, and the sample point flickered between them.
Raw captures (register 43 long post delay, trigger 4) showed what that does: a level step of about 170 codes with spikes 16 samples apart, which the
tag detector takes for card subcarrier, 2 to 3 bit cells before a card answer. The firmware decoded the answer with extra bits or not at all.

Now a filter decides the phase: a counter (direction + 8 bit magnitude) counts up for edges later than the current phase and down for earlier ones;
edges at the current phase pull it back toward 0. At 255 (parameter `HYST`, 19 us of consistent edges) the phase moves one step in that direction.

* A first version with plain hysteresis around the current phase locked onto outliers and broke the card emulation (97 of 272 detections). Its
  successor, a signed counter, made the router fail ("None dedicated carry chain"), hence direction + magnitude.
* `sim/tb_fl_sampler.v` now adds +-1.5 ns comparator jitter and counts back-and-forth changes of the phase: the old sampler fails, the new one has 0
  (with `HYST` 16 there; the test's carrier offset is large so that the beat is fast). All top level tests pass.
* Supra: 4800 LUTs, Fmax 86.3 MHz in the 81 MHz domain.
* On the board, with the scope ground clip on the board GND (see below):
  * sniffing: 8 of 8 activations complete, 41 to 47 CRC-ok card frames per activation, 191 of 208 presence checks answered;
  * card emulation: 321 of 321 detections, 45 of 50 APDU exchanges (the failures are PC/SC errors).
* Without an earth connection of the board GND, the sniffing board disturbs the reader: the ACR122 loses the card in most activations, both with
  field locked sampling and with oversampling (2 of 5 complete).
