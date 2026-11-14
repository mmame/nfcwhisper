#!/usr/bin/env python3
"""Placement optimiser for the RFIdSniffer PCB (simulated annealing).
Input : pcb5.json (dump of the PCB: [des, x, y, rot, [[pad, dx, dy, net], ...]], units mil, rotation as in EasyEDA)
Output: placement.json {des: [x, y, rot]}
Rules: decoupling caps at the pins of their IC, ADC<->FPGA and FPGA<->RP2040 SPI short, USB D+/D- short and at the RP2040,
antenna/analog chain next to the coil feed (AE1/AE2), nothing inside the coil zone.
Usage: place_opt.py <in.json> <out.json> [board_right_x] [seed] [iterations]"""
import json, math, random, sys, re

src, dst = sys.argv[1], sys.argv[2]
BR = float(sys.argv[3]) if len(sys.argv) > 3 else 6740.0       # right board edge
SEED = int(sys.argv[4]) if len(sys.argv) > 4 else 1
ITER = int(sys.argv[5]) if len(sys.argv) > 5 else 400000
BT, BB = 2126.0, 0.0                                          # board height (y 0..2126)
EDGE = 45.0                                                   # keep-out from the board edge for body rectangles
COIL_X = 3510.0                                               # parts must stay right of this x (coil copper ends at 3465)
GAP = 10.0
OVP = 0.3

data = json.load(open(src))
random.seed(SEED)


def rot(x, y, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return x * c - y * s, x * s + y * c


class P:
    pass


parts = {}
for des, x, y, r, pads in data:
    p = P()
    p.des, p.x, p.y, p.rot = des, x, y, round(r / 90.0) % 4 * 90
    p.lpads = []                                                # local pad coordinates at rotation 0
    for num, dx, dy, net in pads:
        lx, ly = rot(dx, dy, -r)
        p.lpads.append((num, lx, ly, net))
    xs = [q[1] for q in p.lpads]; ys = [q[2] for q in p.lpads]
    big = len(p.lpads) > 6
    m = 38.0 if big else 24.0
    if len(p.lpads) == 1: m = 30.0
    p.hx0 = (max(xs) - min(xs)) / 2 + m; p.hy0 = (max(ys) - min(ys)) / 2 + m
    p.cx0 = (max(xs) + min(xs)) / 2; p.cy0 = (max(ys) + min(ys)) / 2
    p.fixed = False
    parts[des] = p

# fixed parts
for d in ("AE1", "AE2"): parts[d].fixed = True
usb = parts["USB1"]; usb.rot = 90; usb.fixed_x = BR - 142.0

IC = {"U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8", "U9", "U10", "USB1", "Y1", "X1"}
owner = {}
for c in "C9 C10 C11 C12 C13 C14 C15 C16 C17 C18 C19 C20 C21".split(): owner[c] = "U3"
for c in "C22 C23 C24 C25 C26 C28 C63 C64 C65 C66 C67 C68 C69 C70 C71 C72".split(): owner[c] = "U5"
owner.update({"C27": "Y1", "C31": "U6", "C32": "U6", "C33": "U6", "C34": "U6", "C35": "U6", "C36": "U6", "C37": "U6", "C38": "U6", "C39": "U6",
              "C42": "U7", "C41": "U7", "C47": "U9", "C49": "U8", "C2": "U1", "C5": "U1", "C1": "U1", "C4": "U1", "C3": "U2", "C6": "U2",
              "C60": "U10", "C61": "U10", "C7": "X1", "C8": "X1", "R16": "U7", "R17": "U7", "C40": "U7"})
# nets and weights
nets = {}
for p in parts.values():
    for i, (num, lx, ly, net) in enumerate(p.lpads):
        if net: nets.setdefault(net, []).append((p.des, i))
RAIL = {"+3V3", "+1V2", "+1V2_F", "+1V1", "+2V5", "VBUS", "VBUS_RAW", "F1_OUT"}
W = {}
for n in nets:
    w = 1.0
    if n == "GND": w = 0.0
    elif n in RAIL: w = 0.05
    elif re.match(r"ADC_(D\d|OTR|CLK)", n): w = 5.0
    elif n.startswith("FPGA_") and n.split("_")[1] in ("SCK", "CS", "MOSI", "MISO", "IRQ"): w = 5.0
    elif n in ("USB_DP", "USB_DM", "RP_DP", "RP_DM"): w = 8.0
    elif n in ("XIN", "XOUT", "XTAL_B", "CLK_13M56", "OSC_OUT", "FIELD_CLK"): w = 4.0
    elif n in ("ANT_P", "FIELD_IN", "FIELD_CMP", "DET_A", "DET_OUT", "OPA_INP", "OPA_INN", "OPA_OUT", "VMID", "ADC_AIN", "VMID_D",
               "ADC_VREF", "ADC_REFTF", "ADC_REFBF"): w = 3.0
    W[n] = w
netl = [(n, v) for n, v in nets.items() if len(v) > 1 and W[n] > 0]
part_nets = {}
for n, v in netl:
    for d, i in v: part_nets.setdefault(d, set()).add(n)

# decap terms: cap rail pad -> nearest pin of the owner on the same net
decap = []
for c, o in owner.items():
    cp = parts[c]
    for i, (num, lx, ly, net) in enumerate(cp.lpads):
        if net and net != "GND":
            tgt = [j for j, q in enumerate(parts[o].lpads) if q[3] == net]
            if tgt: decap.append((c, i, o, tgt))
part_decap = {}
for k, t in enumerate(decap):
    part_decap.setdefault(t[0], []).append(k); part_decap.setdefault(t[2], []).append(k)


def pad_xy(p, i):
    num, lx, ly, net = p.lpads[i]
    rx, ry = rot(lx, ly, p.rot)
    return p.x + rx, p.y + ry


def rect(p):
    cx, cy = rot(p.cx0, p.cy0, p.rot)
    if p.rot % 180: hx, hy = p.hy0, p.hx0
    else: hx, hy = p.hx0, p.hy0
    return p.x + cx - hx, p.y + cy - hy, p.x + cx + hx, p.y + cy + hy


def net_cost(n):
    xs = []; ys = []
    for d, i in nets[n]:
        x, y = pad_xy(parts[d], i); xs.append(x); ys.append(y)
    return W[n] * ((max(xs) - min(xs)) + 1.3 * (max(ys) - min(ys)))


def decap_cost(k):
    c, i, o, tgt = decap[k]
    x, y = pad_xy(parts[c], i)
    return 10.0 * min(abs(x - pad_xy(parts[o], j)[0]) + abs(y - pad_xy(parts[o], j)[1]) for j in tgt)


def ovl(a, b):
    ax0, ay0, ax1, ay1 = a; bx0, by0, bx1, by1 = b
    dx = min(ax1, bx1) - max(ax0, bx0) + GAP; dy = min(ay1, by1) - max(ay0, by0) + GAP
    return dx * dy if dx > 0 and dy > 0 else 0.0


def edge_cost(p):
    x0, y0, x1, y1 = rect(p); c = 0.0
    c += max(0, COIL_X - x0) * 30 + max(0, x1 - (BR - EDGE)) * 30 + max(0, BB + EDGE - y0) * 30 + max(0, y1 - (BT - EDGE)) * 30
    if p.des in ("SW2", "D2"):                                  # reachable / visible: close to an edge
        c += 0.4 * min(y0 - BB, BT - y1, BR - x1)
    return c


names = list(parts)
rects = {d: rect(parts[d]) for d in names}


def local_cost(d):
    p = parts[d]; c = edge_cost(p)
    r = rects[d]
    for e in names:
        if e != d: c += OVP * ovl(r, rects[e])
    for n in part_nets.get(d, ()): c += net_cost(n)
    for k in part_decap.get(d, ()): c += decap_cost(k)
    return c


# initial floorplan: spread by function. analog chain at the left (next to AE1), power at the right-bottom, MCU right
init = {"U8": (3800, 1000), "U7": (4200, 1000), "U6": (4750, 900), "U5": (4900, 1000), "U3": (5800, 1500), "USB1": (usb.fixed_x, 1000)}
for d in names:
    p = parts[d]
    if d in ("AE1", "AE2"): continue
    if d in init: p.x, p.y = init[d]
    else:
        p.x = random.uniform(COIL_X + 60, BR - 100); p.y = random.uniform(100, BT - 100)
    if d == "USB1": p.x = usb.fixed_x
rects = {d: rect(parts[d]) for d in names}
for d in names: p = parts[d]; rects[d] = rect(p)

free = [d for d in names if not parts[d].fixed]
T0, T1 = 400.0, 2.0
cur = None
OVP = 0.05
for it in range(ITER):
    T = T0 * (T1 / T0) ** (it / ITER)
    OVP = 0.05 + 3.0 * (it / ITER) ** 2
    d = random.choice(free); p = parts[d]
    old = (p.x, p.y, p.rot); oldr = rects[d]
    before = local_cost(d)
    big = d in ("U5", "U3", "U6", "USB1")
    r = random.random()
    if r < 0.12: p.rot = (p.rot + random.choice((90, 180, 270))) % 360
    elif r < 0.17 and d != "USB1":
        e = random.choice(free)
        if e == d or e == "USB1": continue
        q = parts[e]; oq = (q.x, q.y, q.rot); oqr = rects[e]
        b2 = before + local_cost(e)
        p.x, p.y, q.x, q.y = q.x, q.y, p.x, p.y
        rects[d] = rect(p); rects[e] = rect(q)
        after = local_cost(d) + local_cost(e)
        if after - b2 > 0 and random.random() > math.exp(-(after - b2) / T):
            p.x, p.y, p.rot = old; q.x, q.y, q.rot = oq; rects[d] = oldr; rects[e] = oqr
        continue
    else:
        s = (T / T0) ** 0.6 * (500 if not big else 150) + 3
        p.x += random.gauss(0, s)
        if d != "USB1": p.y += random.gauss(0, s)
        else: p.y += random.gauss(0, s)
    if d == "USB1": p.x = usb.fixed_x
    rects[d] = rect(p)
    after = local_cost(d)
    if after - before > 0 and random.random() > math.exp(-(after - before) / T):
        p.x, p.y, p.rot = old; rects[d] = oldr


# legalisation: move still overlapping parts to the best nearby overlap-free spot
OVP = 8.0
for rnd in range(12):
    bad = [d for d in free if any(ovl(rects[d], rects[e]) > 0 for e in names if e != d)]
    if not bad: break
    for d in bad:
        p = parts[d]; best = (local_cost(d), p.x, p.y, p.rot); ox, oy, orot = p.x, p.y, p.rot
        for rr in (0, 90, 180, 270):
            for dx in range(-300, 301, 20):
                for dy in range(-300, 301, 20):
                    p.x, p.y, p.rot = ox + dx, oy + dy, rr
                    if d == "USB1": p.x = usb.fixed_x
                    rects[d] = rect(p); c = local_cost(d)
                    if c < best[0]: best = (c, p.x, p.y, p.rot)
        p.x, p.y, p.rot = best[1], best[2], best[3]; rects[d] = rect(p)
# report
tot_ovl = sum(ovl(rects[a], rects[b]) for i, a in enumerate(names) for b in names[i + 1:])
hp = sum(net_cost(n) for n, v in netl)
print("overlap area", round(tot_ovl), "weighted wire", round(hp), "decap", round(sum(decap_cost(k) for k in range(len(decap)))))
bad = [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if ovl(rects[a], rects[b]) > 0]
print("overlapping pairs", len(bad), bad[:12])
json.dump({d: [round(p.x, 1), round(p.y, 1), p.rot] for d, p in parts.items() if not p.fixed}, open(dst, "w"))
