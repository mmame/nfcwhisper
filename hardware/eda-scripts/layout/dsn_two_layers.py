#!/usr/bin/env python3
"""Reduce a Specctra DSN to the two outer layers (inner layers stay reserved for the planes).
Usage: dsn_two_layers.py <in.dsn> <out.dsn>"""
import re, sys

t = open(sys.argv[1], encoding="utf-8").read()
# layer definitions in (structure)
for name in ("Inner1", "Inner2"):
    t = re.sub(r"    \(layer %s\n      \(type \w+\)\n    \)\n" % name, "", t)
    # padstack shapes on that layer (one line each)
    t = re.sub(r"^\s*\(shape\((?:circle|polygon|path|rect) %s [^\n]*\n" % name, "", t, flags=re.M)
    # plane definitions or layer lists
    t = t.replace(" %s" % name, "")
    t = t.replace("(use_layer TopLayer BottomLayer)", "(use_layer TopLayer BottomLayer)")
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(t)
print("Inner left:", t.count("Inner"), " layers:", re.findall(r"\(layer (\w+)", t)[:6])
