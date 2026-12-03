# Gateware specification (draft)

> **Historical document** (design phase, before the hardware existed): kept for the reasoning. The current state is in the main `README.md`, `gateware/README.md` and `docs/firmware-architecture.md`.

Target: GW1NZ-LV1QN48 (see `design-notes.md` for pins). Passive sniffing of ISO/IEC 14443 A and B only.

This draft is derived from reading the Proxmark3 gateware (`hi_iso14443a.v` completely, `hi_reader.v` the
`SNIFF_IQ` path, `define.v`, `fpga_pm3_top.v`; master of RfidResearchGroup/proxmark3) *as a description of behaviour*.
The Proxmark3 sources are GPL-3.0. They are used here as a reference for algorithms and numbers; **no Proxmark3 code is
copied into this repository**; the licence of this repository is GPL-3.0-or-later (see `LICENSE`, `NOTICE.md`). The reference
files are kept outside the repository.

## 1. What the reference does (verified in the source text)

Common: ADC clock = the 13.56 MHz clock (`adc_clk = ck_1356meg`), logic on the falling edge, 8-bit samples, a free-running
7-bit tick counter `negedge_cnt` (128 clocks = 1 ETU of 106 kbit/s; 16 clocks = 1/8 ETU = one 847.5 kHz subcarrier period).

### Type A sniffer (`FPGA_HF_ISO14443A_SNIFFER`)

* Reader channel: Schmitt trigger on the envelope, set at code >= 16, cleared at code < 8 (comments: 1.14 V / 1.04 V at
  the ADC input). Loss-of-field fallback: if the code stays < 192 for 4095 clocks, force "carrier on" (needed because the
  analog path is AC-coupled).
* `deep_modulation`: set after 8 consecutive samples equal to 0, cleared after 256 consecutive non-zero samples.
* Tag channel: FIR `y = 2*x[n-4] + x[n-3] - x[n-1] - 2*x[n]` on the 8-bit samples, then per 16-clock window the maximum
  positive and negative values are tracked; "modulation present" if `max > T` and `min < -T` (`T` = programmable, default 20).
* Window sync: the detector window is re-synchronised to each reader rising edge (`mod_detect_reset_time = negedge_cnt - 3`),
  with constants that include the analog delay of the Proxmark3 front end (comment: 9 ticks RF part + 3 ticks ADC + 1).
* Tick-counter alignment: while `deep_modulation`, the counter is nudged by -1/0/+1/+2 at count 13 depending on where the reader's
  falling edge fell (bit-level resync to the reader).
* Output: one byte per 64 clocks: `{4 reader bits, 4 tag bits}` (one bit each per 16 clocks), tag nibble forced to 0 while
  `deep_modulation`. Clock `adc_clk/8`, frame `adc_clk/64`, MSB first.

### Type B sniffer (`hi_reader`, minor mode `SNIFF_IQ`)

* Reader channel: `after_hysteresis` is set only at code 255 and cleared only at code 0 (rail-to-rail), with a long-time
  fallback; the source says this needs rail-to-rail thresholds. Forwarded to the ARM as the LSB of each I/Q byte.
* Tag channel: correlation of the 8-bit samples with 847.5 kHz square waves `I = ~cnt[3]`, `Q = ~(cnt[3]^cnt[2])` over
  64 clocks (4 subcarrier periods), accumulators 14 bit signed, saturated to 7 bit + reader bit, one 16-bit word per 64 clocks.
  Balanced +/-, so DC cancels exactly.

## 2. Consequences for this design

1. **Thresholds cannot be copied.** The reference thresholds are absolute ADC codes tied to its analog levels. Comment values
   (code 8 = 1.04 V, code 16 = 1.14 V, code 0 = 0.94 V) are consistent with an 8-bit ADC spanning about 0.95 V to 4.05 V
   (about 12 mV per code; my inference, not stated). Our ADC (MS9280, mid-scale mode) spans VMID +/- 0.5 V with 10 bits, about
   1 mV per code. Thresholds must be **programmable registers** and ideally **adaptive** (baseline/peak tracking), and the
   gain stage (x1..x11) should be set from the measured level (RSSI).
2. **Polarity matches:** higher envelope = stronger field = higher code (non-inverting), as in the non-PM5 build.
3. **Analog group delay is hidden in constants.** The reference window sync assumes 13 ticks of delay. Our detector (about 1 us time
   constant), the AC coupling, the amplifier and the 3-cycle ADC pipeline have a different delay. Either measure it once and put
   it into a register, or avoid the dependency with the I/Q correlator (see below).
4. **Reader-edge resync and carrier lock.** The reference keeps its own 13.56 MHz and nudges its tick counter to the reader's
   edges only while the reader is modulating. A carrier-locked sample clock (hardware option 3.1 in `firmware-plan.md`) or a
   frequency/phase tracking loop in the gateware removes the drift problem for the 847.5 kHz subcarrier (type B especially).
5. **One correlator for both types.** The I/Q correlator (type B in the reference) can also serve type A tag detection (OOK of the
   same subcarrier): amplitude `|I|+|Q|` per half-bit instead of the derivative filter with delay-dependent window sync.
   To be tested in the Python model before deciding.

## 3. Proposed gateware structure (own design)

| Block | Function | Notes |
|---|---|---|
| `adc_if` | capture D0..D9, OTR, optional decimation | 10-bit; the reference uses 8 bit, so the top 8 bits can be used for a first port |
| `level_est` | baseline / peak estimate of the envelope, loss-of-field | replaces the fixed 192 / 4095-clock logic; programmable fallback |
| `reader_det` | Schmitt trigger with programmable and/or adaptive thresholds | outputs `reader_bit` per sample, edge flags, `reader_active` |
| `tag_iq` | I/Q correlator at 847.5 kHz, window 64 clocks (programmable) | output I, Q per half-bit and per tick |
| `tag_a` | OOK detection per tick from `|I|+|Q|` (or from the reference's derivative filter) | produces the per-tick tag bitmap as the reference does |
| `tag_b` | passes I/Q (7 bit each) + reader bit | BPSK decision stays in the RP2040 or moves into the gateware later |
| `timebase` | 128-clock ETU counter, resync to reader edges, timestamp counter | optional carrier-locked clock source |
| `fifo_spi` | BRAM FIFO, SPI slave, IRQ | formats: A = byte per 64 clocks, B = 16-bit word per 64 clocks, plus status/RSSI/OTR flags |
| `regs` | thresholds, mode (A/B), clock source, window offsets, trace enable | written over SPI |

Resource estimate (reference A path ~150..200 LUT4, ~116 FF, no BRAM/DSP) is an estimate, not synthesised;
The device has 1152 LUT4 according to nextpnr's utilisation report (DS841 not read).

## 4. Development plan

1. Python reference model (`model/`): synthetic envelope generator for type A (Miller, 100 % ASK pauses + OOK subcarrier) and
   type B (NRZ-L 10 % ASK + BPSK subcarrier), with detector/AC-coupling/ADC models (10 bit, VMID +/- 0.5 V, noise, oscillator offset).
   Implement the reference algorithms in Python (behavioural), then our variants, and compare decoded bits.
2. Verilog + test benches from the model's vectors. Tool chain installed on the development PC (outside the repository):
   OSS CAD Suite 2026-11-12 in `tools/oss-cad-suite` under the user profile (Yosys 0.70, Icarus Verilog 14, nextpnr-himbaechel 0.11,
   gowin_pack/Apicula, openFPGALoader 1.2.0, GTKWave, Verilator). In PowerShell: put `<suite>/bin` and `<suite>/lib` first in `PATH`.
   A smoke test (24-bit counter on clock pin 47, output on pin 41) passed through Yosys -> nextpnr (`--device GW1NZ-LV1QN48C6/I5
   --vopt family=GW1NZ-1`) -> gowin_pack and produced a bitstream; nextpnr reports 1152 LUT4 for the device, the test used 27.
   Not tried: loading a bitstream (no hardware), the Verilator flow, timing of larger designs. As far as I remember, the
   Sipeed Tang Nano 1K uses the same chip, which would allow bring-up before the board exists (from memory, not checked).
3. RP2040: SPI/PIO ingest, decoders, USB protocol.

## 5. Open questions

* Licensing route: decided, GPL-3.0-or-later (see `LICENSE`).
* Carrier-locked clock in hardware now or later.
* How much of type B decoding stays in the RP2040 versus the gateware.
