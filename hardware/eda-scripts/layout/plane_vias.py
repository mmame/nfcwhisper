#!/usr/bin/env python3
"""Place a via next to every GND / +3V3 pad (to the inner planes) and connect it with a short track.
Input : obst.json (pads, lines, arcs, vias of the PCB, mil)  Output: plane_vias.json {vias:[[net,x,y]], tracks:[[net,x1,y1,x2,y2]], failed:[[des.pad,net,x,y]]}
Rules: via 0.6 mm pad (23.6 mil) / 0.3 mm hole, clearance to foreign copper 6.6 mil, stub track 7.9 mil wide."""
import json, math, sys

src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src))
R = float(sys.argv[6]) / 2 if len(sys.argv) > 6 else 11.8
CLR = float(sys.argv[4]) if len(sys.argv) > 4 else 6.6
TW = float(sys.argv[5]) if len(sys.argv) > 5 else 7.9
XMIN, XMAX, YMIN, YMAX = 3560.0, 6740.0 - 45.0, 55.0, 2126.0 - 55.0
PLANE = ("GND", "+3V3")

rects = []   # (x0,y0,x1,y1,net)
for x, y, rot, shape, layer, net, num, hole in d["pads"]:
    s = json.loads(shape)
    w, h = s[1], s[2]
    if int(round(rot)) % 180 == 90:
        w, h = h, w
    rects.append((x - w / 2, y - h / 2, x + w / 2, y + h / 2, net, "%s" % num, x, y))
segs = []    # (x1,y1,x2,y2,halfwidth,net,layer)
for net, layer, x1, y1, x2, y2, w in d["lines"] + d["arcs"]:
    segs.append((x1, y1, x2, y2, w / 2, net, layer))
vias = [(x, y, net) for net, x, y, dia, hole in d["vias"]]


def d_pt_rect(px, py, r):
    dx = max(r[0] - px, 0, px - r[2]); dy = max(r[1] - py, 0, py - r[3])
    return math.hypot(dx, dy)


def d_pt_seg(px, py, s):
    x1, y1, x2, y2 = s[:4]
    vx, vy = x2 - x1, y2 - y1
    L = vx * vx + vy * vy
    t = 0 if L == 0 else max(0, min(1, ((px - x1) * vx + (py - y1) * vy) / L))
    return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))


def d_seg_rect(a, b, r, n=12):
    best = 1e9
    for i in range(n + 1):
        t = i / n
        best = min(best, d_pt_rect(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), r))
    return best


def d_seg_seg(a, b, s, n=12):
    best = 1e9
    for i in range(n + 1):
        t = i / n
        best = min(best, d_pt_seg(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), s))
    return best


def ok_via(px, py, net, own, rects, segs, vias):
    if not (XMIN <= px <= XMAX and YMIN <= py <= YMAX):
        return False
    for r in rects:
        if r is own:
            if d_pt_rect(px, py, r) - R < 3.0:       # no via in the pad itself
                return False
            continue
        need = 0 if r[4] == net else CLR
        if d_pt_rect(px, py, r) - R < need:
            return False
    for s in segs:
        need = 0 if s[5] == net else CLR
        if d_pt_seg(px, py, s) - s[4] - R < need:
            return False
    for vx, vy, vn in vias:
        if math.hypot(px - vx, py - vy) < 26.0 or math.hypot(px - vx, py - vy) - 2 * R < (1.5 if vn == net else CLR):
            return False
    return True


def ok_stub(a, b, net, own, via, rects, segs, vias):
    for r in rects:
        if r is own:
            continue
        need = 0 if r[4] == net else CLR
        if d_seg_rect(a, b, r) - TW / 2 < need:
            return False
    for s in segs:
        need = 0 if s[5] == net else CLR
        if d_seg_seg(a, b, s) - TW / 2 - s[4] < need:
            return False
    for vx, vy, vn in vias:
        if vn != net and d_pt_seg(vx, vy, (a[0], a[1], b[0], b[1])) - R - TW / 2 < CLR:
            return False
    return True


targets = [r for r in rects if r[4] in PLANE and r[6] > 3500.0 and not (abs(r[6] - 3464.6) < 1)]
targets.sort(key=lambda r: (r[6], r[7]))
out_v, out_t, failed = [], [], []
cand = []
RAD = int(sys.argv[3]) if len(sys.argv) > 3 else 90
for dx in range(-RAD, RAD + 1, 5):
    for dy in range(-RAD, RAD + 1, 5):
        cand.append((math.hypot(dx, dy), dx, dy))
cand.sort()
for r in targets:
    cx, cy = r[6], r[7]
    done = False
    rl = [q for q in rects if q[2] > cx - RAD - 80 and q[0] < cx + RAD + 80 and q[3] > cy - RAD - 80 and q[1] < cy + RAD + 80]
    sl = [q for q in segs if max(q[0], q[2]) > cx - RAD - 80 and min(q[0], q[2]) < cx + RAD + 80 and max(q[1], q[3]) > cy - RAD - 80 and min(q[1], q[3]) < cy + RAD + 80]
    vl = [q for q in vias if abs(q[0] - cx) < RAD + 80 and abs(q[1] - cy) < RAD + 80]
    for dist, dx, dy in cand:
        if dist < 8:
            continue
        px, py = cx + dx, cy + dy
        if not ok_via(px, py, r[4], r, rl, sl, vl):
            continue
        if not ok_stub((cx, cy), (px, py), r[4], r, (px, py), rl, sl, vl):
            continue
        vias.append((px, py, r[4])); vl.append((px, py, r[4]))
        segs.append((cx, cy, px, py, TW / 2, r[4], 1))
        out_v.append([r[4], round(px, 2), round(py, 2)])
        out_t.append([r[4], round(cx, 2), round(cy, 2), round(px, 2), round(py, 2)])
        done = True
        break
    if not done:
        failed.append([r[5], r[4], round(cx, 1), round(cy, 1)])
json.dump({"vias": out_v, "tracks": out_t, "failed": failed}, open(dst, "w"))
print("targets", len(targets), "placed", len(out_v), "failed", len(failed))
print(failed[:40])
