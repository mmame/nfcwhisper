"""Type B tag (BPSK on 847.5 kHz subcarrier, 1 ETU = 128 samples) generator and two demodulators.
ppm = difference between the carrier-derived subcarrier and our sample clock."""
import numpy as np
import rfsim as R

ETU = R.ETU


def tag_frame_bits(data):
    bits = [0] * 11                      # SOF (low) approx.
    for b in data:
        bits += [0] + [(b >> i) & 1 for i in range(8)] + [1]   # start, data LSB first, stop
    bits += [0] * 10                     # EOF (low)
    return bits


def tag_envelope_B(bits, total_len, start, m=0.03, ppm=0.0, lead_sub=16 * 8):
    """Modulation signal in units of the carrier. A BPSK burst of unmodulated subcarrier precedes the SOF."""
    mod = np.zeros(total_len)
    n0 = start - lead_sub
    t = np.arange(total_len)
    ph = 2 * np.pi * (1 + ppm * 1e-6) * (t - n0) / 16
    sq = np.where(np.sin(ph) >= 0, 0.5, -0.5)
    sign = np.ones(total_len)
    for i, b in enumerate(bits):
        a = start + i * ETU
        sign[a:a + ETU] = -1.0 if b else 1.0
    end = start + len(bits) * ETU
    mod[n0:end] = (sq * sign)[n0:end]
    return m * mod, start, end


def demod(codes, start, nbits, ppm_track=False):
    """Per-ETU I/Q correlation (one full ETU = 128 samples). Reference phase from the pre-SOF burst.
    Returns decided bits."""
    x = codes.astype(float)
    x -= np.mean(x[:200])
    n = np.arange(len(x))
    ref_phase = None
    # reference from burst before the SOF
    bs = start - 16 * 8
    def iq(a, z, w=0.0):
        k = np.arange(a, z)
        c = np.cos(2 * np.pi * (k % 16) / 16 + w)
        s = np.sin(2 * np.pi * (k % 16) / 16 + w)
        return x[a:z] @ c, x[a:z] @ s
    i0, q0 = iq(bs + 16, start)
    ref = np.arctan2(q0, i0)
    out = []
    for e in range(nbits):
        a = start + e * ETU
        i, q = iq(a, a + ETU)
        d = i * np.cos(ref) + q * np.sin(ref)
        bit = 1 if d < 0 else 0
        out.append(bit)
        if ppm_track:                       # decision-directed phase update
            ph = np.arctan2(q, i)
            if bit: ph += np.pi
            err = np.angle(np.exp(1j * (ph - ref)))
            ref += 0.5 * err
    return out
