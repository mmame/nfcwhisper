"""Type B reader path: NRZ-L, 10 % ASK, 106 kbit/s. Generator plus an edge-based detector.
The detector works on edges because the AC-coupled chain (tau ~ 10 us) lets a long low level (SOF = 10 ETU = 94 us) decay."""
import numpy as np
import rfsim as R

ETU = R.ETU


def reader_bits(data):
    bits = [0] * 10 + [1] * 2               # SOF: 10 ETU low, 2 ETU high
    for b in data:
        bits += [0] + [(b >> i) & 1 for i in range(8)] + [1]
    bits += [0] * 10                        # EOF: 10 ETU low
    return bits


def reader_envelope_B(bits, depth=0.1, lead=400, tail=600, edge=30):
    """Carrier envelope: 1.0 for logic 1, 1-depth for logic 0; edges shaped (raised cosine, `edge` samples ~ 2.2 us)."""
    n = lead + len(bits) * ETU + tail
    lvl = np.ones(n)
    for i, b in enumerate(bits):
        if not b:
            lvl[lead + i * ETU: lead + (i + 1) * ETU] = 1 - depth
    k = np.hanning(edge + 2)[1:-1]
    k /= k.sum()
    env = np.convolve(np.pad(lvl, edge, mode="edge"), k, mode="same")[edge:-edge]
    return env, lead


def detect(codes, thr_frac=0.5, idle=300):
    """Edge detector: d[n] = x[n] - x[n-12]; edge when |d| exceeds thr; threshold from the first falling edge
    (thr = thr_frac * |first edge height|, but at least 3 sigma of the idle noise). Returns (edge_index, direction) list."""
    x = codes.astype(float)
    d = np.zeros_like(x)
    d[12:] = x[12:] - x[:-12]
    sig = max(np.std(d[24:idle]), 1.0)
    thr = 8 * sig                           # until the first real edge is seen
    edges = []
    hold = 0
    n = 0
    first = None
    while n < len(d):
        if abs(d[n]) > thr and n > idle:
            # take the extremum within the next 24 samples
            seg = d[n:n + 24]
            j = int(np.argmax(np.abs(seg)))
            h = seg[j]
            if first is None:
                first = abs(h)
                thr = max(thr_frac * first, 5 * sig)
            edges.append((n + j - 6, 1 if h > 0 else -1))
            n += 40
        else:
            n += 1
    return edges


def decode(edges):
    """Rebuild NRZ-L from edges: first falling edge starts the SOF. Sample the middle of each ETU."""
    if not edges or edges[0][1] != -1:
        return None
    t0 = edges[0][0]
    state = 0
    out = []
    ei = 1
    nET = 0
    last = edges[-1][0]
    while t0 + nET * ETU + ETU // 2 < last + ETU:
        mid = t0 + nET * ETU + ETU // 2
        while ei < len(edges) and edges[ei][0] <= mid:
            ei += 1
        # state = after last edge before mid
        s = 0
        if ei > 0:
            s = 0 if edges[ei - 1][1] == -1 else 1
        out.append(s)
        nET += 1
    return out
