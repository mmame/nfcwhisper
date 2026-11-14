"""Multi-seed check of directrf.py at CNR 80 dB: number of seeds (of 5) that decode the whole frame without a bit error."""
import numpy as np
import directrf as D

SEEDS = range(1, 6)
print("CNR 80 dB, 5 seeds: frames decoded without error (jitter in ps, bits of the ADC)")
for m in (0.001, 0.003, 0.01):
    ok = {"det": 0, "d10_1ps": 0, "d12_1ps": 0, "d12_10ps": 0, "d12_50ps": 0}
    for sd in SEEDS:
        x, env, ph, bits, n13, A, rng = D.make_rf(m, 80, seed=sd)
        best = None
        for g in (2, 4.3, 11):
            r = D.decode(D.chain1(x, n13, rng, g), bits)
            if r is not None and (best is None or r < best): best = r
        ok["det"] += best == 0
        ok["d10_1ps"] += D.decode(D.chain2(x, ph, n13, A, rng, 10, 1.0), bits) == 0
        ok["d12_1ps"] += D.decode(D.chain2(x, ph, n13, A, rng, 12, 1.0), bits) == 0
        ok["d12_10ps"] += D.decode(D.chain2(x, ph, n13, A, rng, 12, 10.0), bits) == 0
        ok["d12_50ps"] += D.decode(D.chain2(x, ph, n13, A, rng, 12, 50.0), bits) == 0
    print(f"m {m*100:4.1f} %: " + "  ".join(f"{k} {v}/5" for k, v in ok.items()), flush=True)
