"""Integer model of gateware/rtl/reader_b_edge.v: edge events of the type B reader (10 % ASK) from the 10-bit ADC codes.
d[n] = x[n]-x[n-12]; noise = max|d| over n=24..255 (idle); initial thr = 2*noise+8; after the first edge thr = max(first/2, noise+8).
An edge: |d| > thr -> track the maximum |d| over 24 samples (trigger sample included), event time = time of max - 6, dead time until trigger+40."""


def run(codes, margin=8, emit=None):
    x = [int(c) for c in codes]
    n_s = len(x)
    d = [0] * n_s
    for n in range(12, n_s):
        d[n] = x[n] - x[n - 12]
    noise = max(abs(d[n]) for n in range(24, 256))
    thr = 2 * noise + margin
    first = True
    ev = []
    n = 256
    while n < n_s:
        if abs(d[n]) > thr:
            best, tb = abs(d[n]), n
            for k in range(1, 24):
                if n + k < n_s and abs(d[n + k]) > best:
                    best, tb = abs(d[n + k]), n + k
            ev.append(((tb - 6) & 0xFFFF, 1 if d[tb] > 0 else 0))
            if emit is not None:
                emit.append(n + 23)                      # sample whose processing makes edge_valid pulse (one clock later)
            if first and best >= 4 * (2 * noise + margin):
                first = False
                thr = max(best >> 1, noise + margin)
            n += 40
        else:
            n += 1
    return ev
