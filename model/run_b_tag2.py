import numpy as np, sys
import rfsim as R, tagb2 as T

data = [0x50, 0x00, 0x00, 0x00, 0x00, 0x77, 0x71]
bits = T.frame_bits(data)


def trial(m=0.03, gain=4.3, ppm=100, off=0, bw=16, seed=1, noise_v=0.001):
    n = 400 + bw * 16 + (len(bits) + 6) * R.ETU + 600
    env = np.ones(n)
    mod, sof, end = T.tag_signal(bits, n, 400 + off, burst_windows=bw, m=m, ppm=ppm)
    codes = R.adc_chain(env * (1 + mod), gain=gain, seed=seed, noise_v=noise_v)
    ev, tick = T.demod_hw(codes)
    got = [e[1] for e in ev if e[0] == "bit"]
    L = len(bits)
    if not any(e[0] == "sof" for e in ev): return None
    err = sum(1 for i in range(min(L, len(got))) if got[i] != bits[i]) + max(0, L - len(got))
    return err


if __name__ == "__main__":
    print("bit errors of", len(bits), "ETU (None = no SOF found); burst 16 windows, ppm 100")
    for m in (0.003, 0.01, 0.03, 0.1):
        print(f"m {m:<6}" + "  ".join(f"x{g}: {trial(m, g)}" for g in (1, 2, 4.3, 11)))
    print("alignment sweep (offset in samples), m 3 %, x4.3:", [trial(0.03, 4.3, 100, o) for o in range(0, 16, 3)])
    print("burst 32 windows:", trial(0.03, 4.3, 100, 0, 32), " ppm 300:", trial(0.03, 4.3, 300), " ppm 1000:", trial(0.03, 4.3, 1000))
