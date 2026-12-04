# Automatic gain control (AGC) and thresholds

## Who controls what

* **Gain:** `GAIN_A` (RP2040 GPIO0) and `GAIN_B` (GPIO1) select the feedback resistor of the amplifier through the 74HC4052: index = GAIN_A | GAIN_B << 1:
  0 = x2 (power-up default, 100 k pull-downs), 1 = x1.47 (was x1, see below), 2 = x4.3, 3 = x11. The **RP2040 runs the AGC**; the FPGA does not drive these pins.
* **Why the RP2040:** the AGC needs the DC level of the detector (the carrier amplitude A). The signal path to the ADC is AC coupled, so the FPGA does not see A. The RP2040 measures it
  on GPIO29 (ADC3, RSSI = detector DC / 2 through 47 k / 47 k and 1 uF).
* **FPGA helpers (gateware version 2):** register 9 = {seq, activity}: `activity` is high while reader/tag modulation was seen in the current or the previous interval of 8192 clocks (0.6 to 1.2 ms);
  register 10 = number of ADC samples at the rails in the last complete interval (0..15, `seq` toggles when a new value is available); control bit 3 = **re-arm** (restarts the detectors, i.e. a new
  idle calibration, without clearing the FIFO).

## Algorithm (`model/agc_ref.py`, integer version in `firmware/agc/agc.c`, tables from `model/agc_tables.py`)

1. Every 20 ms: average RSSI (16 ADC samples). Skip the update while `activity` is set. Keep the gain when no field is present (RSSI code below 9).
2. Use the highest gain for which **A * gain <= T**, T = 20 V (was 12 V until 2026-12-04: on the board the card side decodes better at higher gain; with a card lying on a reader, presence answers decoded correctly 92..100 % with T = 20 V (auto gain picks x4.3) against 71..88 % at x2). Hysteresis: step down above
   110 % of T, step up below 80 % of T. Thresholds as RSSI codes (RP2040 ADC 12 bit): `agc_table.h`.
3. After a gain change: wait for the AC coupling to settle (about 100 us), then write the re-arm bit so the detectors calibrate their idle noise at the new gain, and adapt the type A pause
   thresholds (registers 5 and 6): `drop_on_reg = (30 * gain + 20) / 4`, `drop_off_reg = (15 * gain + 10) / 4` (values used in the model, to be confirmed).

**Lowest gain step (2026-12-03):** with R25 = 0 ohm the stage was x1 and oscillated (about 0.7 Vpp near 21 MHz, see `docs/design-notes.md`, board rework). R25 is now
4.7 k with 47 pF (C77) in parallel (compensated like x2: 4.7 k x 47 pF = 10 k x 22 pF), which gives **x1.47, stable** (raw capture of the idle carrier: 1 to 11 counts standard
deviation, no tone, the same as x2 and x4.3). But next to the ACR122 the card answers are then mostly lost: with a physical card, x2 decoded 12 of 12 R-APDUs in every
run, x1.47 0 of 12 in three of four runs (the reader side was perfect at both gains, the ADC did not clip). Close to a reader the RSSI is saturated, so the AGC would
always choose x1.47; `agc.c` therefore still stops at x2 (`AGC_POS_LAST`). x1.47 stays available as a manual gain (`--gain 1`) for very strong fields where the ADC clips at x2.
The table in `agc_table.h` lists all four steps, because `model/agc_tables.py` checks the full algorithm against the reference. x2 needs the 22 pF capacitor across R20
to be stable; x4.3 and x11 are stable as built.

Steady state in the model (detector diode drop assumed 0.2 V): A 0.06 to 0.8 V: x11; 1.2 to 2 V: x4.3; 3 V and above: x2; above about 8 V: x1.47 (not used by the firmware, see above). Over a sweep 0.05 -> 4 -> 0.05 V the gain
changed 5 times, never during activity, without hunting. The integer algorithm gives exactly the same decisions as the floating point reference over 4000 sweep points.

Check against the signal chain model (`model/agc_plant.py`; per carrier amplitude A and gain: tag 1 % / tag 0.3 % / reader B 10 % / reader A, 1 = decoded):
the gain chosen by the rule is, for every tested A, one of the best choices (e.g. A = 0.8 V: x11 decodes all four, x2 only reader A; A = 1.6 V: x4.3 all four, x2 misses tag 0.3 %;
A = 3 V: x2 all four). A fixed gain of x2 would lose the weak tag and the type B reader for A below about 1.6 V. In this model a higher gain never hurt (the chain clips harmlessly); the
limit T (12 V originally, now 20 V) comes from the amplifier output swing, not from the model. **Amplifier (COSINE COS2353SR, datasheet read 2026-11-14):** unity-gain bandwidth 50 MHz (G = +1), slew rate 38 V/us, settling 0.1 % in 50 ns (2 V step), rail-to-rail input and output,
2.5 mA per package, 8 nV/rtHz at 1 kHz, supply 2.5 to 5.5 V. With a first-order estimate (closed-loop bandwidth = GBW / noise gain):

| gain | bandwidth | 847.5 kHz | 3rd harmonic (2.5 MHz) |
|---|---|---|---|
| x1 | 50 MHz | 0 dB, 1 deg | 0 dB |
| x2 | 25 MHz | 0 dB, 2 deg | -0.04 dB |
| x4.3 | 11.6 MHz | -0.02 dB, 4 deg | -0.2 dB |
| x11 | 4.5 MHz | -0.15 dB, 11 deg | -1.2 dB |

So the bandwidth does **not** limit the gain: the subcarrier passes at x11 with 0.15 dB loss. A +-1.5 V sine at 847.5 kHz needs 8 V/us, the slew rate is 38 V/us. The 13.56 MHz ripple of the
detector (about 7 % of A with the 1 us time constant) is attenuated by only about a factor of 3 at x11 (4.5 MHz bandwidth): at A = 1 V that is about 0.25 V p-p at the output, harmless for
the ADC but it adds to the headroom budget (it argues against a much higher T). The output noise of the amplifier at x11 (about 0.2 mV rms in the bandwidth) is below
the 1 mV assumed in the model. **Still not verified:** the overload recovery after the 100 % pauses (the datasheet gives no value; saturation of a rail-to-rail amplifier usually recovers within
about a microsecond, this has to be measured), the real detector DC (diode drop, loading) and the ADC reference of the RSSI input.

## Which thresholds can be set?

| Block | Threshold | How | Register |
|---|---|---|---|
| Type A reader (pause detector) | pause on / off relative to the idle baseline | registers, x4 -> 10 bit codes; baseline is measured automatically over 256 idle samples | 5 (default 32 = 128 codes), 6 (default 16 = 64 codes) |
| Type A tag (subcarrier, I/Q) | idle calibration (mean + 2 x (max - mean)) + margin | automatic plus margin register | 1 (default 4) |
| Type B reader (edge detector) | noise from the first 256 idle samples, then half of the first edge | **automatic only**, margin 8 fixed in the gateware | - |
| Type B tag (BPSK) | SOF threshold = (|reference|^2 << s) / 16 from the burst; 56-window hold-off after reader edges | **fixed in the gateware** | - |
| FIFO interrupt | level in words | register | 7 (default 32) |
| AGC | T, hysteresis, floor | firmware tables (`agc_table.h`) | - |

If wanted, the type B margin and the hold-off length can be turned into registers (a few LUTs each); the gateware is nearly full (81 % of the LUTs, see `gateware/README.md`).
