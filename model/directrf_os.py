"""Does oversampling help a 10 bit ADC (MS9280, up to 35 MS/s)? Direct sampling at several rates fs with analytic carrier (no interpolation error),
band-limited noise (interpolated), aperture jitter, N bit quantisation, I/Q mixing with the exact carrier (float or square-wave LO),
low pass (61-tap FIR or integrate-and-dump), same decoder as in directrf.py."""
import sys
import numpy as np
import directrf as D

FC, FSIM, OS = D.FC, D.FSIM, D.OS
A = 0.45


def chain5(x, env16, n13, rng, fs, bits=10, jitter_ps=20.0, lo="float", filt="fir", ppm=30, phi0=0.7):
    n = len(x)
    tgrid = np.arange(n) / FSIM
    A_ = A
    noise = x - A_ * env16 * np.cos(2 * np.pi * FC * (1 + ppm * 1e-6) * tgrid + phi0)
    tk = np.arange(0, n / FSIM - 1e-6, 1 / fs)
    tj = tk + rng.normal(0, jitter_ps * 1e-12, len(tk))
    idx = np.minimum((tj * FSIM).astype(int), n - 1)
    xs = A_ * env16[idx] * np.cos(2 * np.pi * FC * (1 + ppm * 1e-6) * tj + phi0) + np.interp(tj, tgrid, noise)
    q = 1.0 / (2 ** bits)
    xs = np.clip(np.round(xs / q) * q, -0.5, 0.5)
    ph = 2 * np.pi * ((FC * (1 + ppm * 1e-6) * tk) % 1.0)
    if lo == "float":
        li, lq = np.cos(ph), -np.sin(ph)
    else:                                              # square-wave LO: additions only
        li, lq = np.where(np.cos(ph) >= 0, 1.0, -1.0), np.where(np.sin(ph) >= 0, -1.0, 1.0)
    I, Qq = xs * li, xs * lq
    dec = max(1, int(round(fs / 4.52e6)))
    if filt == "fir":
        nt = int(round(61 * fs / 19.724e6)) | 1             # same time span as the 61 taps at 19.7 MS/s
        h = D.lowpass_fir(fs, 1.3e6, nt)
        pad = nt
        def f(v): return np.convolve(np.concatenate([np.full(pad, v[:50].mean()), v, np.full(pad, v[-50:].mean())]), h, mode="same")[pad:-pad]
        I, Qq = f(I), f(Qq)
        dec = 1                                        # no decimation: the envelope keeps the full rate (avoids resampling losses in the model)
    else:                                              # integrate and dump over dec samples
        m = len(I) // dec
        I, Qq = I[:m * dec].reshape(m, dec).sum(axis=1), Qq[:m * dec].reshape(m, dec).sum(axis=1)
    env = np.hypot(I, Qq)
    return D.env_to_codes(env, fs / dec, n13, max(env[50:100].mean(), 1e-9), K=4000.0)


def main():
    ms = (0.003, 0.001)
    cases = [("10b fs18.08 fir", dict(fs=18.08e6)), ("10b fs19.7 fir", dict(fs=19.724e6)), ("10b fs24 fir", dict(fs=24.0e6)),
             ("10b fs30 fir", dict(fs=30.0e6)), ("10b fs33 fir", dict(fs=33.0e6)), ("10b fs34.7 fir", dict(fs=34.7e6)),
             ("10b fs33 dump+sqLO", dict(fs=33.0e6, lo="sq", filt="dump")), ("10b fs19.7 dump+sqLO", dict(fs=19.724e6, lo="sq", filt="dump")),
             ("12b fs33 fir", dict(fs=33.0e6, bits=12))]
    print("frames without error out of 5 (CNR 80 dB, jitter 20 ps); rate in MS/s, fir = 61-tap low pass, dump = integrate-and-dump, sqLO = square-wave mixer")
    for m in ms:
        ok = {c[0]: 0 for c in cases}
        for sd in range(1, 6):
            x, env, ph, bits_, n13, A_, rng = D.make_rf(m, 80, seed=sd)
            for name, kw in cases:
                ok[name] += D.decode(chain5(x, env, n13, rng, **kw), bits_) == 0
        print(f"m {m*100:4.1f} %: " + "  ".join(f"{k}: {v}/5" for k, v in ok.items()), flush=True)


if __name__ == "__main__":
    main()
