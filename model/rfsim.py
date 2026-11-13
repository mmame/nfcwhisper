"""Synthetic envelope generator and analog/ADC chain model for passive ISO 14443 sniffing.

All time bases are in ADC samples at fs = 13.56 MHz (1 ETU = 128 samples, subcarrier period = 16 samples).
Units: the carrier envelope amplitude A is 1.0 at the detector output (before AC coupling).
Own model written from the ISO/IEC 14443-2/-3 description; no third-party code.
"""
import numpy as np

FS = 13.56e6
ETU = 128
SC = 16                      # 847.5 kHz subcarrier period in samples


def parity_odd(b):
    return 1 - (bin(b).count("1") & 1)


# ---------------- Type A -----------------
def miller_sequences(bits):
    """Modified Miller sequences X/Y/Z for a bit list (LSB first). Start = Z, end = logic 0 + Y."""
    seq = ["Z"]
    prev = "Z"
    for b in bits:
        if b:
            s = "X"
        else:
            s = "Z" if prev == "Y" else "Y"
        seq.append(s)
        prev = s
    s = "Z" if prev == "Y" else "Y"          # end of communication: logic 0 ...
    seq.append(s)
    prev = s
    seq.append("Y")                          # ... followed by sequence Y
    return seq


def bytes_to_bits_with_parity(data):
    bits = []
    for byte in data:
        bits += [(byte >> i) & 1 for i in range(8)]
        bits.append(parity_odd(byte))
    return bits


def reader_envelope_A(bits, pause=34, lead=2 * ETU, tail=0):
    """Return (envelope, end index of the last pause, length of the reader frame).
    100 % ASK pauses of about 2.5 us (34 samples)."""
    seq = miller_sequences(bits)
    n = lead + len(seq) * ETU + tail
    env = np.ones(n)
    last = 0
    for i, s in enumerate(seq):
        t0 = lead + i * ETU
        if s == "Z":
            p = t0
        elif s == "X":
            p = t0 + ETU // 2
        else:
            continue
        env[p:p + pause] = 0.0
        last = p + pause
    return env, last, lead + len(seq) * ETU


def tag_envelope_A(data, total_len, start, m=0.03):
    """OOK 847.5 kHz subcarrier, Manchester: logic 1 = D (first half), logic 0 = E (second half); SOF = D.
    Returns (modulation signal, start, end). m = peak-to-peak modulation depth relative to the carrier."""
    mod = np.zeros(total_len)
    bits = [1] + bytes_to_bits_with_parity(data)
    for i, b in enumerate(bits):
        t0 = start + i * ETU
        a, z = (t0, t0 + ETU // 2) if b else (t0 + ETU // 2, t0 + ETU)
        k = np.arange(a, min(z, total_len))
        mod[k] = np.where(((k - a) // (SC // 2)) % 2 == 0, 0.5, -0.5)
    return m * mod, start, start + len(bits) * ETU


# ---------------- analog chain -----------------
def peak_detector(x, tau_up=0.2e-6, tau_dn=1.0e-6):
    au = 1 - np.exp(-1 / (FS * tau_up))
    ad = 1 - np.exp(-1 / (FS * tau_dn))
    y = np.empty_like(x)
    v = x[0]
    for i, s in enumerate(x):
        v += (s - v) * (au if s > v else ad)
        y[i] = v
    return y


def highpass(x, tau=10e-6):
    a = 1 - np.exp(-1 / (FS * tau))
    lp = x[0]
    y = np.empty_like(x)
    for i, s in enumerate(x):
        lp += (s - lp) * a
        y[i] = s - lp
    return y


def adc_chain(env, gain=2.0, vmid=1.65, rf_gain=1.0, noise_v=0.001, adc_noise_lsb=0.7, bits=10, delay=3,
              seed=1, tau_dn=1.0e-6):
    """envelope (carrier = 1) -> peak detector -> AC coupling -> gain around VMID -> clip -> ADC codes."""
    rng = np.random.default_rng(seed)
    d = peak_detector(env * rf_gain, tau_dn=tau_dn)
    ac = highpass(d)
    v = vmid + gain * ac + rng.normal(0, noise_v, len(ac))
    v = np.clip(v, 0.0, 3.3)
    lo, hi = vmid - 0.5, vmid + 0.5                       # MS9280 mid-scale mode, 1 V range
    code = (v - lo) / (hi - lo) * (2 ** bits - 1) + rng.normal(0, adc_noise_lsb, len(v))
    code = np.clip(np.round(code), 0, 2 ** bits - 1).astype(int)
    if delay:
        code = np.concatenate([np.full(delay, code[0]), code[:-delay]])
    return code
