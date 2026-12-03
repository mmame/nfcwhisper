#!/usr/bin/env python3
"""Prepare the EasyEDA DSN export for Freerouting.
GND and +3V3 are left out of the network (they go to the inner planes), inner layers are planes (no routing),
the coil zone is blocked with wide fixed wires (the native Freerouting build crashes on keepout areas).
Usage: dsn_prepare.py <in.dsn> <out.dsn>"""
import re, sys

t = open(sys.argv[1], encoding="utf-8").read()


def drop_block(t, start_pat):
    m = re.search(start_pat, t)
    if not m:
        return t, False
    i = m.start(); d = 0; j = i
    while True:
        c = t[j]
        if c == "(":
            d += 1
        elif c == ")":
            d -= 1
            if d == 0:
                break
        j += 1
    k = j + 1
    while k < len(t) and t[k] in " \t\r\n":
        k += 1
    return t[:i] + t[k:], True


for net in ("GND", "+3V3"):
    n = re.escape(net)
    t, ok1 = drop_block(t, r"\(net " + n + r"\n")
    t, ok2 = drop_block(t, r"\(class " + n + r" '")
    print("dropped", net, ok1, ok2)
t = t.replace("(net GND)", "(net )")
t = t.replace("(layer Inner1\n      (type signal)", "(layer Inner1\n      (type power)")
t = t.replace("(layer Inner2\n      (type signal)", "(layer Inner2\n      (type power)")
w = ""
for layer in ("TopLayer", "BottomLayer"):
    for y in (260, 660, 1060, 1460, 1860):
        w += "    (wire(path %s 400 270 %d 3225 %d )\n      (net )\n      (type protect)\n    )\n" % (layer, y, y)
i = t.rfind("  )\n)")
t = t[:i] + w + t[i:]
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(t)
print("written", len(t), "bytes;", t.count("(net "), "net entries")
