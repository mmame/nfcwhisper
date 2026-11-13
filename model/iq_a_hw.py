"""Integer model of gateware/rtl/tag_a_det.v (calibration: 16 windows, thr = mean + 2*(max-mean) + margin)."""
import numpy as np


def run(amp, margin=4):
    amp = [int(a) for a in amp]
    mean = sum(amp[:16]) >> 4
    mx = max(amp[:16])
    thr = mean + 2 * (mx - mean) + margin
    return np.array([1 if a > thr else 0 for a in amp[16:]]), thr
