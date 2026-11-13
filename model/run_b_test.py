"""Type B tag path: BER of a fixed vs. tracked reference over oscillator offset, modulation depth and gain."""
import numpy as np
import rfsim as R, tagb as T

data = [0x50, 0x00, 0x00, 0x00, 0x00, 0x77, 0x71]    # arbitrary bytes
bits = T.tag_frame_bits(data)


def trial(m, gain, ppm, track, seed=1):
    n = 300 + 11 * 128 + (len(bits) + 4) * 128 + 400
    env = np.ones(n)
    mod, s, e = T.tag_envelope_B(bits, n, 300 + 16 * 8 + 128, m=m, ppm=ppm)
    codes = R.adc_chain(env * (1 + mod), gain=gain, seed=seed)
    got = T.demod(codes, s, len(bits), ppm_track=track)
    return np.mean(np.array(got) != np.array(bits)) * 100


print("BER % (fixed ref / tracked ref); m = 3 %, gain x4.3")
for ppm in (0, 50, 100, 300, 1000):
    print(f"ppm {ppm:5}: " + "  ".join(f"{trial(0.03, 4.3, ppm, t):5.1f}" for t in (False, True)))
print("BER % at ppm 100 (fixed / tracked): rows m, cols gain")
for m in (0.01, 0.03, 0.1):
    print(f"m {m:<5}: " + "  ".join(f"x{g}: {trial(m, g, 100, False):4.1f}/{trial(m, g, 100, True):4.1f}" for g in (1, 2, 4.3, 11)))
