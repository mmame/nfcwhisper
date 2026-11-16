"""Does sampling the MS9280 at 2 x 13.56 MS/s and averaging pairs help? (detector chain, same envelope for all cases)
Chain: envelope -> peak detector -> AC coupling -> gain -> ADC (noise in LSB, independent per sample) -> average of `os` samples -> 13.56 MS/s grid.
Analog noise (noise_v) is generated at 13.56 MS/s and held for both samples (correlated, so averaging cannot reduce it: conservative).
ADC noise: MS9280 datasheet SNR 47.8..49 dB at 2 V span -> about 2.8 mV rms; with the 1 V span used here that is about 2.9 LSB of 10 bit (assumes the noise is the same in volts).
The default of rfsim.adc_chain (0.7 LSB) is much lower. Metrics: type A tag tick match (iq_a), type B tag bit error rate (tagb.demod)."""
import sys
import numpy as np
import rfsim as R, tagb as T, iq_a as Q, sweep_a as S


def chain(env, gain, os_, adc_lsb, noise_v=0.001, seed=1, bits=10, vmid=1.65, delay=3):
    rng = np.random.default_rng(seed)
    fs0 = R.FS
    try:
        R.FS = fs0 * os_
        x = np.repeat(env, os_)
        ac = R.highpass(R.peak_detector(x))
    finally:
        R.FS = fs0
    an = np.repeat(rng.normal(0, noise_v, len(env)), os_)
    v = np.clip(vmid + gain * ac + an, 0.0, 3.3)
    code = (v - (vmid - 0.5)) / 1.0 * (2 ** bits - 1) + rng.normal(0, adc_lsb, len(v))
    code = np.clip(np.round(code), 0, 2 ** bits - 1)
    code = np.concatenate([np.full(delay * os_, code[0]), code[:len(code) - delay * os_]])
    return code.reshape(-1, os_).mean(axis=1)


def type_a(m, gain, os_, adc_lsb, seeds):
    bits = [(0x26 >> i) & 1 for i in range(7)]
    res = []
    for sd in seeds:
        env, lp, _ = R.reader_envelope_A(bits, tail=14000)
        mod, t0, t1 = R.tag_envelope_A([0x04, 0x00], len(env), lp + 1236, m=m)
        env = env * (1 + mod)
        gt = np.array([1 if np.any(mod[k * 16:(k + 1) * 16] != 0) else 0 for k in range(len(env) // 16)])
        iq, _, _ = Q.run(chain(env, gain, os_, adc_lsb, seed=sd))
        res.append(S.score(iq, gt, t0 // 16, t1 // 16))
    return np.mean(res)


def type_b(m, gain, os_, adc_lsb, seeds):
    data = [0x50, 0x00, 0x00, 0x00, 0x00, 0x77, 0x71]
    bits = T.tag_frame_bits(data)
    n = 300 + 11 * 128 + (len(bits) + 4) * 128 + 400
    res = []
    for sd in seeds:
        mod, s, e = T.tag_envelope_B(bits, n, 300 + 16 * 8 + 128, m=m, ppm=100)
        codes = chain(np.ones(n) * (1 + mod), gain, os_, adc_lsb, seed=sd)
        got = T.demod(codes, s, len(bits), ppm_track=True)
        res.append(np.mean(np.array(got) != np.array(bits)) * 100)
    return np.mean(res)


if __name__ == "__main__":
    seeds = range(1, 9)
    for lsb in (0.7, 2.9):
        for gain in (4.3,):
            print(f"\nADC noise {lsb} LSB rms, gain x{gain}, mean of {len(list(seeds))} seeds")
            print("   m      | type A tick match % (1x / 2x / 3x)   | type B BER % (1x / 2x / 3x)")
            for m in (0.003, 0.005, 0.01, 0.02, 0.03, 0.05):
                a = [type_a(m, gain, o, lsb, seeds) for o in (1, 2, 3)]
                b = [type_b(m, gain, o, lsb, seeds) for o in (1, 2, 3)]
                print(f"  {m:<7} | " + " / ".join(f"{x:5.1f}" for x in a) + "   | " + " / ".join(f"{x:5.1f}" for x in b), flush=True)
