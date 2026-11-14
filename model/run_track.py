import numpy as np, sys
import rfsim as R, tagb2 as T, tagb_track as K

data = [0x50, 0x00, 0x00, 0x00, 0x00, 0x77, 0x71]
bits = T.frame_bits(data)


def codes_for(m, gain, ppm, seed, bw=16):
    n = 400 + bw * 16 + (len(bits) + 6) * R.ETU + 600
    env = np.ones(n)
    mod, sof, end = T.tag_signal(bits, n, 405, burst_windows=bw, m=m, ppm=ppm)
    return R.adc_chain(env * (1 + mod), gain=gain, seed=seed, noise_v=0.001)


def ber(got):
    L = len(bits)
    if not got: return None
    return sum(1 for i in range(min(L, len(got))) if got[i] != bits[i]) + max(0, L - len(got))


print("bit errors of 92 (m 3 %, gain x4.3): ppm | fixed | track(alpha 1/4) | track(1/8) | diff")
for ppm in (0, 100, 300, 600, 1000, 2000, 3000, 5000):
    c = codes_for(0.03, 4.3, ppm, 1)
    print(f"{ppm:5d} | " + " | ".join(str(ber(K.demod_var(c, mode, alpha_shift=a))) for mode, a in (("fixed", 2), ("track", 2), ("track", 3), ("diff", 2))))
print("sensitivity at 100 ppm, frames without error of 5 (gain x4.3): m | fixed | track | diff")
for m in (0.003, 0.005, 0.01, 0.02):
    ok = {"fixed": 0, "track": 0, "diff": 0}
    for sd in range(1, 6):
        c = codes_for(m, 4.3, 100, sd)
        for mode in ok: ok[mode] += ber(K.demod_var(c, mode)) == 0
    print(f"{m*100:4.1f} % | " + " | ".join(f"{ok[k]}/5" for k in ("fixed", "track", "diff")))
