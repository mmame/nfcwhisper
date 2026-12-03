# Gateware / firmware plan and hardware fit check

> **Historical document** (design phase, before the hardware existed): kept for the reasoning. The current state is in the main `README.md`, `gateware/README.md` and `docs/firmware-architecture.md`.

Scope: **passive sniffing only** of ISO/IEC 14443 type A and B (card <-> reader eavesdropping, no field, no modulation, no
simulation). This document compares what the Proxmark3 does for this with what this board provides, and derives the
gateware/firmware work and a few hardware questions.

Verification note: the Proxmark3 facts below come from reading `RfidResearchGroup/proxmark3` (master) through two
research runs. Verbatim-read files are marked "V", model summaries or inferences "I". Not read: `fpgaloader.c/h` (HTTP 404),
so the ADC mux definitions, the DMA buffer size and the SSC word size are unverified.

## 1. What the Proxmark3 does

### Type A (`FPGA_HF_ISO14443A_SNIFFER`, `hi_iso14443a.v` V)

* ADC: 8 bit, **13.56 MS/s** (`adc_clk = ck_1356meg`), all logic on the negative clock edge. Path selected by the ARM:
  `ADC_MUXSEL_HIPKD` (peak-detected HF envelope, I; the definition itself was not read).
* Reader -> card (Miller, 100 % ASK): hysteresis on the envelope, `>= 16` sets, `< 8` clears (absolute codes). Loss-of-field
  timeout: 4096 samples (~302 us) with `adc_d < 192`.
* Card -> reader (847.5 kHz subcarrier, OOK/Manchester): derivative filter, taps `[2,1,0,-1,-2]`, 16-clock window (one
  subcarrier period), max/min tracking; bit = 1 if `max > T and min < -T` (`T` default 20, programmable 6 bit).
* `deep_modulation` (8 consecutive zero samples) gates the tag channel and enables a phase correction to the reader's edges.
* Output: **one byte per 64 clocks** = 211.875 kB/s: bits [7:4] = 4 reader samples, [3:0] = 4 tag samples (one sample
  per 16 clocks = 1/8 bit). `ssp_clk` = 1.695 MHz, `ssp_frame` = 211.875 kHz.
* ARM does the actual Miller and Manchester decoding, parity extraction, timestamps, triggers (V). Parity/CRC are not validated.
* Estimated logic (my estimate, not synthesised): ~116 flip-flops, ~150..200 LUT4 for the sniffer core.

### Type B (`FPGA_HF_READER` + `SNIFF_IQ`, `hi_reader.v`, `SniffIso14443b` V)

* Same ADC path and clock. The FPGA correlates the 8-bit samples with 847.5 kHz **I and Q square waves** over a 64-sample window
  (4 subcarrier periods); balanced +/-, so a constant DC offset cancels.
* Output per 64 clocks: 16 bit = I byte (7-bit signed I, reader bit in the LSB) + Q byte (same) = 424 kB/s.
* Reader ASK bit (10 % modulation): `after_hysteresis` becomes 1 only at `adc_d == 0xFF` and 0 only at `adc_d == 0x00`, with a
  4095-clock forced-1 fallback. The code comment says the rail-to-rail thresholds must be kept (reported by the research run):
  the analog front end has to drive the 10 % dip to full scale, otherwise reader bits stick at 1.
* ARM: polls the DMA, decodes the BPSK phase against a reference summed over the first <10 samples (no continuous phase
  tracking seen), SOF/EOF detection, 1 ETU = 128 ADC clocks.
* Known state in the upstream project: header says "Current timing issues with ISO14443-B implementation"; issues #755/#801:
  `hf 14b sniff` "needs more love", "14B commands are kind of unstable", fixed later for one case. Newer state not checked.

## 2. Fit against this board

| Topic | Proxmark3 | This board | Verdict |
|---|---|---|---|
| Analog path | peak-detected envelope (diode + RC, gain 2 around VMID) | same topology, values copied (22 pF, 100 pF, 10 k) | fits in principle; values not validated |
| ADC | 8 bit, 13.56 MS/s | 10 bit, 13.56 MS/s from the FPGA (MS9280 max 35 MS/s) | fits, 2 extra bits |
| Absolute thresholds (16/8/192, 0x00/0xFF) | tuned to their analog levels | different gain/offset, ADC range only VMID +/- 0.5 V (mid-scale mode) | **cannot be copied**, needs own, programmable thresholds |
| FPGA clock | 13.56 MHz crystal oscillator (V: ADC clock is `ck_1356meg`) | 13.56 MHz oscillator C295517 | same limitation (see 3.1) |
| FPGA -> MCU | SSC push stream (FPGA drives clock + frame), 211..424 kB/s | SPI (RP2040 master, IRQ) | fits; wiring also allows push mode (see 4.2) |
| MCU load | ARM does Miller/Manchester/BPSK decoding | RP2040 (133 MHz, 264 kB RAM) | fits (the ARM7 is slower) |
| FPGA size | Spartan-II XC2S30 | GW1NZ-LV1 | resource count of GW1NZ-LV1 **not verified** (DS841 not read); the A+B logic estimate is well below typical small-FPGA sizes but unconfirmed |
| Data rate to host | decoded frames over USB | USB full speed | fits if frames, not raw samples, go to the host |

## 3. Risks and proposed hardware changes

3.1 **Free-running clock vs. reader carrier.** Both PM3 sniff modes sample with their own 13.56 MHz and use fixed-phase
subcarrier references (I/Q square waves, Miller/Manchester tick grid). A crystal oscillator differs from the reader carrier by
tens of ppm; over a long B frame that is several radians of drift on the 847.5 kHz subcarrier (my estimate for 100 ppm over
5 ms: ~2.7 rad). This is a plausible contributor to the unstable 14B sniffing reported upstream. Option: derive the sample
clock from the received carrier (AC-coupled, squared) with the GW1NZ PLL (pin 33 `GCLKT_2/RPLL_T_in` is free). That would be
a small hardware addition (coupling cap + bias + a comparator or the FPGA input itself).
3.2 **Dynamic range / gain.** The gain stage is fixed (x2). Sniff distance changes the envelope by orders of magnitude and the
10 % ASK of type B needs the dip resolved. Options: programmable gain (analog switch or digital pot), digital baseline/peak
tracking in the FPGA using the 10-bit range, an RSSI tap.
3.3 **RSSI tap.** The PM3 divides the detector output (10 M / 1 M and 10 M / 240 k) to ARM ADC inputs. Here RP2040 GPIO29
(ADC3) is free: a divider from `DET_OUT` would give field-strength feedback for tuning and gain control.
3.4 **Detector bandwidth.** The PM3 detector time constant is about 1.3 us (130 pF || 10 k); the 847.5 kHz period is 1.18 us.
With 100 pF the time constant is about 1.0 us. Needs simulation/measurement.

## 4. Gateware design

### 4.1 Blocks (ours, not a copy)
* `adc_if`: 10-bit capture, OTR flag, optional decimation, DC/baseline estimator.
* `threshold_unit`: programmable and/or adaptive thresholds for the reader envelope (registers via SPI).
* `a_path`: reader edge detector (Miller), tag subcarrier detector (OOK 847.5 kHz) with the same tick grid as PM3
  (16 clocks), producing per-tick bitmaps.
* `b_path`: I/Q correlator at 847.5 kHz, reader ASK bit, outputs I/Q + reader bit per half ETU.
* `fifo + spi_slave` (BRAM) and a status/config register file; IRQ when N bytes are ready.
* `timebase`: free-running counter for timestamps (and optionally PLL-based carrier lock, see 3.1).

### 4.2 FPGA <-> RP2040
Pull mode (default wiring): RP2040 is SPI master on GPIO16..19, `FPGA_IRQ` on GPIO20, FPGA keeps a FIFO.
Push mode (PM3 style): FPGA drives `FPGA_SCK` as a synchronous clock plus a frame signal; the RP2040 uses a PIO program
and DMA. The same pins allow both; direction is a gateware/firmware choice. Sustained data rates: 0.21 MB/s (A) .. 0.42 MB/s (B).

### 4.3 Programming
RP2040 loads the bitstream into the GW1NZ SRAM over JTAG (4 pins + the JTAG header for development). Programming the internal
flash needs the Gowin sequence from UG290 (TCK 1.3..30 MHz, `RECONFIG_N` must not be pulsed during programming).

## 5. RP2040 firmware

* Ingest via DMA, ring buffer, timestamps from the FPGA time base.
* Decoders: Miller (reader), Manchester/OOK (tag A), BPSK subcarrier (tag B), frame assembly, parity, optional CRC check,
  trigger conditions.
* USB device (full speed, vendor bulk or CDC): framed events with timestamps, config commands (thresholds, mode A/B,
  trigger), status (OTR, field strength).
* **Licensing (decided):** the software is licensed GPL-3.0-or-later, compatible with the Proxmark3 sources, with credits to the
  original project (`LICENSE`, `NOTICE.md`). Porting Proxmark3 decoders is therefore allowed; keep the upstream copyright header in
  each ported file and name its origin.

## 6. Verification plan (before hardware)
1. Python reference model: synthetic type A and B signals (envelope with 100 % / 10 % ASK, 847.5 kHz OOK and BPSK) plus the
   real PM3 algorithms as a baseline, then our own thresholds.
2. Verilog test benches for `a_path`, `b_path` with the model's vectors (and with oscillator offset +/-100 ppm).
3. Resource/timing report from the Gowin tools (13.56 MHz is slow; the open point is utilisation).
4. LTspice or measured data for the detector (time constant, clamp behaviour, signal levels at the ADC).

## 7. Open decisions
* Carrier-locked clock (3.1) now or later?
* Programmable gain / RSSI tap (3.2, 3.3): add to the schematic before routing?
* Licensing route (section 5).
* Whether 14B is a hard requirement or "best effort", given the upstream state.

## 8. Update (hardware changes and first model results)

* The hardware options of section 3 were put into the schematic: field-clock input (3.3 pF -> LMV7219 comparator -> `FIELD_CLK`, FPGA
  pin 33), software-selectable gain (74HC4052 selects the feedback resistor: x2 default, x1, x4.3, x11 via RP2040 GPIO0/1) and an RSSI
  tap (DET_OUT divider to RP2040 GPIO29). The switchable input attenuator was dropped (an analog switch in the RF path would see more
  than its supply range). The PCB layout still has to be updated for these parts.
* Gateware draft: `gateware-spec.md`. Python model: `model/` (see its README).
* First model result (type A, REQA from the reader and ATQA 04 00 from the tag, detector chain model, tag modulation 3 % of the
  carrier at the detector output, 1 V detector level): the reader pauses are recovered at 99.4 % of the 16-sample ticks for all gains;
  the Proxmark3-style tag detector (derivative filter, threshold 20 on 8 bit) only finds the subcarrier at the highest gain (x11:
  76 of 93 ticks, 88.8 % match), not at x1, x2 or x4.3. So the tag channel is the sensitive one and the gain range is needed.
  The assumed signal levels (3 % modulation, 1 V carrier at the detector) are guesses and must be replaced by measurements.

### 8.1 Type A tag detector: I/Q correlator vs. Proxmark3-style (`model/sweep_a.py`)

Tag-tick match in % over the tag response (ATQA, same guessed levels as above; 42 % = nothing detected):

| tag modulation m | x1 PM3/IQ | x2 | x4.3 | x11 |
|---|---|---|---|---|
| 0.3 % | 42/42 | 42/42 | 42/73 | 42/100 |
| 1 % | 42/50 | 42/99 | 42/100 | 42/100 |
| 3 % | 42/100 | 42/100 | 47/100 | 89/100 |
| 10 % | 42/100 | 89/100 | 89/96 | 89/72 |

The I/Q correlator (|I|+|Q| per 16 samples, threshold from the idle noise) finds the subcarrier about a factor 10 to 30 earlier
than the derivative filter with a fixed threshold, and needs no window sync. At 10 % modulation and x11 it degrades (probably
clipping at the ADC range; not investigated). Caveats: modelled noise only, no oscillator offset, levels guessed, the threshold is
calibrated on idle carrier only. This supports the gateware plan to use one I/Q correlator for both types (gateware-spec.md, section 2.5).

### 8.2 Type B tag path (BPSK), first model result (`model/run_b_test.py`)

Idealised case: known ETU alignment, reference phase taken from the unmodulated subcarrier burst before the SOF, one correlation
over a whole ETU (128 samples), same guessed analog levels. Bit error rate over a 7-byte frame (about 1.6 ms):

* m = 3 %, gain x4.3: 0 % errors up to 300 ppm sample-clock offset. At 1000 ppm a fixed reference gives 58 % errors, a
  decision-directed phase tracker still 0 %. (A crystal oscillator is about 10 to 50 ppm off; ISO 14443 allows +/-7 kHz = 500 ppm on
  the carrier, which matters only if the sample clock is derived from something else.)
* Sensitivity at 100 ppm: m = 0.3 % and above is error free from x4.3, m = 0.1 % needs x2..x4.3, m = 0.05 % needs x4.3..x11.
* Not covered yet: ETU/SOF synchronisation, the reader's 10 % ASK path, noise beyond the default model, 8 bit vs. 10 bit.
So a fixed reference is enough for ordinary crystal offsets; a phase tracker costs little in the gateware and gives margin.

### 8.3 Type B reader path (10 % ASK) (`model/run_b_reader.py`)

Finding: the AC coupling (tau ~ 10 us in the model, the real value follows from C and R of the stage) lets the 10-ETU low level of the SOF
(94 us) decay, so the PM3-style absolute thresholds (reader bit forced to rail-to-rail) are the wrong approach for this chain. An
**edge detector** (difference over 12 samples, threshold derived from the first edge) plus NRZ-L reconstruction decodes the
reader frame (SOF, 3 bytes, EOF) without errors for ASK depth 5 % and above at all gains (3 %: errors only at x1), noise 1 mV.
Noise (added after the gain stage in the model, so output-referred): at x2 the limit is about 5 mV rms, at x4.3 about 10 mV, at x11 40 mV
and more still works. Consequence: the gateware needs an edge-based reader decoder for type B (the PM3 form is not usable), and
the noise at the ADC input has to be measured on the real board to choose the gain. Not covered: ASK edges with ringing, tag
response overlap, real AC-coupling values.

### 8.4 Type B tag demodulator in the gateware (2026-11-14)

`tag_b_demod` implements the BPSK path of the plan (see `gateware/README.md`): reference phase from the unmodulated burst, SOF found by a dot product, one decision per ETU.
Model results (`model/run_b_tag2.py`, guessed levels, ISO-like frame with 10+2 etu SOF): 0 errors of 92 ETU at tag modulation >= 3 % for all gains, down to 1 % from x2, 0.3 % at x11 only;
robust against window alignment, up to 300 ppm sample-clock offset (1000 ppm fails: a phase tracker would be needed). Found in the combined reader+tag test: the decaying AC-coupling
transient after reader edges keeps the subcarrier detector high for tens of windows and caused false locks; a 56-window hold-off after each reader edge fixes this (the ISO minimum guard
time TR0 is about 57 windows). Firmware consequences: the FPGA delivers raw ETU decisions starting at the SOF (10 zeros, 2 ones, then start/data/stop bits); the RP2040 does byte
framing, parity/CRC and the time stamps from sync words. Resource use in the AGM AGRV2KL48 flow: 1529 of 2112 LUTs for everything so far.

### 8.5 Receive-chain comparison at RF level (2026-11-14, `model/directrf.py`, `model/directrf_seeds.py`)

Question: what would direct sampling (undersampling) or a fast comparator (TLV3501) give compared with the diode detector? Same RF signal for all chains: carrier 0.45 V peak,
type B tag frame (7 bytes, BPSK) with peak-to-peak load modulation m, noise limited to 3 MHz around 13.56 MHz (CNR given in 2 MHz), carrier 30 ppm off the sample clock, the same decoder
behind each chain (`tagb2.demod_hw`). Chains: (1) peak detector -> 13.56 MS/s -> AC coupling -> gain (best of x2/x4.3/x11) -> 10 bit ADC; (2) direct sampling at 19.7 MS/s
(carrier folds to 6.16 MHz), N bit ADC, aperture jitter, digital I/Q mixing at the exact carrier frequency, 1.3 MHz low pass; (3) 1-bit comparator at 108/217 MS/s with a white uniform dither
threshold (best case), coherent integration per carrier period.

Result (frames without any bit error; 5 seeds at CNR 80 dB, single runs at 70/90 dB agree):

| m (peak-to-peak) | detector chain | direct 10 bit | direct 12 bit, 1 ps | 12 bit, 10 ps | 12 bit, 50 ps | 1-bit comparator |
|---|---|---|---|---|---|---|
| 1 % | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | fails |
| 0.3 % | 0/5 | 5/5 | 5/5 | 5/5 | 5/5 | fails |
| 0.1 % | 0/5 | 0/5 | 2/5 | 2/5 | 0/5 | fails |

* Direct sampling needs about 3 times less modulation depth (about 10 dB) than the detector chain; 10 bit is enough at 0.3 %; jitter up to 50 ps did not matter at 0.3 % in this model
  (the earlier estimate of at most 10 ps came from a full-band SNR formula and was too pessimistic for a band-limited decoder).
* The 1-bit comparator fails even at 10 % modulation with ideal dither: not usable as a receiver. A comparator (TLV3501: 4.5 ns, offset 1 mV typical, hysteresis 6 mV typical) remains useful
  as a carrier squarer for a carrier-locked clock.
* Not modelled: strong interferers, finite analog band-pass, real carrier tracking (the NCO uses the exact carrier frequency), ADC input bandwidth, reader-side signals, clipping,
  analog front-end noise beyond the CNR assumption. The detector chain was only tried with three fixed gains and the present time constants (no tuning), so its limit may move.

### 8.6 Cheap direct sampling without DSP (2026-11-14, `model/directrf_cheap.py`, `chain4` in `model/directrf.py`)

Variant for the present hardware family: ADC clock 18.08 MHz = 4/3 fc (from the one PLL of an AGRV2K, or a special oscillator), the carrier folds to fs/4, so the mixer is
(1,0,-1,0)/(0,1,0,-1) (additions only), the sum of 4 samples (3 carrier periods) gives I/Q at 4.52 MS/s, magnitude exact or max + min/2 or |I|+|Q|; the same decoder follows.
Frames decoded without any bit error (5 seeds, CNR 80 dB):

| m | 10 bit ADC | 12 bit | 14 bit |
|---|---|---|---|
| 1 % | 5/5 (exact or max+min/2 magnitude; |I|+|Q| fails) | 5/5 | 5/5 |
| 0.3 % | 0/5 | 5/5 | 5/5 |
| 0.1 % | 0/5 | 0/5 | 0/5 |

* With a 10 bit ADC (MS9280) this variant is no better than the diode detector chain (both stop at about 1 %); the quantisation noise of the 10 bit ADC with the carrier near full scale
  dominates (idle noise 2.0 codes against 0.4 for 14 bit). With 12 bit it reaches 0.3 %, the same as the ideal direct chain with the long FIR.
* Jitter of the PLL clock (20 to 100 ps) and a small FIR on I/Q (7 to 15 taps, 6 bit coefficients) change little. Interpolation to the 13.56 MS/s grid is a modelling shortcut (an ideal FFT resampling gives
  the same result); the real decoder would work at 4.52 MS/s with a different window length (the subcarrier period is 5.33 samples, not an integer).
* Conclusion of 8.5 and 8.6: the gain of direct sampling comes from the ADC resolution (12 bit) and the narrow digital filter, not from the FPGA; an XC6SLX9 is not needed for it.
  Whether about 10 dB of sensitivity matters depends on the real signal levels, which are unknown until the board is measured.

### 8.7 Does oversampling help a 10 bit ADC? (2026-11-14, `model/directrf_os.py`)

MS9280 (10 bit, up to 35 MS/s): direct sampling at different rates fs, analytic carrier (no interpolation error), aperture jitter 20 ps, exact carrier for the I/Q mixer, 61-tap low pass
(scaled with fs so that it spans the same time), same decoder. Frames without error out of 5 (CNR 80 dB, m = 0.3 %):

| 10 bit, fs (MS/s) | 18.08 | 19.7 | 24 | 30 | 33 | 34.7 |
|---|---|---|---|---|---|---|
| frames | 0/5 | 0/5 | 0/5 | 1/5 | 2/5 | 2/5 |

12 bit at 33 MS/s: 4/5; at m = 0.1 % nothing decodes. A square-wave mixer with integrate-and-dump (additions only) fails at 10 bit for both rates tried (0/5).

* Oversampling from 19.7 to 35 MS/s gains only a little (theory: about 3 dB per octave, here 0.8 octave), it does not reach the 12 bit result and needs longer filters; the signal band is
  already oversampled about 10 times at 19.7 MS/s, so the remaining gain is small.
* The earlier result of section 8.5 (10 bit direct chain 5/5 at 0.3 %) was probably helped by the sampling rate being an exact rational multiple of the carrier (fs = 16/11 fc, the quantisation
  error is then periodic and its spurs fall outside the passband) and by the exact sample grid; it is not robust, treat the 10 bit result at 0.3 % as marginal.
* The result depends on details (filter length and shape, spur placement, dither): an analog dither or a better ADC is the safer way than more samples per second.

### 8.8 Sample-clock offset: differential detection (2026-11-14)

An external input suggested measuring the reader carrier against a local clock (TLV3501 comparator plus NCO/Costas loop) to remove the clock drift of type B. The premise of 1000 ppm crystal drift was an
exaggeration (our stress test, a crystal oscillator is typically 10 to 50 ppm, ISO 14443 allows +/-7 kHz = 500 ppm on the reader carrier), and the detector architecture has no carrier in its samples, so a
Costas loop on the carrier is not applicable. A digital frequency estimate (count the carrier against the local clock over milliseconds, skip the type A pauses) would be feasible (resolution 1/(f_local * T): about 10 ppm
with 100 MHz and 1 ms, 74 ppm with 13.56 MHz and 1 ms) but is not needed: differential detection of the BPSK ETUs removes the problem without any hardware and tolerates at least 5000 ppm in the model.

### 8.9 ADC at 2 x 13.56 MS/s with averaging (2026-11-16, `model/os2x_test.py`)

Detector chain with the MS9280 noise from the datasheet (SNR 48 dB at 2 V, about 2.9 LSB at the 1 V span used here, assumption: same noise in volts); the analog noise is held for both samples (conservative), the ADC noise is independent per sample. Mean of 8 seeds, gain x4.3.

| m | type A tick match % 1x / 2x / 3x | type B BER % 1x / 2x / 3x |
|---|---|---|
| 0.05 % | - | 45.1 / 37.0 / 21.0 |
| 0.1 % | - | 28.4 / 0.3 / 0.0 |
| 0.3 % | 42.5 / 43.9 / 46.4 | 0 / 0 / 0 |
| 0.5 % | 50.0 / 59.5 / 72.3 | 0 / 0 / 0 |
| 1 % | 91.3 / 98.4 / 100 | 0 / 0 / 0 |
| 2 % and more | 100 | 0 |

With the optimistic 0.7 LSB of `rfsim.adc_chain` the gain is much smaller (type A at 0.3 %: 65.6 / 70.3 / 73.1). So the gain is real but limited to weak tags (0.1 .. 1 % modulation) and depends on how much of the noise is ADC noise
(not analog noise of the detector and the op-amp). 3x (40.7 MS/s) is above the 35 MS/s of the MS9280 and only listed for comparison. Implemented as ctrl bit 7, see `gateware/README.md`. To be verified on the bench.

