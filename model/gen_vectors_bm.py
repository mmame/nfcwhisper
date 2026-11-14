"""Vectors for tb_top_sniffer_b: a type B reader frame (10 % ASK) followed by a tag frame (BPSK) through the modelled chain, and the expected
FIFO words in mode B (reader edges from readerb_hw, tag events from tagb2.demod_hw)."""
import sys
import numpy as np
import rfsim as R, readerb as B, readerb_hw as RH, tagb2 as T

out = sys.argv[1] if len(sys.argv) > 1 else "."
gain = float(sys.argv[2]) if len(sys.argv) > 2 else 4.3
rbits = B.reader_bits([0x05, 0x00, 0x08])
renv, lead = B.reader_envelope_B(rbits, depth=0.1, lead=400, tail=0)
tbits = T.frame_bits([0x50, 0x00, 0x00, 0x00, 0x00, 0x77, 0x71])
burst0 = len(renv) + 1300 + 5                 # gap of about 80 windows (ISO TR0 minimum is about 57)
n = burst0 + 16 * 16 + (len(tbits) + 6) * R.ETU + 600
env = np.concatenate([renv, np.ones(n - len(renv))])
mod, sof, end = T.tag_signal(tbits, n, burst0, burst_windows=16, m=0.03, ppm=100)
codes = R.adc_chain(env * (1 + mod), gain=gain, noise_v=0.001, seed=3)

emit = []
edges = RH.run(codes, emit=emit)
nwin = len(codes) // 16
hold = np.zeros(nwin, int)
for t in range(nwin):
    prev = [e for e in emit if e <= 16 * t + 15]
    if prev and 0 <= t - prev[-1] // 16 <= 54: hold[t] = 1
ev, tick = T.demod_hw(codes, hold=hold)
ew = [(((0b010 | d) << 13) | (t & 0x1FFF)) for t, d in edges]
tw = []
bitbuf = []
for e in ev:
    if e[0] == "sof":
        tw.append((0b100 << 13) | ((e[1] & 0x1FF) << 4)); bitbuf = []
    elif e[0] == "bit":
        bitbuf.append(e[1])
        if len(bitbuf) == 8:
            tw.append((0b101 << 13) | int("".join(map(str, bitbuf)), 2)); bitbuf = []
    else:
        tw.append((0b110 << 13) | (e[1] << 8) | e[2])
open(out + "/vec_bm_codes.hex", "w").write("\n".join("%03x" % c for c in codes) + "\n")
open(out + "/vec_bm_edges.hex", "w").write("\n".join("%04x" % w for w in ew) + "\n")
open(out + "/vec_bm_tag.hex", "w").write("\n".join("%04x" % w for w in tw) + "\n")
got = [e[1] for e in ev if e[0] == "bit"]
err = sum(1 for i in range(min(len(tbits), len(got))) if got[i] != tbits[i])
print(len(codes), "samples;", len(ew), "reader edges;", len(tw), "tag words;", len(got), "bits,", err, "bit errors")
