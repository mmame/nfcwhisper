"""ISO-like type B tag frame generator (BPSK, NRZ-L; logic 1 = same phase as the unmodulated burst) and the integer model of the
gateware demodulator `tag_b_demod` (gateware/rtl/tag_b_demod.v)."""
import numpy as np
import rfsim as R
import iq_a_hw as H

ETU = R.ETU
REF_MAX = 15
SKIP_WINDOWS = 3
I_SQ = np.array([1] * 8 + [-1] * 8)
Q_SQ = np.roll(I_SQ, 4)


def frame_bits(data):
    bits = [0] * 10 + [1] * 2                       # SOF: 10 etu logic 0, 2 etu logic 1
    for b in data:
        bits += [0] + [(b >> i) & 1 for i in range(8)] + [1]
    bits += [0] * 10                                # EOF: 10 etu logic 0
    return bits


def tag_signal(bits, total_len, burst_start, burst_windows=8, m=0.03, ppm=0.0):
    """Modulation (in units of the carrier): unmodulated burst of `burst_windows` windows (16 samples each), then the bits.
    Returns (mod, sof_start, end)."""
    sof = burst_start + burst_windows * 16
    end = sof + len(bits) * ETU
    t = np.arange(total_len)
    ph = 2 * np.pi * (1 + ppm * 1e-6) * (t - burst_start) / 16
    sq = np.where(np.sin(ph) >= 0, 0.5, -0.5)
    sign = np.ones(total_len)
    for i, b in enumerate(bits):
        sign[sof + i * ETU: sof + (i + 1) * ETU] = 1.0 if b else -1.0
    mod = np.zeros(total_len)
    mod[burst_start:end] = (sq * sign)[burst_start:end]
    return m * mod, sof, end


def windows_iq(codes):
    x = codes.astype(np.int64)
    n = len(x) // 16
    w = x[:n * 16].reshape(n, 16)
    return w @ I_SQ, w @ Q_SQ


def demod_hw(codes, margin=4, ref_skip=2, ref_n=6, thr_shift=4, hold=None):
    """Integer model. Returns (events, ticks). events: ('sof', window), ('bit', b), ('end', nbits_left)."""
    wi, wq = windows_iq(codes)
    amp = np.abs(wi) + np.abs(wq)
    tick_arr, _ = H.run(amp, margin=margin)
    tick = np.concatenate([np.zeros(16, int), tick_arr])
    ev = []
    state = "IDLE"; cnt = 0; ir = qr = 0; low = 0; skip = 0
    sumd = 0; wc = 0; nb = 0; acc = 0
    for t in range(len(wi)):
        tk = int(tick[t])
        if hold is not None and t < len(hold) and hold[t]:
            tk = 0                                   # reader activity: ignore the subcarrier detector
        if state == "IDLE":
            if tk:
                state = "BURST"; cnt = 1; ir = qr = 0
        elif state == "BURST":
            if not tk:
                state = "IDLE"
            else:
                cnt += 1
                if ref_skip < cnt <= ref_skip + ref_n:
                    ir += int(wi[t]); qr += int(wq[t])
                if cnt == ref_skip + ref_n:
                    s = 0
                    ir_t, qr_t = ir, qr
                    while not (-16 <= ir_t <= 15 and -16 <= qr_t <= 15):   # in the gateware: one arithmetic shift of both per clock
                        ir_t >>= 1; qr_t >>= 1; s += 1
                    ir_s, qr_s = ir_t, qr_t
                    rr = ir_s * ir_s + qr_s * qr_s
                    T = (rr << s) >> thr_shift
                    state = "SKIP"; skip = SKIP_WINDOWS; low = 0
        elif state == "SKIP":                                  # the set-up needs up to about 33 clocks: the next windows are dropped
            skip -= 1
            if skip == 0:
                state = "SOF"
        elif state in ("SOF", "DATA"):
            low = 0 if tk else low + 1
            if low >= 2:
                if state == "DATA":
                    ev.append(("end", nb, acc, t))
                state = "IDLE"; nb = 0; acc = 0; continue
            if state == "SOF":
                d = int(wi[t]) * ir_s + int(wq[t]) * qr_s
                if d < -T:
                    state = "DATA"; ev.append(("sof", t)); vi = int(wi[t]); vq = int(wq[t]); wc = 1; nb = 0; acc = 0
                    prev_bit = 1; pi_s, pq_s = ir_s, qr_s           # the first ETU is compared with the burst reference (logic 1)
            else:
                vi += int(wi[t]); vq += int(wq[t]); wc += 1
                if wc == 8:                                         # differential detection: this ETU against the previous one
                    dd = vi * pi_s + vq * pq_s
                    bit = prev_bit if dd >= 0 else 1 - prev_bit
                    prev_bit = bit
                    a_, b_ = vi, vq
                    while not (-16 <= a_ <= 15 and -16 <= b_ <= 15):
                        a_ >>= 1; b_ >>= 1
                    pi_s, pq_s = a_, b_
                    ev.append(("bit", bit, t))
                    acc = ((acc << 1) | bit) & 0xFF; nb += 1
                    if nb == 8: nb = 0; acc = 0
                    vi = vq = 0; wc = 0
    return ev, tick
