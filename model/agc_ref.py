"""Reference model of the automatic gain control (to be ported to the RP2040 firmware).
Inputs: RSSI (RP2040 ADC, 12 bit, divider 47k/47k from the detector output, so RSSI = Vdc/2), an 'activity' flag from the FPGA (reader/tag modulation seen in the last
~2.4 ms) and, optionally, the clipping counter of the FPGA. Output: the gain index 0..3 -> (GAIN_B, GAIN_A) of the 74HC4052:
    index 0 = x2 (00, power-up default), 1 = x1.47 (01; 4.7 k || 47 pF instead of R25 0 ohm, was x1), 2 = x4.3 (10), 3 = x11 (11)
Rule: use the highest gain for which A_est * gain <= T (T = 20 V by default since 2026-12-04, was 12 V: the original value was a guess for the amplifier swing; on the board the card side decodes better at higher gain, see docs/agc.md);
hysteresis 10 % / 20 %; never switch while the FPGA reports activity. All numbers (diode drop, T) are assumptions to be calibrated on the board."""
import numpy as np

GAIN_VAL = {0: 2.0, 1: 1.47, 2: 4.3, 3: 11.0}
ORDER = [3, 2, 0, 1]                 # from the highest gain (x11) to the lowest (x1.47)
VF, EPS = 0.2, 0.1                   # detector model: Vdc = softplus(A - Vf)


def vdc_of_a(a):
    x = a - VF
    return 0.5 * (x + np.sqrt(x * x + EPS * EPS))


def rssi_code(a):
    return int(round(0.5 * vdc_of_a(a) / 3.3 * 4095))


# lookup table code -> A (monotonic inverse of the model), 4096 entries
_A = np.linspace(0, 6, 60001)
_C = np.array([0.5 * vdc_of_a(x) / 3.3 * 4095 for x in _A])
A_OF_CODE = np.interp(np.arange(4096), _C, _A)


class Agc:
    def __init__(self, T=20.0, a_floor=0.04, hyst_dn=1.10, hyst_up=0.80):
        self.T, self.a_floor, self.hd, self.hu = T, a_floor, hyst_dn, hyst_up
        self.idx = 0                                # power-up default x2

    def update(self, rssi, activity):
        if activity:
            return self.idx
        a = A_OF_CODE[int(rssi)]
        if a < self.a_floor:
            return self.idx                         # no field: keep the gain
        g = GAIN_VAL[self.idx]
        pos = ORDER.index(self.idx)
        if a * g > self.T * self.hd and pos < len(ORDER) - 1:
            # step down until A*g <= T
            while pos < len(ORDER) - 1 and a * GAIN_VAL[ORDER[pos]] > self.T:
                pos += 1
        elif pos > 0 and a * GAIN_VAL[ORDER[pos - 1]] < self.T * self.hu:
            while pos > 0 and a * GAIN_VAL[ORDER[pos - 1]] < self.T * self.hu:
                pos -= 1
        self.idx = ORDER[pos]
        return self.idx


def gain_pins(idx):
    return idx & 1, (idx >> 1) & 1          # (GAIN_A, GAIN_B)


if __name__ == "__main__":
    rng = np.random.default_rng(1)
    agc = Agc()
    print("steady state: A (V) -> RSSI code -> gain")
    for a in (0.03, 0.06, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2, 2.0, 3.0, 5.0):
        agc2 = Agc(); idx = None
        for _ in range(5): idx = agc2.update(rssi_code(a), False)
        print(f"A={a:4.2f}  code {rssi_code(a):4d}  x{GAIN_VAL[idx]}")
    # sweep up and down with activity bursts: gain must only change in idle phases and must not hunt
    a_t = np.concatenate([np.linspace(0.05, 4.0, 400), np.linspace(4.0, 0.05, 400)])
    last, changes, bad = agc.idx, 0, 0
    for i, a in enumerate(a_t):
        act = (i // 25) % 3 == 0                                   # activity in 1 of 3 intervals
        code = rssi_code(a * (1 + rng.normal(0, 0.01)))
        g = agc.update(code, act)
        if g != last:
            changes += 1
            if act: bad += 1
            last = g
    print("sweep 0.05 -> 4 -> 0.05 V: gain changes", changes, " changes during activity", bad)
