"""Mixed signal for the dual mode test: a type A session (REQA + ATQA) followed by a type B session (REQB + answer) through the same modelled chain, so that the idle
baselines of all detectors stay consistent.  Writes vec_mix_codes.hex and vec_mix_edges.hex (expected type B reader edge words of the B session: integer model
readerb_hw run on the B part with its own idle lead, times shifted to the absolute sample counter) and prints the defines for tb_top_dual.v (-DDUAL_MIX).
Run: python gen_vectors_mix.py [out dir] [gain]"""
import sys
import numpy as np
import rfsim as R, readerb as B, readerb_hw as RH, tagb2 as T

out = sys.argv[1] if len(sys.argv) > 1 else "../gateware/sim"
gain = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
bitsA = [(0x26 >> i) & 1 for i in range(7)]
envA, lpA, _ = R.reader_envelope_A(bitsA, tail=1500)
modA, _, _ = R.tag_envelope_A([0x04, 0x00], len(envA), lpA + 1236, m=0.03)
segA = envA * (1 + modA)
rbits = B.reader_bits([0x05, 0x00, 0x08])
renv, lead = B.reader_envelope_B(rbits, depth=0.1, lead=400, tail=0)
tbits = T.frame_bits([0x50, 0x00, 0x00, 0x00, 0x00, 0x77, 0x71])
burst0 = len(renv) + 1300 + 5
n = burst0 + 16 * 16 + (len(tbits) + 6) * R.ETU + 600
envB = np.concatenate([renv, np.ones(n - len(renv))])
modB, _, _ = T.tag_signal(tbits, n, burst0, burst_windows=16, m=0.03, ppm=100)
segB = envB * (1 + modB)
idle0, gap = 600, 3000
env = np.concatenate([np.ones(idle0), segA, np.ones(gap), segB])
codes = R.adc_chain(env, gain=gain, noise_v=0.001, seed=3)
b_start = idle0 + len(segA) + gap                       # first sample of the B segment
off = b_start - 600                                     # the B part gets 600 idle samples in front, like the vectors of the single mode test
edges_local = RH.run(codes[off:])
ew = [(((0b010 | d) << 13) | ((t + off) & 0x1FFF)) for t, d in edges_local]
open(out + "/vec_mix_codes.hex", "w").write("\n".join("%03x" % c for c in codes) + "\n")
open(out + "/vec_mix_edges.hex", "w").write("\n".join("%04x" % w for w in ew) + "\n")
single = RH.run(codes)
print("gain", gain, ";", len(codes), "samples; B session starts at sample", b_start, ";", len(ew), "expected B edges")
print("edges of the old detector over the whole mixed signal:", len(single), "(of which in the B session:", sum(1 for t, d in single if t >= off), ")")
print("-DDUAL_MIX -DNSAMP=%d -DNE=%d" % (len(codes), len(ew)))
