# Gateware (Verilog, own design)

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
