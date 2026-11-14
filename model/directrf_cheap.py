"""Multi-seed check of the cheap direct-sampling chain (fs = 18.08 MS/s, fs/4 mixer, integer arithmetic) against the detector chain; CNR 80 dB, 5 seeds."""
import directrf as D

print("frames decoded without error out of 5 (CNR 80 dB)")
for m in (0.001, 0.003, 0.01):
    ok = {}
    for sd in range(1, 6):
        x, env, ph, bits, n13, A, rng = D.make_rf(m, 80, seed=sd)
        for name, kw in (("10b/20ps/l1", dict(bits_adc=10, jitter_ps=20.0, magnitude="l1")),
                         ("10b/100ps/l1", dict(bits_adc=10, jitter_ps=100.0, magnitude="l1")),
                         ("10b/100ps/mm", dict(bits_adc=10, jitter_ps=100.0, magnitude="mm")),
                         ("10b/100ps/exact", dict(bits_adc=10, jitter_ps=100.0, magnitude="exact")),
                         ("8b/100ps/l1", dict(bits_adc=8, jitter_ps=100.0, magnitude="l1"))):
            ok[name] = ok.get(name, 0) + (D.decode(D.chain4(x, n13, A, rng, **kw), bits) == 0)
    print(f"m {m*100:4.1f} %: " + "  ".join(f"{k} {v}/5" for k, v in ok.items()), flush=True)
