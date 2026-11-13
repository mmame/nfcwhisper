# Gateware (Verilog, own design)

* `rtl/iq_corr.v` - I/Q correlator for the 847.5 kHz subcarrier (16-sample window, output |I|+|Q|).
* `sim/tb_iq_corr.v` - testbench, compares bit-exactly with the Python model (`model/gen_vectors.py`).

Run (OSS CAD Suite on the PATH, from `gateware/sim`):

    python ../../model/gen_vectors.py .          # writes vec_codes.hex, vec_amp.hex, prints the sample count
    iverilog -g2012 -DNSAMP=<samples> -o tb.vvp ../rtl/iq_corr.v tb_iq_corr.v && vvp tb.vvp
