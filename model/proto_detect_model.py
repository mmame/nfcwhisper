"""Cycle-exact model of gateware/rtl/proto_detect.v (protocol detection: type A pauses, type B start of frame) and the vector generator for
gateware/sim/tb_proto_detect.v.  Run from this folder:  python proto_detect_model.py   (writes ../gateware/sim/vec_pd_stim.hex, vec_pd_exp.hex)."""
import os

A_MIN, A_MAX, B_MIN, B_MAX = 16, 64, 1240, 1440


def gray(x):
    return x ^ (x >> 1)


class ProtoDetect:
    def __init__(self):
        self.reset()

    def reset(self):
        self.car_q = 1
        self.lw = 0
        self.a_bin = 0
        self.b_bin = 0
        self.a_gray = 0
        self.b_gray = 0
        self.seen_a = 0
        self.seen_b = 0
        self.last_b = 0
        self.fall_v = 0
        self.t_fall = 0

    def step(self, rst, cal, car, ev_v, ev_d, ev_t):
        """One clock edge; the inputs are the values before the edge, the state afterwards is the new output."""
        if rst:
            self.reset()
            return
        dt = (ev_t - self.t_fall) & 0xFFFF
        low_end = cal and (not self.car_q) and car
        a_hit = low_end and A_MIN <= self.lw <= A_MAX
        b_hit_c = low_end and B_MIN <= self.lw <= B_MAX
        b_hit_e = cal and ev_v and ev_d and self.fall_v and B_MIN <= dt <= B_MAX
        b_hit = bool(b_hit_c or b_hit_e)
        a_hit = bool(a_hit)
        n_car_q = car
        n_lw = 0 if car else (self.lw if self.lw == 0x7FF else self.lw + 1)
        n_fall_v, n_t_fall = self.fall_v, self.t_fall
        if cal and ev_v:
            if not ev_d:
                n_fall_v, n_t_fall = 1, ev_t
            else:
                n_fall_v = 0
        n_a = self.a_bin + 1 if (a_hit and self.a_bin != 255) else self.a_bin
        n_b = self.b_bin + 1 if (b_hit and self.b_bin != 255) else self.b_bin
        n_ag, n_bg = gray(self.a_bin), gray(self.b_bin)      # registered from the old binary value
        n_sa = 1 if a_hit else self.seen_a
        n_sb = 1 if b_hit else self.seen_b
        n_last = 1 if b_hit else (0 if a_hit else self.last_b)
        self.car_q, self.lw, self.fall_v, self.t_fall = n_car_q, n_lw, n_fall_v, n_t_fall
        self.a_bin, self.b_bin, self.a_gray, self.b_gray = n_a, n_b, n_ag, n_bg
        self.seen_a, self.seen_b, self.last_b = n_sa, n_sb, n_last


def scenario():
    """List of (rst, cal, car, ev_v, ev_d, ev_t) per clock cycle."""
    cyc = []
    n = [0]                                   # sample counter that the edge detector would report (only used for ev_t)

    def idle(k, cal=1):
        for _ in range(k):
            cyc.append((0, cal, 1, 0, 0, 0))

    def low(width, cal=1):
        for _ in range(width):
            cyc.append((0, cal, 0, 0, 0, 0))

    def pause(width):
        low(width)
        idle(20)

    def ev(d, t):
        cyc.append((0, 1, 1, 1, d, t & 0xFFFF))
        idle(3)

    cyc.append((1, 0, 1, 0, 0, 0))            # reset
    idle(10, cal=0)
    low(40, cal=0)                            # pause during calibration: ignored
    idle(10, cal=0)
    ev_during_cal = [(0, 0, 1, 1, 0, 100), (0, 0, 1, 1, 1, 1380)]
    cyc.extend(ev_during_cal)                 # edge pair during calibration: ignored (cal = 0)
    idle(10, cal=0)
    idle(30)
    # type A: pause widths around the limits
    for w in (5, 15, 16, 40, 64, 65, 96, 128):
        pause(w)
    # type B through the pause threshold: long low periods
    for w in (1239, 1240, 1300, 1440, 1441):
        pause(w)
    # type B through the edge pair
    ev(0, 5000); ev(1, 5000 + 1280)           # counts
    ev(0, 9000); ev(1, 9000 + 1239)           # too short
    ev(0, 12000); ev(1, 12000 + 1440)         # counts (upper limit)
    ev(0, 15000); ev(1, 15000 + 1441)         # too long
    ev(0, 20000); ev(0, 20500); ev(1, 20500 + 1300)   # second fall replaces the first: counts once
    ev(1, 30000)                              # rising edge without a falling edge before: no count
    ev(0, 65000); ev(1, (65000 + 1300) & 0xFFFF)      # time counter wraps: dt = 1300, counts
    # same cycle: a long low period ends together with a matching edge pair: one count
    ev(0, 40000)
    low(1300)
    cyc.append((0, 1, 1, 1, 1, 40000 + 1300))  # car rises in the same cycle as the rising edge event
    idle(30)
    # type A again, last evidence A
    pause(30); pause(30)
    # saturation: 300 short pauses
    for _ in range(300):
        pause(30)
    for _ in range(300):
        ev(0, 1000); ev(1, 1000 + 1300)
    idle(40)
    cyc.append((1, 1, 1, 0, 0, 0))            # re-arm: counters cleared
    idle(20)
    pause(20)                                 # after reset: cal is 1 again here, one A
    idle(20)
    return cyc


def main():
    cyc = scenario()
    pd = ProtoDetect()
    stim, exp = [], []
    for (rst, cal, car, ev_v, ev_d, ev_t) in cyc:
        stim.append((rst << 19) | (cal << 18) | (car << 17) | (ev_v << 16) | (ev_d << 20) | ev_t)
        pd.step(rst, cal, car, ev_v, ev_d, ev_t)
        exp.append((pd.seen_a << 18) | (pd.seen_b << 17) | (pd.last_b << 16) | (pd.a_gray << 8) | pd.b_gray)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'gateware', 'sim')
    with open(os.path.join(out, 'vec_pd_stim.hex'), 'w') as f:
        for v in stim:
            f.write('%06x\n' % v)
    with open(os.path.join(out, 'vec_pd_exp.hex'), 'w') as f:
        for v in exp:
            f.write('%05x\n' % v)
    print('cycles', len(cyc), 'final A', pd.a_bin, 'B', pd.b_bin, 'seen', pd.seen_a, pd.seen_b, 'last_b', pd.last_b)
    # a few spot values (before the saturation block) for the log
    pd2 = ProtoDetect()
    for k, (rst, cal, car, ev_v, ev_d, ev_t) in enumerate(cyc):
        pd2.step(rst, cal, car, ev_v, ev_d, ev_t)
        if k in (len(cyc) // 6, len(cyc) // 3):
            print('  cycle', k, 'A', pd2.a_bin, 'B', pd2.b_bin)


if __name__ == '__main__':
    main()
