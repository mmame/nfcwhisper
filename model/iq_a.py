"""Own type-A tag detector: I/Q correlation with the 847.5 kHz subcarrier over one period (16 samples).
Amplitude |I|+|Q| per tick, threshold = K * idle-noise estimate. No dependence on window phase or analog delay."""
import numpy as np

I_SQ = np.array([1] * 8 + [-1] * 8)
Q_SQ = np.roll(I_SQ, 4)


def run(codes, k=6.0, calib=240):
    x = codes.astype(float)
    n = len(x) // 16
    amp = np.empty(n)
    for t in range(n):
        w = x[t * 16:(t + 1) * 16]
        amp[t] = abs(w @ I_SQ) + abs(w @ Q_SQ)
    base = amp[:calib // 16]
    thr = base.mean() + k * max(base.std(), 1.0)
    return (amp > thr).astype(int), amp, thr
