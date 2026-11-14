"""Bit-exact model of gateware/rtl/agc_mon.v and vector generator for tb_agc_mon."""
import sys
import numpy as np


def model(codes, act_cycles, otr=None):
    n = len(codes)
    clip_c = 0; act_c = 0; act_p = 0
    act = np.zeros(n, int); snaps = []
    acts = set(act_cycles)
    for k in range(n):
        s = int(codes[k])
        clip = (otr is not None and otr[k]) or s <= 2 or s >= 1021
        clip_n = min(15, clip_c + 1) if clip else clip_c
        ev = 1 if k in acts else 0
        act[k] = 1 if (act_c or act_p or ev) else 0
        if (k & 0x1FFF) == 0x1FFF:
            snaps.append([k, clip_n, 0])
            clip_c = 0; act_p = act_c | ev; act_c = 0
        else:
            clip_c = clip_n
            if ev: act_c = 1
    for i, sn in enumerate(snaps):
        sn[2] = (i + 1) & 1
    return act, snaps


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    codes = [int(l, 16) for l in open(out + "/vec_bm_codes.hex").read().split()]
    for k in range(5000, 5040): codes[k] = 0              # inject samples at the rails (clip counter test)
    for k in range(12000, 12300): codes[k] = 1023 if k % 3 else 1021
    acts = [3000, 3016, 3032, 9000, 15000, 15016]
    act, snaps = model(codes, acts)
    NL = chr(10)
    open(out + "/vec_agc_codes.hex", "w").write(NL.join("%03x" % c for c in codes) + NL)
    open(out + "/vec_agc_act.hex", "w").write(NL.join("%x" % a for a in act) + NL)
    open(out + "/vec_agc_snap.hex", "w").write(NL.join("%x" % ((c << 1) | s) for _, c, s in snaps) + NL)
    sa = set(acts)
    open(out + "/vec_agc_events.hex", "w").write(NL.join("%x" % (1 if k in sa else 0) for k in range(len(codes))) + NL)
    print(len(codes), "samples,", len(snaps), "interval snapshots:", snaps)
