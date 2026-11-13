"""Compare the integer (gateware) detector with the float detector over the modulation/gain sweep of sweep_a.py."""
import numpy as np
import rfsim as R, iq_a as Q, iq_a_hw as H
from sweep_a import score

bits = [(0x26 >> i) & 1 for i in range(7)]
print("tag-tick match %  float / integer detector (rows m, cols gain)")
for m in (0.003, 0.01, 0.03, 0.1):
    env, lp, _ = R.reader_envelope_A(bits, tail=14000)
    mod, t0, t1 = R.tag_envelope_A([0x04, 0x00], len(env), lp + 1236, m=m)
    env = env * (1 + mod)
    ticks = len(env) // 16
    gt = np.array([1 if np.any(mod[k*16:(k+1)*16] != 0) else 0 for k in range(ticks)])
    row = f"{m:<6}"
    for g in (1, 2, 4.3, 11):
        codes = R.adc_chain(env, gain=g)
        f, amp, _ = Q.run(codes)
        h, _ = H.run(amp)
        h = np.concatenate([np.zeros(16, int), h])
        lo, hi = t0 // 16, t1 // 16
        row += f"  {score(f, gt, lo, hi):4.0f}/{score(h, gt, lo, hi):<4.0f}"
    print(row)
