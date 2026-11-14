"""Sensitivity comparison of receive chains at RF level (type B tag frame, BPSK, same decoder behind every chain):
  chain 1: peak (diode) detector -> 13.56 MS/s -> AC coupling -> gain -> 10 bit ADC          (the present hardware idea)
  chain 2: direct RF sampling of the band-limited signal with a N bit ADC at fs2 (non-harmonic), jitter, digital I/Q mixing + low pass
  chain 3: 1-bit comparator at 108.48 MS/s with a white uniform dither threshold (best case), coherent integration per carrier period
All chains see the same RF signal: carrier A, load modulation m (peak-to-peak, fraction of the carrier), band-limited noise (3 MHz around 13.56 MHz,
CNR defined in 2 MHz), a small carrier offset against the sample clock. All levels are assumptions (see docs/firmware-plan.md)."""
import numpy as np
import rfsim as R
import tagb2 as T

FC = 13.56e6
OS = 16
FSIM = FC * OS                    # 216.96 MHz
FS2 = FSIM / 11                   # 19.724 MHz, carrier folds to 6.164 MHz
FS3 = FSIM / 2                    # 108.48 MHz


def bandlimited_noise(n, rng, fc=FC, bw=3e6):
    z = rng.normal(size=n)
    Z = np.fft.rfft(z)
    f = np.fft.rfftfreq(n, 1 / FSIM)
    Z[(f < fc - bw / 2) | (f > fc + bw / 2)] = 0
    y = np.fft.irfft(Z, n)
    return y / y.std()


def make_rf(m, cnr_db, A=0.45, ppm=30, seed=1, burst_windows=16):
    rng = np.random.default_rng(seed)
    bits = T.frame_bits([0x50, 0, 0, 0, 0, 0x77, 0x71])
    n13 = 400 + burst_windows * 16 + (len(bits) + 6) * R.ETU + 600
    mod, sof, end = T.tag_signal(bits, n13, 405, burst_windows=burst_windows, m=m, ppm=100)
    env = np.repeat(1 + mod, OS)
    n = n13 * OS
    t = np.arange(n) / FSIM
    ph = 2 * np.pi * FC * (1 + ppm * 1e-6) * t + 0.7
    carrier = A * env * np.cos(ph)
    # noise: CNR in 2 MHz relative to the carrier power A^2/2; the noise is limited to 3 MHz -> scale
    pn_2m = (A ** 2 / 2) / 10 ** (cnr_db / 10)
    sigma = np.sqrt(pn_2m * 3e6 / 2e6)
    noise = sigma * bandlimited_noise(n, rng)
    return carrier + noise, env, ph, bits, n13, A, rng


def decode(codes, bits):
    ev, tick = T.demod_hw(np.asarray(codes)[48:])      # drop the start-up transient of the filters (3 windows) before the idle calibration
    if not any(e[0] == "sof" for e in ev):
        return None
    got = [e[1] for e in ev if e[0] == "bit"]
    L = len(bits)
    return sum(1 for i in range(min(L, len(got))) if got[i] != bits[i]) + max(0, L - len(got))


def chain1(x, n13, rng, gain):
    a_dn = 1 - np.exp(-1 / (FSIM * 1.0e-6))
    v = 0.0
    d = np.empty(len(x))
    for i, s in enumerate(x):
        if s > v: v += (s - v) * 0.9
        else: v += (0 - v) * a_dn
        d[i] = v
    d13 = d[::OS][:n13] * (1.0 / 0.45)            # carrier amplitude 0.45 -> 1.0 V at the detector output (like rfsim)
    ac = R.highpass(d13)
    vv = 1.65 + gain * ac + rng.normal(0, 0.001, len(ac))
    vv = np.clip(vv, 0, 3.3)
    lo, hi = 1.15, 2.15
    code = (vv - lo) / (hi - lo) * 1023 + rng.normal(0, 0.7, len(vv))
    return np.clip(np.round(code), 0, 1023).astype(int)


def lowpass_fir(fs, fcut, ntaps=61):
    k = np.arange(ntaps) - (ntaps - 1) / 2
    h = np.sinc(2 * fcut / fs * k) * np.hanning(ntaps)
    return h / h.sum()


def env_to_codes(env, fs_env, n13, A, K=4000.0, idle_n=200):
    t13 = np.arange(n13) / FC
    e13 = np.interp(t13, np.arange(len(env)) / fs_env, env)
    dev = (e13 - e13[idle_n // 2:idle_n].mean()) / A
    return np.clip(np.round(512 + K * dev), 0, 1023).astype(int)


def chain2(x, ph_unused, n13, A, rng, bits_adc=12, jitter_ps=1.0, ppm=30):
    # sample at fs2 from the fsim grid (interpolated linearly: 11x oversampled grid, error negligible for this purpose)
    n = len(x)
    ts = np.arange(0, n / FSIM, 1 / FS2)
    xs = np.interp(ts, np.arange(n) / FSIM, x)
    # aperture jitter: derivative of the carrier times the timing error
    dx = np.gradient(xs) * FS2
    xs = xs + dx * rng.normal(0, jitter_ps * 1e-12, len(xs)) * 1.0
    fsr = 1.0                                         # +/- 0.5 V
    q = fsr / (2 ** bits_adc)
    xs = np.clip(np.round(xs / q) * q, -0.5, 0.5)
    nn = np.arange(len(xs))
    fcar = FC * (1 + ppm * 1e-6)
    y = xs * np.exp(-2j * np.pi * ((fcar * nn / FS2) % 1.0))
    h = lowpass_fir(FS2, 1.3e6)
    pad = len(h)
    yl = np.convolve(np.concatenate([np.full(pad, y[:50].mean()), y, np.full(pad, y[-50:].mean())]), h, mode="same")[pad:-pad]
    env = 2 * np.abs(yl)
    return env_to_codes(env, FS2, n13, A)


def chain3(x, n13, A, rng, ppm=30, offset_mv=1.0, step=2):
    xs = x[::step]                                    # step 2: 108.48 MS/s, step 1: 216.96 MS/s
    dith = rng.uniform(-0.5, 0.5, len(xs))            # white uniform dither over the full scale (best case)
    out = np.where(xs > dith + offset_mv * 1e-3, 1.0, -1.0)
    nn = np.arange(len(xs))
    fcar = FC * (1 + ppm * 1e-6)
    fsx = FSIM / step
    y = out * np.exp(-2j * np.pi * ((fcar * nn / fsx) % 1.0))
    per = OS // step                                  # samples per carrier period: integrate one period
    m = len(y) // per
    yi = y[:m * per].reshape(m, per).sum(axis=1)
    env = np.abs(yi)
    return env_to_codes(env, FC, n13, env[100:200].mean() + 1e-9, K=300.0)


FS4 = FSIM / 12                   # 18.08 MHz = 4/3 fc: the carrier folds to fs/4 (the mixer needs no multiplier)


def chain4(x, n13, A, rng, bits_adc=10, jitter_ps=50.0, magnitude="l1", resample="linear", fir_taps=0, fir_cut=1.3e6, coef_bits=6):
    """Cheap direct sampling: N bit ADC at 18.08 MS/s (clock from a PLL, jitter), mixer at fs/4 with (1,0,-1,0)/(0,1,0,-1), sum of 4 samples (3 carrier
    periods) per I/Q pair at 4.52 MS/s, magnitude |I|+|Q| (l1) or max + min/2 (mm) or exact; all in integers up to the magnitude."""
    xs = x[::12].copy()
    dx = np.gradient(xs) * FS4
    xs = xs + dx * rng.normal(0, jitter_ps * 1e-12, len(xs))
    q = 1.0 / (2 ** bits_adc)
    codes = np.clip(np.round(xs / q), -(2 ** (bits_adc - 1)), 2 ** (bits_adc - 1) - 1).astype(np.int64)
    m4 = len(codes) // 4
    c = codes[:m4 * 4].reshape(m4, 4)
    I = c[:, 0] - c[:, 2]
    Q = c[:, 1] - c[:, 3]
    if fir_taps:                                       # small low-pass on I and Q (coefficients rounded to coef_bits bits: shift-and-add friendly)
        h = lowpass_fir(FS4 / 4, fir_cut, fir_taps)
        hq = np.round(h * (2 ** coef_bits)) / (2 ** coef_bits)
        hq = hq / hq.sum()
        pad = fir_taps
        I = np.convolve(np.concatenate([np.full(pad, I[:20].mean()), I, np.full(pad, I[-20:].mean())]), hq, mode="same")[pad:-pad]
        Q = np.convolve(np.concatenate([np.full(pad, Q[:20].mean()), Q, np.full(pad, Q[-20:].mean())]), hq, mode="same")[pad:-pad]
    if magnitude == "l1":
        env = np.abs(I) + np.abs(Q)
    elif magnitude == "mm":
        a, b = np.abs(I), np.abs(Q)
        env = np.maximum(a, b) + np.minimum(a, b) // 2
    else:
        env = np.hypot(I, Q)
    env = env.astype(float)
    if resample == "fft":                              # ideal band-limited 3x upsampling to 13.56 MS/s (modelling shortcut, separates resampling losses)
        n_in = len(env)
        E = np.fft.rfft(env)
        Z = np.zeros(3 * n_in // 2 + 1, dtype=complex)
        Z[:len(E)] = E
        up = np.fft.irfft(Z, 3 * n_in) * 3
        return env_to_codes(up, FC, n13, max(env[50:100].mean(), 1e-9), K=4000.0)
    return env_to_codes(env, FS4 / 4, n13, max(env[50:100].mean(), 1e-9), K=4000.0)


def run(ms=(0.001, 0.003, 0.01, 0.03, 0.1), cnrs=(70, 90)):
    rows = []
    for cnr in cnrs:
        for m in ms:
            x, env, ph, bits, n13, A, rng = make_rf(m, cnr)
            res = {}
            best = None
            for g in (2, 4.3, 11):
                r = decode(chain1(x, n13, rng, g), bits)
                if r is not None and (best is None or r < best): best = r
                if r is None and best is None: pass
            res["det"] = best
            res["d10_1ps"] = decode(chain2(x, ph, n13, A, rng, 10, 1.0), bits)
            res["d12_1ps"] = decode(chain2(x, ph, n13, A, rng, 12, 1.0), bits)
            res["d12_10ps"] = decode(chain2(x, ph, n13, A, rng, 12, 10.0), bits)
            res["d12_50ps"] = decode(chain2(x, ph, n13, A, rng, 12, 50.0), bits)
            res["1bit_108M"] = decode(chain3(x, n13, A, rng, step=2), bits)
            res["1bit_217M"] = decode(chain3(x, n13, A, rng, step=1), bits)
            rows.append((cnr, m, res))
            print(f"CNR {cnr} dB  m {m*100:5.1f} %  " + "  ".join(f"{k}: {('--' if v is None else v):>3}" for k, v in res.items()), flush=True)
    return rows


if __name__ == "__main__":
    print("bit errors of 92 ETU (-- = frame not found); det = best of gain x2/x4.3/x11")
    run()
