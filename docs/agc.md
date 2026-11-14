# Automatic gain control (AGC) and thresholds

## Who controls what

* **Gain:** `GAIN_A` (RP2040 GPIO0) and `GAIN_B` (GPIO1) select the feedback resistor of the amplifier through the 74HC4052: index = GAIN_A | GAIN_B << 1:
  0 = x2 (power-up default, 100 k pull-downs), 1 = x1, 2 = x4.3, 3 = x11. The **RP2040 runs the AGC**; the FPGA does not drive these pins.
* **Why the RP2040:** the AGC needs the DC level of the detector (the carrier amplitude A). The signal path to the ADC is AC coupled, so the FPGA does not see A. The RP2040 measures it
  on GPIO29 (ADC3, RSSI = detector DC / 2 through 47 k / 47 k and 1 uF).
* **FPGA helpers (gateware version 2):** register 9 = {seq, activity}: `activity` is high while reader/tag modulation was seen in the current or the previous interval of 8192 clocks (0.6 to 1.2 ms);
  register 10 = number of ADC samples at the rails in the last complete interval (0..15, `seq` toggles when a new value is available); control bit 3 = **re-arm** (restarts the detectors, i.e. a new
  idle calibration, without clearing the FIFO).

## Algorithm (`model/agc_ref.py`, integer version in `firmware/agc/agc.c`, tables from `model/agc_tables.py`)

1. Every 20 ms: average RSSI (16 ADC samples). Skip the update while `activity` is set. Keep the gain when no field is present (RSSI code below 9).
2. Use the highest gain for which **A * gain <= T**, T = 12 V (a 10 % ASK step or a 10 % load modulation then stays within about +-1.5 V at the amplifier output). Hysteresis: step down above
   110 % of T, step up below 80 % of T. Thresholds as RSSI codes (RP2040 ADC 12 bit): `agc_table.h`.
3. After a gain change: wait for the AC coupling to settle (about 100 us), then write the re-arm bit so the detectors calibrate their idle noise at the new gain, and adapt the type A pause
   thresholds (registers 5 and 6): `drop_on_reg = (30 * gain + 20) / 4`, `drop_off_reg = (15 * gain + 10) / 4` (values used in the model, to be confirmed).

Steady state in the model (detector diode drop assumed 0.2 V): A 0.06 to 0.8 V: x11; 1.2 to 2 V: x4.3; 3 V and above: x2; above about 12 V: x1. Over a sweep 0.05 -> 4 -> 0.05 V the gain
changed 5 times, never during activity, without hunting. The integer algorithm gives exactly the same decisions as the floating point reference over 4000 sweep points.

Check against the signal chain model (`model/agc_plant.py`; per carrier amplitude A and gain: tag 1 % / tag 0.3 % / reader B 10 % / reader A, 1 = decoded):
the gain chosen by the rule is, for every tested A, one of the best choices (e.g. A = 0.8 V: x11 decodes all four, x2 only reader A; A = 1.6 V: x4.3 all four, x2 misses tag 0.3 %;
A = 3 V: x2 all four). A fixed gain of x2 would lose the weak tag and the type B reader for A below about 1.6 V. In this model a higher gain never hurt (the chain clips harmlessly); the
limit T = 12 V comes from the amplifier output swing, not from the model. **Not verified:** the amplifier bandwidth at x11 (closed-loop bandwidth = gain-bandwidth product / 11, the COS2353
datasheet was not read; it may attenuate the 847.5 kHz subcarrier), saturation recovery after the 100 % pauses, the real detector DC (diode drop, loading), and the ADC reference of the RSSI input.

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
