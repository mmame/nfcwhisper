"""Variants of the type B tag demodulator for sample-clock offsets: fixed reference (as in the gateware), decision-directed reference tracking,
and differential detection. Integer arithmetic; only the DATA part differs from tagb2.demod_hw (SOF search is identical)."""
import numpy as np
import iq_a_hw as H
import tagb2 as T


def demod_var(codes, mode="fixed", alpha_shift=2, margin=4, hold=None):
    wi, wq = T.windows_iq(codes)
    wi = [int(v) for v in wi]; wq = [int(v) for v in wq]
    amp = np.abs(np.array(wi)) + np.abs(np.array(wq))
    tick_arr, _ = H.run(amp, margin=margin)
    tick = np.concatenate([np.zeros(16, int), tick_arr])
    bits = []
    state = "IDLE"; cnt = 0; ir = qr = 0; low = 0; skip = 0
    for t in range(len(wi)):
        tk = int(tick[t])
        if hold is not None and t < len(hold) and hold[t]: tk = 0
        if state == "IDLE":
            if tk: state = "BURST"; cnt = 1; ir = qr = 0
        elif state == "BURST":
            if not tk: state = "IDLE"
            else:
                cnt += 1
                if 2 < cnt <= 8: ir += wi[t]; qr += wq[t]
                if cnt == 8:
                    ir_hi, qr_hi = ir, qr                       # high resolution reference (6 window sum)
                    s = 0; a, b = ir, qr
                    while not (-16 <= a <= 15 and -16 <= b <= 15):
                        a >>= 1; b >>= 1; s += 1
                    ir_s, qr_s = a, b
                    rr = ir_s * ir_s + qr_s * qr_s
                    T_ = (rr << s) >> 4
                    state = "SKIP"; skip = 3; low = 0
        elif state == "SKIP":
            skip -= 1
            if skip == 0: state = "SOF"
        else:
            d = wi[t] * ir_s + wq[t] * qr_s
            low = 0 if tk else low + 1
            if low >= 2: state = "IDLE"; continue
            if state == "SOF":
                if d < -T_:
                    state = "DATA"; sumd = d; vi = wi[t]; vq = wq[t]; wc = 1
                    prev_bit = 1; pi_s, pq_s = ir_s, qr_s
            else:
                sumd += d; vi += wi[t]; vq += wq[t]; wc += 1
                if wc == 8:
                    if mode == "diff":
                        dd = vi * pi_s + vq * pq_s
                        bit = prev_bit if dd >= 0 else 1 - prev_bit
                        prev_bit = bit
                        a, b = vi, vq; sh = 0
                        while not (-16 <= a <= 15 and -16 <= b <= 15):
                            a >>= 1; b >>= 1; sh += 1
                        pi_s, pq_s = a, b
                    else:
                        bit = 1 if sumd >= 0 else 0
                        if mode == "track":
                            ai, aq = (vi, vq) if bit else (-vi, -vq)
                            ai, aq = (ai * 3) >> 2, (aq * 3) >> 2          # 8 windows -> scale of the 6 window reference
                            ir_hi += (ai - ir_hi) >> alpha_shift
                            qr_hi += (aq - qr_hi) >> alpha_shift
                            ir_s, qr_s = ir_hi >> s, qr_hi >> s
                    bits.append(bit)
                    sumd = 0; vi = vq = 0; wc = 0
    return bits
