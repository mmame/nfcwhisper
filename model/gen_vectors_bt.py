"""Vectors for tb_tag_b_demod / tb_top_sniffer_b: ADC codes with a type B tag frame (and optionally a preceding reader frame)
and the expected events of the integer model (tagb2.demod_hw)."""
import sys
import numpy as np
import rfsim as R, tagb2 as T

out = sys.argv[1] if len(sys.argv) > 1 else "."
gain = float(sys.argv[2]) if len(sys.argv) > 2 else 4.3
data = [0x50, 0x00, 0x00, 0x00, 0x00, 0x77, 0x71]
bits = T.frame_bits(data)
n = 400 + 16 * 16 + (len(bits) + 6) * R.ETU + 600
env = np.ones(n)
mod, sof, end = T.tag_signal(bits, n, 400 + 5, burst_windows=16, m=0.03, ppm=float(sys.argv[3]) if len(sys.argv) > 3 else 100.0)
codes = R.adc_chain(env * (1 + mod), gain=gain, noise_v=0.001, seed=3)
ev, tick = T.demod_hw(codes)
open(out + "/vec_bt_codes.hex", "w").write("\n".join("%03x" % c for c in codes) + "\n")
lines = []
for e in ev:
    if e[0] == "sof": lines.append("%06x" % ((0 << 20) | (e[1] & 0x1FF)))
    elif e[0] == "bit": lines.append("%06x" % ((1 << 20) | e[1]))
    else: lines.append("%06x" % ((2 << 20) | (e[1] << 8) | e[2]))
open(out + "/vec_bt_events.hex", "w").write("\n".join(lines) + "\n")
got = [e[1] for e in ev if e[0] == "bit"]
err = sum(1 for i in range(min(len(bits), len(got))) if got[i] != bits[i])
print(len(codes), "samples,", len(ev), "events,", sum(1 for e in ev if e[0] == "bit"), "bits decoded, ", err, "errors vs. the sent frame of", len(bits))
