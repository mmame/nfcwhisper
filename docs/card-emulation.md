# Card emulation (ISO/IEC 14443 type A tag)

Scope: the board can also answer a reader as a type A tag up to the APDU layer. The RP2040 hands the C-APDUs of the reader to the host PC over USB and returns the R-APDUs
that the host computes. **Reader mode (field generation) is out of scope**: the board still never generates a field; the power comes from USB, the reader's field is only
the clock and the carrier that is load-modulated.

Status (2026-12-03): **runs on the board.** An ACR122 detects the emulated card in 321 of 321 polls and runs ISO-DEP sessions with chained APDUs; see *First hardware results*
and the sections after it. The design sections below were written before the hardware existed; where the bench changed something, the later sections say so.

## Architecture

| Layer | Where | Why |
|---|---|---|
| load modulation switch | hardware: Q1/Q2 (2N7002 back to back), R49 | 847.5 kHz on/off keyed load on the coil |
| bit level (Miller decoder, Manchester/OOK encoder, parity, CRC_A) | gateware `emu_rx.v`, `emu_tx.v` | frame delay time of 86 us is far below what the SPI link to the RP2040 can do |
| ISO 14443-3 (REQA/WUPA, anticollision, SELECT, HLTA, UID of 4 or 7 bytes) | gateware `emu_core.v` | needs the same 86 us timing |
| ISO 14443-4 (RATS/ATS, I/R/S blocks, chaining, S(WTX), S(DESELECT)) | RP2040 `firmware/emu/isodep.c` | frame waiting time is 77 ms (FWI 8), so milliseconds of latency are fine |
| APDUs | USB console (text lines) to the host PC | |

## Hardware (schematic page `RF_Load`)

* **Switch branch:** `ANT_P` -> `C62` (220 pF, C1530; 22 pF, C1555 in the first versions) -> `R49` (330 ohm, C25104) -> `Q1` drain; `Q1`/`Q2` are 2N7002 (C8545, JLCPCB basic) back to back with a common source,
  `Q2` drain to GND. The two FETs in series opposition remove the body diode path. **`C62` is essential** (found in a review, it was missing in the first version): the
  antenna swings symmetrically around GND and the gates are at GND, so a FET channel conducts on every negative half wave beyond its threshold (about 1 to 2.5 V) even with the
  gates low. Without `C62` the "off" switch would clamp the coil through `R49` as soon as the pickup exceeds about 2 V peak, which damps and distorts the passive sniffer path too.
  With `C62` the node behind it settles to a DC level (the FETs act as a clamp that charges `C62` once), so the off state only shows `C62` in series with the FET
  capacitance (about 4.4 pF with the current 220 pF, 3.7 pF with the original 22 pF); the on state is `R49` in series with `C62`: with 220 pF (53 ohm at 13.56 MHz) it is about 340 ohm in parallel with 5.6 pF,
  almost purely resistive (amplitude modulation); with the original 22 pF (533 ohm) it was about 1.2 k in parallel with 16 pF (weaker, more phase modulation). Values computed at 13.56 MHz, the on-resistance of the FETs neglected.
* `R50` 22 ohm gate series resistor from `LOAD_MOD`; `R51` 100 k keeps the gates low while the FPGA is not configured; `R52` 1 M biases the floating common source node.
* `LOAD_MOD` is FPGA pin **126** (next to `FIELD_CLK` on pin 125, left package side, close to the coil). The pin is in `gateware/supra/top_sniffer.ve`.
* The coil is tuned by the switched capacitor `C76` (page 6) and the parasitic capacitances; `C43` (6.8 pF, page 5) was **removed on the tested prototype on 2026-12-05 and is to be left out (DNP) in the next design revision** (`C44`, 3.3 pF, is not fitted and kept as a trim position; measurements below); the sniffer path and the emulator share the antenna. See *Antenna tuning budget* below.
* Modulation depth: start with 330 ohm; a lower value gives a deeper modulation (more range, more detuning of the reader). With `C62` 220 pF `R49` sets the depth directly (the on-state load is about `R49` + 10 ohm); with 22 pF `C62` limited it. Tune on the bench with a real reader, `R49` has an
  0402 footprint and is a basic part, a parallel resistor can be added.
* Voltage on `ANT_P`: next to a reader the resonant coil can reach well above 10 V peak. The FETs (50/60 V) tolerate it; the existing clamps (D3/D5/D6, D7/D8) protect the
  detector and comparator inputs only. A limiter directly at the antenna would need to be added if the bench shows trouble.
* **PCB:** `Q1`, `Q2`, `R49`..`R52` are placed next to `AE1` and `LOAD_MOD` is routed from pin 126; they are in the BOM, placement file and Gerbers in `manufacturing/`
  (export of 2026-12-03).

### Switched tuning capacitor (schematic page 6, added 2026-11-15, in the PCB since the layout update)

Sniffing wants the antenna tank far above 13.56 MHz (it loads and detunes the reader the least, see *Loading of the reader field* below), the card emulation wants it tuned like a card (about 15 to 16 MHz). A second, resistor free branch switches the difference in.
**More capacitance means a lower resonance frequency** (f = 1 / (2 pi sqrt(L C)), L about 2.9 uH): 28 pF = 17.7 MHz, 30 pF = 17.1, 32 pF = 16.5, 34 pF = 16.0, 36 pF = 15.6, 38 pF = 15.2, 40 pF = 14.8, 44 pF = 14.1, 48 pF = 13.5 MHz.

    ANT_P -- C76 6.8 pF -- DET_D -- Q3 (2N7002) -- DET_S -- Q4 (2N7002) -- GND         (back to back like the load modulator Q1/Q2)
    DETUNE_SW (FPGA pin 127) -- R55 22 ohm -- DET_G (gates);  R56 100 k DET_G -> GND;  R57 1 M DET_S -> GND

Parts: C76 6.8 pF (C1576, an **extended** part: JLCPCB charges a fee per extended part number; the basic 10 pF C32949 was used first), Q3/Q4 C8545, R55 C25092, R56 C25741, R57 C26083 (basic). C76 was changed from 10 pF to 6.8 pF in place (schematic and PCB) because the off-state residue
is the series connection of C76 and the two FET capacitances (about 4.5 pF, estimated): 10 pF gives 3.1 pF residue and **+6.9 pF** when switched in, 6.8 pF gives 2.7 pF residue and **+4.1 pF** when switched in. Fitting 10 pF back (C32949) is a one part change if more swing is wanted.
Control: gateware version 8, ctrl register bit 6 (`CTRL_DETUNE`, console command `T`); the pin is also high **while the card emulation is enabled** (register 16 bit 0). Low or high impedance (FPGA not configured) means switched out: R56 holds the gates low.

**What this means for C43/C44 on page 5 (decided 2026-11-15).** The **sniffing** state is the one with the branch off, so everything that is permanently on the antenna has to add up to about 30 pF *including* the 2.7 pF residue of this branch and the 4 to 5 pF of the load modulator (17.1 MHz).
The earlier budget (37 to 41 pF with C43 15 pF + C44 3.3 pF) did not contain this branch and would have given 40 to 44 pF (14.8 to 14.1 MHz) in the sniffing state, closer to 13.56 MHz and the opposite of the aim. Therefore **C43 is now 6.8 pF (C1576, the same part as C76, so no second extended part) and C44 is not fitted (DNP)**,
which takes about 11 pF off: budget below.

### Antenna tuning budget (estimate, measure before trusting it)

Target: 13.56 MHz with L about 2.9 uH (model without parasitics, +-15 %) needs about 47.5 pF in total. Contributions at `ANT_P` (typical data sheet values from memory, not
measured):

| Contribution | pF |
|---|---|
| `C43` not fitted (6.8 pF in the design until 2026-12-05; `C44` not fitted; 15 pF + 3.3 pF = 18 pF in the first versions) | 0 |
| `C45` 22 pF in series with `D3`/`D4` (BAT54, about 10 pF each) | about 7 |
| `C48` 3.3 pF in series with `D7`/`D8` and the comparator input | about 3 |
| modulator off state (`C62` 220 pF in series with the two FET capacitances, about 4.5 pF together; with the original 22 pF it was 3.7 pF) | about 4.4 |
| track, pads, coil self capacitance | about 5 to 8 |
| detune branch switched out (`C76` 6.8 pF in series with the FET capacitances) | about 2.7 |
| **Total, sniffing state (branch out)** | **about 22.1 to 25.1**, i.e. about 19.9 to 18.7 MHz with L = 2.9 uH (about 17.5 to 21.4 MHz for L = 2.5 to 3.3 uH) |
| **Total, emulation state (branch in, +4.1 pF)** | **about 26.2 to 29.2**, i.e. about 18.3 to 17.3 MHz |

Recomputed 2026-12-04 for `C62` 220 pF (it was 22 pF when the table was made: the modulator row went from 4 to 5 pF to about 4.4 pF, the totals moved by about +0.4 pF at the lower and -0.6 pF at the upper end, the frequencies by less than 0.2 MHz): still about 17 MHz for sniffing and about 16 MHz for the emulation with `C43` fitted. Still an estimate, not measured.

**C43 removed (bench 2026-12-05).** Sniffing with a physical card on the reader (ACR122, card side: share of the reader's presence checks that were answered with a CRC-ok card frame, 10 starts each, automatic gain x4.3, detune switch off / on): with `C43` 145 of 161 (90 %) / 126 of 162 (78 %), without `C43` 156 of 162 (96 %) / 135 of 159 (85 %). More capacitance (detune switch in, +4.1 pF) was worse in both cases, less capacitance (`C43` out, -6.8 pF) better, so the resonance should stay well above 13.56 MHz; the improvement without `C43` is small (the ceiling of this measure is about 15 of 16 per start) and the rare weak start seen with `C43` did not occur in 10 starts. Card emulation without `C43` (the detune capacitor is in during emulation): 29 of 30 and 99 of 100 APDUs end to end, 0 wrong, median round trip 93 / 109 ms, the failed one in each run being the first PC/SC connect, as before (with `C43`: 29 of 30, median 125 ms). Resulting estimate without `C43`: about 19.9 to 18.7 MHz for sniffing and about 18.3 to 17.3 MHz for the emulation (L = 2.9 uH). Not measured: the coil and the real resonance.

The first version had `C43` 47 pF + `C44` 10 pF (57 pF of fixed capacitance, total about 75 to 90 pF, resonance around 10 to 11 MHz): too low; the second `C43` 15 pF + `C44` 3.3 pF (37 to 41 pF, about 15 MHz). The design with `C43` 6.8 pF aimed at about 17 MHz for sniffing and about 16 MHz for the emulation (without `C43` about 19 and 18 MHz, see above),
because a reader field with the modulator and the detector loads the coil further down (and a resonance near 13.56 MHz would load the reader most, see below). **Measure the coil (NanoVNA with a pickup loop, or an LC meter) before assembly and fix
`C43`/`C44` for the measured value.** The envelope detector also damps the tank (Q drops about 2x), which helps the broadband sniffer. The switch capacitance is voltage dependent;
if that shows on the bench, replace the switch or increase the series capacitor ratio (see `C62`).

### Loading of the reader field (model, 2026-11-15)

Does the board take too much energy out of the field? `model/coil_loading.py` couples three series resonant loops (reader antenna 1 uH, loaded Q about 21, tuned to 13.56 MHz; this board 2.9 uH; an ISO card 3.5 uH, resonance 15.5 MHz, Q about 12) and compares tunings of the board.
All values are assumptions; the numbers are relative and say what to expect, not what will be measured.

* **Energy is not the problem, detuning is.** At a coupling k = 0.2 the board takes 2 to 8 % of the power that the reader sends into its antenna (a card in the same place: 7 %), at k = 0.05 hardly anything. What hurts is the reactive part: the coil is a second resonant circuit next to the reader and pulls the reader antenna off its frequency, so the antenna current drops.
* **Reader antenna current with the board near the reader (no card), relative to the free antenna:**

| board tuning | k = 0.05 | 0.10 | 0.20 | 0.30 | 0.40 |
|---|---|---|---|---|---|
| as designed, resonance 14.8 MHz, Q 40 | 93 % | 63 % | 21 % | 10 % | 6 % |
| detuned upwards, resonance 17 MHz, Q 40 | 99 % | 92 % | 55 % | 28 % | 16 % |
| damped with R22, 14.8 MHz, Q 12 | 89 % | 59 % | 22 % | 10 % | 6 % |
| detuned and damped, 17 MHz, Q 12 | 98 % | 90 % | 53 % | 28 % | 16 % |
| resonance at 13.56 MHz, Q 40 (worst case) | 32 % | 11 % | 3 % | 1 % | 1 % |
| an ISO card alone (for comparison) | 95 % | 74 % | 32 % | 16 % | 9 % |

* **As designed the board loads a reader about 1.5 times as much as a card (21 % against 32 % at k = 0.2); at 17 MHz it loads it less than a card (55 %).** The damping resistor R22 does not help the reader: the loss is mostly reactive, the resistor only burns more power in the board. Do not fit it for this purpose.
* **The uncertain part is the resonance itself.** The budget above gives about 15 MHz unloaded with L = 2.9 uH +-15 %, i.e. 13.8 to 15.9 MHz, and the modulator and the detector pull it further down. If the loaded resonance lands close to 13.56 MHz the board behaves like the worst case line: a reader a few centimetres away would lose most of its field. Measure the coil (and the loaded tank) before judging.
* **A card behind the board** (reader, board, card in a row, k(reader, board) = k(board, card) = 0.4, direct k = 0.15): the card gets 32 to 44 % of the voltage it would get without the board, with k = 0.2 / 0.2 / 0.05 it gets 72 to 106 %, and at a loose coupling (0.1 / 0.1 / 0.02) the board even helps (167 to 215 %, it acts as a repeater). A card in contact with the board at close range may therefore not start; a few millimetres of distance are enough to change that.
* **What to do (no board change needed):**
  1. For sniffing the tank resonance is **well above 13.56 MHz, about 17 MHz with `C43` 6.8 pF (about 19 MHz without `C43`, which tested slightly better on 2026-12-05)** (branch out, about 30 pF in total with `C43`, about 23 pF without): `C44` not fitted. The coil then acts like a pick-up coil with a gain of about 2.7 at 13.56 MHz, which is plenty close to a reader (volts); the sensitivity at long range is lower.
  2. For card emulation the branch is switched in by the FPGA (about +4 pF, about 16 MHz, still card like, see the table above).
  3. Measure on the bench: tank resonance with a NanoVNA and a pick-up loop, then the reader's antenna current or field (or the read distance of a real card) with and without the board at 1, 2 and 4 cm.

## Gateware (`gateware/rtl/emu_*.v`, version 4)

Registers 16..31 (see the header of `top_sniffer.v`): enable/7-byte/monitor, ATQA, SAK, UID[7], frame delay adjust, answer buffer, status, command. `ctrl` must have `run` set.
In emulation mode the FIFO carries emulation words (`{4'hE, flags, 0, nbytes}` header, then the frame bytes two per word) instead of the sniffer events; the pause detector
(`reader_a_det`) is shared and gives the `carrier` bit.

* **Miller decoding** from the pause spacing (half cell resolution): X (second half) = 1, Z or no pause = 0; end of frame after 400 clocks without pause; the "logic 0 + Y"
  end sequence is resolved by the valid frame lengths (7 bits, or n x 9 bits).
* **Frame delay time**: the answer starts 1172 (last data bit 0) or 1236 (1) clocks after the end of the last pause, plus `fdt_adj`. The simulation measures 9 clocks (0.66 us)
  more than that (detector chain in the gateware); the analogue chain adds more. **Calibrate `fdt_adj` on the bench** (negative value to start earlier; the standard does not allow
  an answer before 1172 clocks, a few us late is tolerated by most readers).
* **Layer 3**: REQA/WUPA/ANTICOLL (NVB 0x20)/SELECT (NVB 0x70)/HLTA. UID 4 bytes, or 7 bytes (cascade level 2, CT 0x88). **Not supported**: bit oriented collision resolution (NVB
  other than 0x20/0x70), which only matters with several cards in the field; the UID is not randomised.
* **Layer 4 path**: after RATS (SAK bit 5 must be set, default SAK 0x20) all frames go to the FIFO. The RP2040 loads its answer byte by byte (one chip select, the SPI slave takes
  register writes back to back), the gateware appends CRC_A and starts the answer at the latest of "frame delay over" and "go".

Synthesis and place and route (AGM Supra, AG10KL144, `gateware/supra/run_supra.sh`): **3412 of 10960 LUTs (31 %), 1717 registers** (with protocol detector, dual mode, automatic tag side and the detune pin, gateware version 8), Fmax 41 to 45 MHz against the 13.57 MHz constraint (81 MHz domain: 102 to 106 MHz); bitstream generated. Bitstreams of this build in `gateware/bitstream/` (all from the same place and route run, gateware version 8):

| File | Use |
|---|---|
| `top_sniffer_slave.rbf` (335064 bytes, uncompressed, fixed size) | passive serial configuration by the RP2040 at power-up (`firmware/app/fpga_config.c`, linked in by `rbf2c.py`); bit-reversed copy of the `.bin`, checked |
| `top_sniffer_sram.prg` | Supra programmer script (`bitgen sram`) to load the bitstream directly into the FPGA SRAM over JTAG for bench tests (volatile, gone at power-off); not tried on hardware |
| `top_sniffer.bin` | raw bitstream (input of the downloader and of the conversions above) |

An SVF download file could not be generated with the command line steps used here (the `bitgen download` step failed outside the full Supra flow).

Tests (`gateware/sim`): `tb_emu_core.v` (core with generated Miller frames: REQA, ANTICOLL, SELECT with CRC, RATS, firmware answer with CRC, a 24 byte I-block through the FIFO words,
HLTA, REQA ignored in halt, WUPA wakes) and `tb_top_emu.v` (top level: ADC samples, pause detector, SPI register writes, burst answer write, FIFO read). Both: 0 errors. The old sniffer
test (`tb_top_sniffer.v`, `-DNEXP=46`) still matches the model bit for bit after the changes (the SPI slave now accepts register writes back to back; type B top test not re-run).

    cd gateware/sim
    iverilog -g2012 -o tb_emu.vvp ../rtl/emu_rx.v ../rtl/emu_tx.v ../rtl/emu_core.v tb_emu_core.v && vvp tb_emu.vvp
    iverilog -g2012 -o tb_top_emu.vvp ../rtl/*.v pll1_model.v tb_top_emu.v && vvp tb_top_emu.vvp

## Firmware (`firmware/emu/`, `firmware/app/main.c`)

* `isodep.c`: ISO-DEP card side, pure C, unit-tested on the PC (`firmware/test/test_isodep.c`: RATS/ATS, I-blocks, retransmission, S(WTX) timing, chaining in both directions,
  R(NAK), DESELECT, FIFO word glue).
* **S(WTX)**: after a complete C-APDU the engine sends S(WTX) (WTXM 10) when the host has not answered after 40 % of FWT (31 ms for FWI 8), then every 40 % of FWT x WTXM (about 310 ms),
  restarted by the reader's S(WTX) response, until `R` arrives. The host can therefore take arbitrarily long, as long as the reader accepts WTX (readers may cap the total).
* ATS: `05 75 00 80 00` = 64 byte frames, 106 kbit/s only, FWI 8, no CID/NAD. Frames to the reader are limited to the reader's FSD and 125 bytes by the hardware buffer.
* USB: binary protocol (`EMU_START` / `EMU_STOP`, C-APDU events, R-APDU command; `docs/usb-protocol.md`); from the command line `nfcwhisper emulate <uid> [--atqa] [--sak] [--response]`.
  (The first version used a text console with the lines `E`, `A`, `R`, `D`, `X`; it was replaced by the binary protocol.)

* Field detection uses the RSSI input (`FIELD_ON_ADC`/`FIELD_OFF_ADC` in `main.c`, 1000 / 500 after the first measurements) and re-arms the pause detector when a field appears, because its idle baseline is taken
  from the first samples after a re-arm. The AGC is off during emulation; the gain is fixed at x2 (`EMU_GAIN_IDX` 0, see *Gain during emulation*).
* The firmware builds with the Pico SDK 2.2 and arm-none-eabi-gcc 12.3.1 without errors or warnings (2026-11-16, see `firmware/app/CMakeLists.txt`; 386904 bytes flash including the bitstream, 23380 bytes RAM).

## Open points / risks

(Written before the hardware; the state after the bench tests is in the sections below.)

* Pause detector at the strong field close to a reader: solved by field locked sampling (see below); clipping at very short distance remains possible.
* Load modulation depth (R49 330 ohm) works with the ACR122; not optimised.
* Readers that probe with bit oriented anticollision or send PPS with a higher bit rate are not served.
* Compatibility: tested with an ACR122 (PC/SC); phones and other readers are not tested yet.

## First hardware results (2026-12-02, first board, lying on an ACR122)

What ran on real hardware for the first time:

* **RP2040, flash, USB:** the firmware boots, enumerates as a CDC port, answers INFO/STATUS. The BOOTSEL command and `nfcwhisper flash` (BOOTSEL command, UF2 copy, wait for the port) work without any button.
* **BOOTSEL switch SW2 was a hard short** (QSPI_SS read low in every pad configuration, with the 10 k pull-up on top): the ROM entered the USB bootloader on every reset and never started the application, whatever was in flash. The switch was removed; Cause: a schematic / layout error; fixed in the design files on 2026-12-03. Without the switch the BOOTSEL command (or the 1200 baud touch) is the way into the bootloader; a blank flash enters it by itself.
* **FPGA configuration (passive serial):** works with every byte **bit-reversed again** relative to the stored `.rbf` (MSB first), at 10 MHz and 1 MHz; without that nSTATUS dropped after the first 64 bytes. `fpga_configure()` does this now; FPGA id 0xA5, gateware version 10 read back over SPI. Diagnostic command: `nfcwhisper fpgacfg [--khz N] [--reverse] [--idle-high]` (reports bytes accepted before an error and the pin levels).
* **Field detection:** RSSI (GPIO29) is about 2122 (steady, saturated) with the ACR122 field on and decays to about 12 in roughly a second when it goes off. The placeholder thresholds in `main.c` (120 / 60) therefore work for "on" but release late; a threshold near 1000 / 500 would be better. The ADC clip counter reads 15 (clipping) at gain index 1 with the board on the reader.
* **Reader requests are seen:** the type A pause counter saturates and the emulation core goes idle -> ready (state 1) on every REQA.

## Reader side reception: findings and fix (2026-12-03)

The ACR122 did not see the card although the answers were correct (checked with the on-board trace, `nfcwhisper emutrace`). Measurements with the raw sample capture of the gateware (`rtl/sample_cap.v`, registers 32..42, `nfcwhisper` `Device.cap_read`):

* **Root cause: the ADC clock is the local 13.56 MHz oscillator, not locked to the reader carrier.** One sample per carrier cycle beats through the carrier phase (the ADC code sweeps rail to rail in about 10 ms), so a pause was only visible part of the time. Simulations had no oscillator offset. Detune, lifting the board, thresholds and a 3 sample max/min envelope (register 16 bit 3, off by default) did not help.
* **Fix: field locked sampling (`rtl/fl_sampler.v`).** The comparator output `FIELD_CLK` (FPGA pin 125) gives the carrier phase; the sampler measures its edge within the 6 phases of the 81 MHz clock and launches the ADC clock at phase (edge + k) mod 6. k = 3 is calibrated for this board (idle carrier flat at the top of the ADC range, register 39: bit 3 enable, bit 4 manual, bits 2:0 k; register 38 reads the measured edge phase and the selected phase). The detector got a refractory rule (a dip within 96 clocks after a pause is the carrier rebuild transient, not a pause) and a two sample debounce (`reader_a_det.v`, inputs `refr`, `track`). The firmware uses detector thresholds 64 / 32 while emulating (`write_thresholds()` in `main.c`).
* **Result:** the ACR122 detects the card (UID 11223344, ATQA 0004, SAK 20), reads the ATS and runs ISO-DEP sessions; 390 to 400 detections in 396 to 402 polls over 20 s.
* **DESELECT:** the ISO-DEP engine answers S(DESELECT) and the firmware then sends the core to IDLE (register 31 command 2), **not** to HALT. Measured with the debug counters (registers 43..47: valid WUPA, REQA while halted, other short frames, short frames with bad framing, wake-ups): after a DESELECT the ACR122 polls only with REQA (79 REQA, no WUPA in 15 s). A halted card ignores REQA, so detection stalled for seconds after every session. HLTA (50 00) still halts in the gateware; WUPA wakes from every state (tested in `sim/tb_emu_core.v`). WUPA with a real reader is not exercised by the ACR122; the `01` / `02` frames in the trace (spacings such as 124 188 188 188 152 0) are an artefact of the trace path, the core counters show no misdecoded frame.
* **Debug aids kept in the gateware:** raw capture with end-of-TX, immediate and history triggers (register 42 selects: 0 short frame that is neither REQA nor WUPA, 1 any short frame, 2 any frame end, 3 pause start), the counters above. The history trigger 0 did not fire on the board for the odd frames because there were none.
* **Still open:** test with a phone and other readers (automatic calibration of k: done, see *Automatic phase calibration* below), Fmax of the 81 MHz domain is 80.2 to 87.8 MHz in the recent builds (target 81.411 MHz).

## Recheck after the front end rework (2026-12-03)

After the rework (1 k / 47 pF low-pass in front of C30, 22 pF across R20, see `docs/design-notes.md`), with fixed `EMU_FL_K` 3 and the probe card's NFC off:

* Detection: the ACR122 found the emulated card in 321 of 321 polls over 15 s.
* ISO-DEP end to end (C-APDUs up to 200 bytes, chained in both directions, the host answers with the reversed data): every R-APDU that arrived was byte for byte
  correct, 38 of 50 in one run, median round trip 125 ms. The on-board trace (`nfcwhisper emutrace`) shows clean frames: 1 parity error in 305 frames.
  The failed transfers were PC/SC errors ("card returned no valid response", "unable to connect"), and a shared connection competes with the Windows smart
  card service, which sends its own APDUs (CID and PIV AIDs, GET DATA 7F68). This is not analysed further.
* No retuning of k was needed. (Automatic k calibration was added later, see below.)

## Gain during emulation (2026-12-03)

The emulation used gain index 1 (`EMU_GAIN_IDX`), which was x1 and oscillated; the results above were measured that way. After the R25 rework index 1 is x1.47 and
stable (`docs/agc.md`), but the reader then found the emulated card in only 79 of 299 polls. With index 0 (x2): **322 of 322 detections** in 15 s, and ISO-DEP end to
end 29 of 30 APDUs byte for byte correct (the one failure was a PC/SC connect error), median round trip 141 ms. `EMU_GAIN_IDX` is now 0 (x2).

## Automatic phase calibration (2026-12-03)

The emulation calibrates the offset k of the field locked sampling itself now, with the sweep of the sniffer (`fl_sweep()` in `firmware/app/main.c`): each time the reader
field comes on (`emu_field_task`, after the 30 ms settling time, before the core is armed) it captures 128 samples at each of the 6 phases and keeps the highest
unclipped carrier level; without a carrier the previous k stays (start value `EMU_FL_K` 3). The sweep takes about 30 ms, a REQA meanwhile is not answered.
On the ACR122 it chose k = 4 (the sniffer picks the same on this board): 321 of 321 detections in 15 s, ISO-DEP end to end 28 of 30 APDUs correct (two PC/SC connect
errors), median round trip 141 ms.
