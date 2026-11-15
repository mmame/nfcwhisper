"""How much does the NFCwhisper board load a reader field?  Three coupled series resonant loops (lumped model, frequency domain):
reader antenna (loop 1, series tuned to 13.56 MHz, voltage drive), our board (loop 2, PCB coil + tuning capacitors + detector loading) and an ISO card (loop 3).
All component values are assumptions (typical ranges), the model compares variants; it does not predict absolute field strengths.  Run: python coil_loading.py"""
import numpy as np

F = 13.56e6
W = 2 * np.pi * F


def loop(L, f0, R):
    """series RLC loop with the capacitor chosen for the resonance frequency f0; returns (L, C, R)"""
    C = 1.0 / ((2 * np.pi * f0) ** 2 * L)
    return L, C, R


def solve(loops, k, v1=1.0):
    n = len(loops)
    Z = np.zeros((n, n), complex)
    for i, (L, C, R) in enumerate(loops):
        Z[i, i] = R + 1j * W * L + 1.0 / (1j * W * C)
    for (i, j), kij in k.items():
        M = kij * np.sqrt(loops[i][0] * loops[j][0])
        Z[i, j] = Z[j, i] = 1j * W * M
    V = np.zeros(n, complex); V[0] = v1
    return np.linalg.solve(Z, V)


def run():
    reader = loop(1.0e-6, 13.56e6, 4.0)          # 1 uH antenna, loaded Q about 21 (series R includes the matching network)
    card = loop(3.5e-6, 15.5e6, 25.0)            # ISO card: 3.5 uH, resonance 15.5 MHz, series equivalent of the chip load -> Q about 12
    print("reader: Q = %.0f, card: Q = %.0f" % (W * 1.0e-6 / 4.0, W * 3.5e-6 / 25.0))
    # our board variants: (name, resonance MHz, series R of the loaded tank in ohm)
    variants = [("as designed: 14.8 MHz, Q 40", 14.8e6, 6.2), ("detuned: 17 MHz, Q 40", 17.0e6, 6.2), ("damped R22: 14.8 MHz, Q 12", 14.8e6, 20.0),
                ("detuned and damped: 17 MHz, Q 12", 17.0e6, 20.0), ("at 13.56 MHz, Q 40 (worst case)", 13.56e6, 6.2)]
    print("\n(A) reader current with the board near the reader (no card), relative to the free reader antenna")
    print("%-36s %s" % ("board variant \ coupling k12", "   ".join("k=%.2f" % x for x in (0.05, 0.10, 0.20, 0.30, 0.40))))
    free = abs(solve([reader], {})[0])
    for name, f0, R in variants:
        row = []
        for k12 in (0.05, 0.10, 0.20, 0.30, 0.40):
            I = solve([reader, loop(2.9e-6, f0, R)], {(0, 1): k12})
            row.append("%6.0f%%" % (100 * abs(I[0]) / free))
        print("%-36s %s" % (name, "  ".join(row)))
    print("   for comparison, the ISO card alone at the same coupling:")
    row = []
    for k12 in (0.05, 0.10, 0.20, 0.30, 0.40):
        I = solve([reader, card], {(0, 1): k12}); row.append("%6.0f%%" % (100 * abs(I[0]) / free))
    print("%-36s %s" % ("ISO card (3.5 uH, 15.5 MHz, Q 12)", "  ".join(row)))
    print("\n(B) card voltage (current in the card loop) with the board between reader and card, relative to the card alone (same k13)")
    scen = [("close  (k12 0.40, k23 0.40, k13 0.15)", 0.40, 0.40, 0.15), ("medium (k12 0.20, k23 0.20, k13 0.05)", 0.20, 0.20, 0.05), ("loose  (k12 0.10, k23 0.10, k13 0.02)", 0.10, 0.10, 0.02)]
    for sname, k12, k23, k13 in scen:
        base = abs(solve([reader, card], {(0, 1): k13})[1])
        print(sname)
        for name, f0, R in variants:
            I = solve([reader, loop(2.9e-6, f0, R), card], {(0, 1): k12, (1, 2): k23, (0, 2): k13})
            print("    %-36s card %6.0f %%   reader %5.0f %%" % (name, 100 * abs(I[2]) / base, 100 * abs(I[0]) / free))
    print("\n(C) power taken by the board, relative to the power the free reader antenna takes from the source (k12 = 0.2, reader without card)")
    for name, f0, R in variants:
        Lb = loop(2.9e-6, f0, R); I = solve([reader, Lb], {(0, 1): 0.2})
        print("    %-36s board %5.1f %% (the card in the same place would take %.1f %%)" % (name, 100 * abs(I[1]) ** 2 * R / (abs(free) ** 2 * reader[2]),
              100 * abs(solve([reader, card], {(0, 1): 0.2})[1]) ** 2 * card[2] / (abs(free) ** 2 * reader[2])))


if __name__ == "__main__":
    run()
