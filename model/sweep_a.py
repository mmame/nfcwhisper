"""Sweep tag modulation depth and gain: compare PM3-style and I/Q detector on the tag ticks (type A, ATQA)."""
import numpy as np
import rfsim as R, pm3_a_ref as P, iq_a as Q


def score(tg, gt, lo, hi):
    L = min(len(tg), len(gt)); best = 0
    for sh in range(-6, 10):
        a = tg[sh:L] if sh >= 0 else tg[:L + sh]
        b = gt[:L - sh] if sh >= 0 else gt[-sh:L]
        idx = np.arange(max(lo, 0), min(hi, len(a), len(b)))
        if len(idx): best = max(best, np.mean(a[idx] == b[idx]))
    return best * 100


def main():
    bits = [(0x26 >> i) & 1 for i in range(7)]
    print("tag-tick match %  (PM3 / IQ)  |  rows: modulation depth m, columns: gain")
    gains = (1, 2, 4.3, 11)
    print("m      " + "".join(f"x{g:<12}" for g in gains))
    for m in (0.003, 0.01, 0.03, 0.1):
        env, lp, _ = R.reader_envelope_A(bits, tail=14000)
        mod, t0, t1 = R.tag_envelope_A([0x04, 0x00], len(env), lp + 1236, m=m)
        env = env * (1 + mod)
        ticks = len(env) // 16
        gt = np.array([1 if np.any(mod[k * 16:(k + 1) * 16] != 0) else 0 for k in range(ticks)])
        row = f"{m:<7}"
        for g in gains:
            codes = R.adc_chain(env, gain=g)
            _, tg = P.run(codes >> 2)
            iq, _, _ = Q.run(codes[3000:] if False else codes)
            lo, hi = t0 // 16, t1 // 16
            row += f"{score(tg, gt, lo, hi):4.0f}/{score(iq, gt, lo, hi):<4.0f}    "
        print(row)


if __name__ == "__main__":
    main()
