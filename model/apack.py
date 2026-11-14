"""Model of the type A packer in gateware/rtl/event_pack.v (mode A): 7 windows per word with idle suppression.
Word formats: {2'b00, reader[6:0], tag[6:0]} (oldest window in the MSB; reader bit 1 = carrier present, tag bit 1 = subcarrier) and {2'b01, count[13:0]} = `count` idle GROUPS of 7 windows skipped.
An idle group (all carrier, no tag) is sent as a normal word for the first TAIL = 5 groups after activity (so that the decoders see the end of a frame), later idle groups are
not sent but counted (the gap word comes before the next group with activity, or when 16380 windows are counted)."""

TAIL = 5
MAXGAP = 2340          # groups (16380 windows)


def pack(carrier, ticks):
    """carrier[j], ticks[j]: per window (j = 0 is the first window after the calibration of the tag detector). Returns the list of 16-bit words."""
    words = []
    rd = tg = cnt = idle_run = idle_cnt = 0
    for j in range(len(ticks)):
        rd = ((rd << 1) | int(carrier[j])) & 0x7F
        tg = ((tg << 1) | int(ticks[j])) & 0x7F
        cnt += 1
        if cnt < 7:
            continue
        cnt = 0
        data = (0 << 14) | (rd << 7) | tg
        if rd == 0x7F and tg == 0:
            if idle_run < TAIL:
                words.append(data); idle_run += 1
            elif idle_cnt + 1 == MAXGAP:
                words.append((1 << 14) | MAXGAP); idle_cnt = 0
            else:
                idle_cnt += 1
        else:
            idle_run = 0
            if idle_cnt:
                words.append((1 << 14) | idle_cnt); idle_cnt = 0
            words.append(data)
    return words
