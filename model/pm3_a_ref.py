"""Behavioural Python port of the Proxmark3 type-A sniffer *detector* (for comparison only).

Written as a description of the logic observed in hi_iso14443a.v (GPL-3.0 upstream): same thresholds and structure, so
that our own variants can be compared against it. Treat it as a derived reference, not as our own algorithm;
the licensing route is still undecided (see docs/firmware-plan.md section 5).
"""
import numpy as np


def run(adc8, thr_high=20, hyst_on=16, hyst_off=8):
    """adc8: 8-bit samples. Returns (reader_ticks, tag_ticks, deep_flags) with one value per 16 samples."""
    n = len(adc8)
    after = 0
    pre = 0
    low_for = 0
    deep = 0
    deep_cnt = 0
    saw = 0
    prev = [0, 0, 0, 0]          # x[n-1] .. x[n-4]
    fall_max = 0
    rise_max = 0
    curbit = 0
    cnt = 0
    edge_time = 8
    reset_time = 0
    reader, tag = [], []
    for i in range(n):
        x = int(adc8[i])
        # reader channel: Schmitt trigger + loss-of-field fallback
        if x >= hyst_on:
            after = 1
        elif x < hyst_off:
            after = 0
        if x >= 192:
            low_for = 0
        else:
            if low_for == 4095:
                low_for = 0
                after = 1
            else:
                low_for += 1
        # deep modulation (reader pause) detector
        if x == 0:
            if deep_cnt == 7:
                deep = 1
                saw = 0
            else:
                deep_cnt += 1
        else:
            deep_cnt = 0
            if saw == 255:
                deep = 0
            else:
                saw += 1
        # derivative filter, taps 2,1,0,-1,-2
        f = (2 * prev[3] + prev[2]) - (2 * x + prev[0])
        prev = [x] + prev[:3]
        # tick counter alignment to the reader's falling edge
        if pre and not after:
            edge_time = cnt & 15
        if (cnt & 15) == 13 and deep:
            if edge_time == 1:
                cnt = (cnt + 2) & 127
            elif edge_time == 0:
                pass
            else:
                cnt = (cnt + 1) & 127
            edge_time = 8
        else:
            cnt = (cnt + 1) & 127
        # modulation detector sync to the reader's rising edge
        if (not pre) and after and deep:
            reset_time = ((cnt & 15) - 3) & 15
        pre = after
        # detector window
        if (cnt & 15) == reset_time:
            curbit = 1 if (fall_max > thr_high and rise_max < -thr_high) else 0
            fall_max = 0
            rise_max = 0
        else:
            if f > 0:
                if f > fall_max:
                    fall_max = f
            else:
                if f < rise_max:
                    rise_max = f
        if (cnt & 15) == 0:
            reader.append(after)
            tag.append(0 if deep else curbit)
    return np.array(reader), np.array(tag)
