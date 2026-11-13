import numpy as np
import rfsim as R, readerb as B

data = [0x05, 0x00, 0x08]
bits = B.reader_bits(data)


def trial(depth, gain, noise_v, seed=1, delay=3):
    env, lead = B.reader_envelope_B(bits, depth=depth)
    codes = R.adc_chain(env, gain=gain, noise_v=noise_v, seed=seed)
    ed = B.detect(codes)
    got = B.decode(ed)
    if got is None:
        return None, len(ed)
    L = min(len(got), len(bits))
    # allow the start of the decoded list to be the SOF
    err = sum(1 for i in range(L) if got[i] != bits[i])
    return err, len(ed)


print("reader ETU errors / edges found (expected edges = %d)" % (sum(1 for i in range(1, len(bits)) if bits[i] != bits[i-1]) + 2))
for depth in (0.03, 0.05, 0.1, 0.2):
    print(f"depth {depth:<5}: " + "  ".join(f"x{g}: {trial(depth, g, 0.001)}" for g in (1, 2, 4.3, 11)))
print("noise sweep at depth 0.1, gain x2 (noise_v): ", [(nv, trial(0.1, 2, nv)) for nv in (0.001, 0.005, 0.01, 0.02)])
