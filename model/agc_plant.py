"""Gain selection study: which of the four gains (x1, x2, x4.3, x11) works for which carrier amplitude A at the detector (rf_gain of rfsim.adc_chain)?
Tested per (A, gain): type B tag (BPSK, m 1 % and 0.3 %, demod_hw), type B reader (10 % ASK, edge detector) and type A pause detection (reader_a_hw)."""
import numpy as np
import rfsim as R, tagb2 as T, readerb as B, readerb_hw as RH, reader_a_hw as RA

GAINS = (1, 2, 4.3, 11)
tbits = T.frame_bits([0x50, 0, 0, 0, 0, 0x77, 0x71])
rbits = B.reader_bits([0x05, 0x00, 0x08])


def tag_ok(A, g, m, seed=1):
    n = 400 + 16 * 16 + (len(tbits) + 6) * R.ETU + 600
    mod, sof, end = T.tag_signal(tbits, n, 405, burst_windows=16, m=m, ppm=100)
    codes = R.adc_chain(np.ones(n) * (1 + mod), gain=g, rf_gain=A, seed=seed)
    ev, tick = T.demod_hw(codes[48:])
    got = [e[1] for e in ev if e[0] == "bit"]
    if not any(e[0] == "sof" for e in ev): return False
    err = sum(1 for i in range(min(len(tbits), len(got))) if got[i] != tbits[i]) + max(0, len(tbits) - len(got))
    return err == 0


def readerb_ok(A, g, seed=1):
    env, lead = B.reader_envelope_B(rbits, depth=0.1)
    codes = R.adc_chain(env, gain=g, rf_gain=A, seed=seed)
    ed = RH.run(codes)
    return len(ed) == 16


def readera_ok(A, g, seed=1):
    bits = [(0x26 >> i) & 1 for i in range(7)]
    env, lp, _ = R.reader_envelope_A(bits, tail=2000)
    codes = R.adc_chain(env, gain=g, rf_gain=A, seed=seed)
    car, win = RA.run(codes, drop_on=int(60 * g / 2) + 20, drop_off=int(30 * g / 2) + 10)
    n = len(env) // 16
    truth = np.array([1 if env[k * 16:(k + 1) * 16].min() < 0.5 else 0 for k in range(n)])
    return int(win.sum()) == int(truth.sum())


if __name__ == "__main__":
    print("A (V at detector) | per gain: tag m=1% / tag m=0.3% / reader B 10% / reader A   (1 = ok)")
    for A in (0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.0):
        row = []
        for g in GAINS:
            row.append(f"x{g}: {int(tag_ok(A,g,0.01))}{int(tag_ok(A,g,0.003))}{int(readerb_ok(A,g))}{int(readera_ok(A,g))}")
        print(f"A={A:4.2f} V | " + "   ".join(row), flush=True)
