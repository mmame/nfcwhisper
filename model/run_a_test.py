"""Smoke test: REQA (0x26, 7 bit) from a reader and ATQA 04 00 from a tag through the modelled chain,
detected with the Proxmark3-style type-A detector. Prints how well the per-tick bitmaps match the ground truth."""
import sys
import numpy as np
import rfsim as R
import pm3_a_ref as P


def main():
    bits = [(0x26 >> i) & 1 for i in range(7)]
    env, last_pause, _ = R.reader_envelope_A(bits, tail=14000)
    m, t0, t1 = R.tag_envelope_A([0x04, 0x00], len(env), last_pause + 1236, m=float(sys.argv[1]) if len(sys.argv) > 1 else 0.03)
    env = env * (1 + m)
    print("reader frame ends at", last_pause, "| tag response", t0, "..", t1, "| samples", len(env))
    ticks = len(env) // 16
    gt_r = np.array([1 if env[k * 16:(k + 1) * 16].min() > 0.5 else 0 for k in range(ticks)])
    gt_t = np.array([1 if np.any(m[k * 16:(k + 1) * 16] != 0) else 0 for k in range(ticks)])
    for gain in (1, 2, 4.3, 11):
        codes = R.adc_chain(env, gain=gain)
        adc8 = codes >> 2
        rd, tg = P.run(adc8)
        L = min(len(rd), len(gt_r))
        best = max((np.mean(rd[s:L] == gt_r[:L - s]), s) for s in range(0, 8))
        lo, hi = t0 // 16, t1 // 16
        res = []
        for sh in range(-6, 10):
            a = tg[sh:L] if sh >= 0 else tg[:L + sh]
            b = gt_t[:L - sh] if sh >= 0 else gt_t[-sh:L]
            idx = np.arange(max(lo, 0), min(hi, len(a), len(b)))
            res.append((np.mean(a[idx] == b[idx]) if len(idx) else 0, sh))
        bt = max(res)
        print(f"gain x{gain:<4}: ADC8 {adc8.min()}..{adc8.max()}  reader ticks {best[0]*100:5.1f}% (shift {best[1]})  "
              f"tag ticks {bt[0]*100:5.1f}% (shift {bt[1]}), detected {int(tg.sum())} of {int(gt_t.sum())}")


if __name__ == "__main__":
    main()
