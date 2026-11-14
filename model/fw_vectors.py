"""Test vectors for the RP2040 protocol decoders (firmware/proto): FPGA FIFO word streams of complete ISO 14443 A and B transactions, generated through the
signal chain model and the gateware models, plus the expected frames. Output directory: firmware/test/vectors."""
import os, sys
import numpy as np
import rfsim as R, tagb2 as T, readerb as B, readerb_hw as RH, reader_a_hw as RA, iq_a_hw as H
from crc14443 import append_a, append_b

OUT = sys.argv[1] if len(sys.argv) > 1 else "../firmware/test/vectors"
os.makedirs(OUT, exist_ok=True)
NL = chr(10)


def bits7(v): return [(v >> i) & 1 for i in range(7)]


# ---------------- type A ----------------
A_TRANS = [
    (("R", 7, [0x26]), ("T", 8, [0x04, 0x00])),
    (("R", 8, [0x93, 0x20]), ("T", 8, [0x01, 0x02, 0x03, 0x04, 0x04])),
    (("R", 8, append_a([0x93, 0x70, 0x01, 0x02, 0x03, 0x04, 0x04])), ("T", 8, append_a([0x08]))),
    (("R", 8, append_a([0x50, 0x00])), None),
]


def build_a():
    N = 400
    pieces = []
    env_parts, mod_parts = [], []
    pos = 400
    segs = []
    total = 400
    for rd, tg in A_TRANS:
        bits = bits7(rd[2][0]) if rd[1] == 7 else R.bytes_to_bits_with_parity(rd[2])
        env, last, flen = R.reader_envelope_A(bits, lead=2 * R.ETU, tail=0)
        tlen = 0
        if tg:
            tb = R.bytes_to_bits_with_parity(tg[2])
            tlen = (len(tb) + 3) * R.ETU
        piece = len(env) + 1236 + tlen + 1500
        segs.append((total, env, last, tg, piece))
        total += piece
    total += 800
    envA = np.ones(total)
    mod = np.zeros(total)
    for start, env, last, tg, piece in segs:
        envA[start:start + len(env)] = env
        if tg:
            m, t0, t1 = R.tag_envelope_A(tg[2], total, start + last + 1236, m=0.03)
            mod += m
    return envA, mod


def run_a():
    env, mod = build_a()
    codes = R.adc_chain(env * (1 + mod), gain=2, seed=5)
    car, win = RA.run(codes)
    ticks_arr, _ = H.run(np.abs(R_iq(codes)[0]) + np.abs(R_iq(codes)[1]))
    nt = len(ticks_arr)
    words = []
    for g in range(nt // 8):
        w = 0
        for b in range(2):
            j0 = g * 8 + b * 4
            byte = 0
            for i in range(4): byte = (byte << 1) | (1 - int(win[16 + j0 + i]))
            for i in range(4): byte = (byte << 1) | int(ticks_arr[j0 + i])
            w = (w << 8) | byte
        words.append(w)
    open(OUT + "/a_words.hex", "w").write(NL.join("%04x" % w for w in words) + NL)
    lines = []
    for rd, tg in A_TRANS:
        lines.append("R %d %s" % (rd[1] if rd[1] == 7 else len(rd[2]) * 8, " ".join("%02x" % b for b in rd[2])))
        if tg: lines.append("T %d %s" % (len(tg[2]) * 8, " ".join("%02x" % b for b in tg[2])))
    open(OUT + "/a_expected.txt", "w").write(NL.join(lines) + NL)
    print("A:", len(codes), "samples,", len(words), "words,", len(lines), "expected frames")


def R_iq(codes):
    wi, wq = T.windows_iq(codes)
    return wi, wq


# ---------------- type B ----------------
B_TRANS = [
    (append_b([0x05, 0x00, 0x00]), append_b([0x50, 0x12, 0x34, 0x56, 0x78, 0x00, 0x00, 0x00, 0x00, 0x00, 0x71, 0x81])),
    (append_b([0x1D, 0x12, 0x34, 0x56, 0x78, 0x00, 0x08, 0x01, 0x00]), append_b([0x00])),
]


def run_b():
    total = 400
    plan = []
    for rd, tg in B_TRANS:
        rbits = B.reader_bits(rd)
        renv, lead = B.reader_envelope_B(rbits, depth=0.1, lead=300, tail=0)
        tbits = T.frame_bits(tg)
        burst0 = total + len(renv) + 1300
        tlen = 16 * 16 + (len(tbits) + 6) * R.ETU
        plan.append((total, renv, burst0, tbits))
        total = burst0 + tlen + 1500
    total += 800
    env = np.ones(total); mod = np.zeros(total)
    for start, renv, burst0, tbits in plan:
        env[start:start + len(renv)] = renv
        m, s0, e0 = T.tag_signal(tbits, total, burst0, burst_windows=16, m=0.03, ppm=100)
        mod += m
    codes = R.adc_chain(env * (1 + mod), gain=4.3, noise_v=0.001, seed=7)
    emit = []
    edges = RH.run(codes, emit=emit)
    nwin = len(codes) // 16
    hold = np.zeros(nwin, int)
    for t in range(nwin):
        prev = [e for e in emit if e <= 16 * t + 15]
        if prev and 0 <= t - prev[-1] // 16 <= 54: hold[t] = 1
    ev, tick = T.demod_hw(codes, hold=hold)
    items = []                                                   # (emission sample, word)
    for (t, d), e in zip(edges, emit):
        items.append((e + 1, ((0b010 | d) << 13) | (t & 0x1FFF)))
    bitbuf = []
    for e in ev:
        if e[0] == "sof":
            items.append((16 * e[1] + 16 + 12, (0b100 << 13) | ((e[1] & 0x1FF) << 4))); bitbuf = []
        elif e[0] == "bit":
            bitbuf.append(e[1])
            if len(bitbuf) == 8:
                items.append((16 * e[2] + 16 + 30, (0b101 << 13) | int("".join(map(str, bitbuf)), 2))); bitbuf = []
        else:
            items.append((16 * e[3] + 16 + 12, (0b110 << 13) | (e[1] << 8) | e[2]))
    for k in range(0, total // 4096 + 1):
        items.append((4096 * k, (0b000 << 13) | ((4096 * k >> 2) & 0x1FFF)))
    items.sort(key=lambda x: x[0])
    open(OUT + "/b_words.hex", "w").write(NL.join("%04x" % w for _, w in items) + NL)
    lines = []
    for rd, tg in B_TRANS:
        lines.append("R %d %s" % (len(rd) * 8, " ".join("%02x" % b for b in rd)))
        lines.append("T %d %s" % (len(tg) * 8, " ".join("%02x" % b for b in tg)))
    open(OUT + "/b_expected.txt", "w").write(NL.join(lines) + NL)
    print("B:", len(codes), "samples,", len(items), "words,", len(edges), "edges,", len([e for e in ev if e[0] == 'bit']), "tag bits")


if __name__ == "__main__":
    run_a()
    run_b()
