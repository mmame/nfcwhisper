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
