"""Integer model of gateware/rtl/reader_a_det.v. Returns (carrier per sample, pause flag per 16-sample window)."""
import numpy as np


def run(codes, drop_on=128, drop_off=64):
    codes = [int(c) for c in codes]
    base = None
    carrier = 1
    car, win, seen = [], [], 0
    for i, x in enumerate(codes):
        if i < 256:
            nxt = 1
            if i == 255:
                base = sum(codes[:256]) >> 8
        else:
            if x < base - drop_on:
                nxt = 0
            elif x > base - drop_off:
                nxt = 1
            else:
                nxt = carrier
        # the calibrated flag is set after sample 255, so sample 255 itself is not evaluated yet
        if i >= 256 and nxt == 0:
            pass
        car.append(nxt)
        carrier = nxt
        paused = (i >= 256 and nxt == 0)
        if i % 16 == 15:
            win.append(1 if (seen or paused) else 0)
            seen = 0
        elif paused:
            seen = 1
    return np.array(car), np.array(win)
