"""Vectors for tb_reader_b_edge: ADC codes of a type B reader frame (gain x2, 1 mV noise) and the expected edge events."""
import sys
import rfsim as R, readerb as B, readerb_hw as H

out = sys.argv[1] if len(sys.argv) > 1 else "."
bits = B.reader_bits([0x05, 0x00, 0x08])
env, lead = B.reader_envelope_B(bits, depth=0.1)
codes = R.adc_chain(env, gain=float(sys.argv[2]) if len(sys.argv) > 2 else 2.0, noise_v=0.001)
ev = H.run(codes)
open(out + "/vec_b_codes.hex", "w").write("\n".join("%03x" % c for c in codes) + "\n")
open(out + "/vec_b_edges.hex", "w").write("\n".join("%05x" % ((t << 1) | d) for t, d in ev) + "\n")
print(len(codes), "samples", len(ev), "edges", ev[:6])
