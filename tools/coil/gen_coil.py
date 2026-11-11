"""Generate the 4-turn rectangular PCB coil (ID-1 card size) and print L / Rdc.
Output: coil2.json (lines + arcs for EasyEDA, mm). Requires coil.py (Neumann integral) next to it.
Spiral: starts mid right edge, 4 turns inward, ends on the same side (feed pair close together)."""
import json, math
src = open('coil.py', encoding='utf-8').read().split("for (W,H) in")[0]
ns = {}; exec(src, ns); inductance, length = ns['inductance'], ns['length']
xr, xl, yt, yb, ym = 83.3, 2.3, 52.0, 2.0, 27.0
p = 0.9; N = 4; w = 0.5          # pitch = width 0.5 + gap 0.4
bp = [(xr, ym), (xr, yt), (xl, yt), (xl, yb)]
xl_k, yt_k, yb_k = xl, yt, yb
for turn in range(1, N + 1):
    xr_k = xr - turn * p
    bp.append((xr_k, yb_k))
    if turn == N:
        bp.append((xr_k, ym)); break
    yt_k = yt - turn * p; bp.append((xr_k, yt_k))
    xl_k = xl + turn * p; bp.append((xl_k, yt_k))
    yb_k = yb + turn * p; bp.append((xl_k, yb_k))
bp = [(round(a, 3), round(b, 3)) for a, b in bp]
segs = [(*bp[i], *bp[i + 1]) for i in range(len(bp) - 1)]
L = inductance(segs, w); ln = length(segs)
print(f"L = {L*1e6:.2f} uH, length = {ln:.0f} mm, Rdc = {1.72e-8*ln*1e-3/(w*1e-3*35e-6):.2f} ohm")
R0, Rmin = 4.0, 1.0
def unit(a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]; d = math.hypot(dx, dy); return dx/d, dy/d
lines, arcs, cur = [], [], bp[0]
for j in range(1, len(bp) - 1):
    P = bp[j]; ix = min(P[0]-xl, xr-P[0]); iy = min(P[1]-yb, yt-P[1])
    r = max(Rmin, R0 - (ix+iy)/2)
    din, dout = unit(bp[j-1], P), unit(P, bp[j+1])
    r = min(r, math.hypot(P[0]-bp[j-1][0], P[1]-bp[j-1][1])/2, math.hypot(bp[j+1][0]-P[0], bp[j+1][1]-P[1])/2)
    t_in = (P[0]-din[0]*r, P[1]-din[1]*r); t_out = (P[0]+dout[0]*r, P[1]+dout[1]*r)
    lines.append((*cur, *t_in)); cross = din[0]*dout[1]-din[1]*dout[0]
    arcs.append((*t_in, *t_out, 90 if cross > 0 else -90, round(r, 2))); cur = t_out
lines.append((*cur, *bp[-1]))
json.dump({"lines": lines, "arcs": arcs, "end": bp[-1], "start": bp[0]}, open('coil2.json', 'w'))
