"""Write test vectors for the gateware testbench: ADC codes (hex) and the reference |I|+|Q| per 16-sample window."""
import sys
import numpy as np
import rfsim as R

out = sys.argv[1] if len(sys.argv) > 1 else "."
bits = [(0x26 >> i) & 1 for i in range(7)]
env, lp, _ = R.reader_envelope_A(bits, tail=14000)
mod, t0, t1 = R.tag_envelope_A([0x04, 0x00], len(env), lp + 1236, m=0.03)
codes = R.adc_chain(env * (1 + mod), gain=2)
n = len(codes) // 16 * 16
codes = codes[:n]
I = np.array([1] * 8 + [-1] * 8)
Q = np.roll(I, 4)
amp = [abs(int(codes[t*16:(t+1)*16] @ I)) + abs(int(codes[t*16:(t+1)*16] @ Q)) for t in range(n // 16)]
open(out + "/vec_codes.hex", "w").write("\n".join("%03x" % c for c in codes) + "\n")
open(out + "/vec_amp.hex", "w").write("\n".join("%04x" % a for a in amp) + "\n")
print(n, "samples", len(amp), "windows")

import iq_a_hw as H
ticks, thr = H.run(amp)
open(out + "/vec_tick.hex", "w").write("\n".join("%x" % t for t in ticks) + "\n")
print("threshold", thr, "ticks set", int(ticks.sum()), "of", len(ticks))

import reader_a_hw as RH
car, win = RH.run(codes)
open(out + "/vec_after.hex", "w").write("\n".join("%x" % c for c in car) + "\n")
open(out + "/vec_rwin.hex", "w").write("\n".join("%x" % c for c in win) + "\n")
print("reader pause windows", int(win.sum()), "of", len(win))

# expected SPI words of top_sniffer in mode A (7 windows per word, idle suppression, see apack.py): window j of the tag stream = reader/tag window 16 + j
import apack
words = apack.pack([1 - int(win[16 + j]) for j in range(len(ticks))], ticks)
open(out + "/vec_spi_words.hex", "w").write(chr(10).join("%04x" % w for w in words) + chr(10))
print("expected SPI words", len(words))
