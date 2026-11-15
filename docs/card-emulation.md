# Card emulation (ISO/IEC 14443 type A tag)

Scope: the board can also answer a reader as a type A tag up to the APDU layer. The RP2040 hands the C-APDUs of the reader to the host PC over USB and returns the R-APDUs
that the host computes. **Reader mode (field generation) is out of scope**: the board still never generates a field; the power comes from USB, the reader's field is only
the clock and the carrier that is load-modulated.

Status: gateware and firmware logic are tested in simulation and on the PC; the circuit is drawn (schematic page 6) but not placed or routed, and nothing has run on hardware.
Anything that depends on the analogue behaviour (frame delay, modulation depth, field thresholds) is a first guess that needs the bench.

## Architecture

| Layer | Where | Why |
|---|---|---|
| load modulation switch | hardware: Q1/Q2 (2N7002 back to back), R49 | 847.5 kHz on/off keyed load on the coil |
| bit level (Miller decoder, Manchester/OOK encoder, parity, CRC_A) | gateware `emu_rx.v`, `emu_tx.v` | frame delay time of 86 us is far below what the SPI link to the RP2040 can do |
| ISO 14443-3 (REQA/WUPA, anticollision, SELECT, HLTA, UID of 4 or 7 bytes) | gateware `emu_core.v` | needs the same 86 us timing |
| ISO 14443-4 (RATS/ATS, I/R/S blocks, chaining, S(WTX), S(DESELECT)) | RP2040 `firmware/emu/isodep.c` | frame waiting time is 77 ms (FWI 8), so milliseconds of latency are fine |
| APDUs | USB console (text lines) to the host PC | |

## Hardware (schematic page `RF_Load`)

* **Switch branch:** `ANT_P` -> `C62` (22 pF, C1555) -> `R49` (330 ohm, C25104) -> `Q1` drain; `Q1`/`Q2` are 2N7002 (C8545, JLCPCB basic) back to back with a common source,
  `Q2` drain to GND. The two FETs in series opposition remove the body diode path. **`C62` is essential** (found in a review, it was missing in the first version): the
  antenna swings symmetrically around GND and the gates are at GND, so a FET channel conducts on every negative half wave beyond its threshold (about 1 to 2.5 V) even with the
  gates low. Without `C62` the "off" switch would clamp the coil through `R49` as soon as the pickup exceeds about 2 V peak, which damps and distorts the passive sniffer path too.
  With `C62` the node behind it settles to a DC level (the FETs act as a clamp that charges `C62` once), so the off state only shows `C62` in series with the FET
  capacitance (about 4 to 5 pF); the on state is `R49` plus about 16 pF (amplitude and phase modulation).
* `R50` 22 ohm gate series resistor from `LOAD_MOD`; `R51` 100 k keeps the gates low while the FPGA is not configured; `R52` 1 M biases the floating common source node.
* `LOAD_MOD` is FPGA pin **126** (next to `FIELD_CLK` on pin 125, left package side, close to the coil). The pin is in `gateware/supra/top_sniffer.ve`.
* The coil is tuned by `C43` (15 pF) and `C44` (3.3 pF) on page 5; the sniffer path and the emulator share the antenna. See *Antenna tuning budget* below.
* Modulation depth: start with 330 ohm; a lower value gives a deeper modulation (more range, more detuning of the reader). Tune on the bench with a real reader, `R49` has an
  0402 footprint and is a basic part, a parallel resistor can be added.
* Voltage on `ANT_P`: next to a reader the resonant coil can reach well above 10 V peak. The FETs (50/60 V) tolerate it; the existing clamps (D3/D5/D6, D7/D8) protect the
  detector and comparator inputs only. A limiter directly at the antenna would need to be added if the bench shows trouble.
* **PCB:** the parts exist only in the schematic. In EasyEDA use "Update PCB from schematic", place `Q1`, `Q2`, `R49`..`R52` next to `AE1` (the coil, short loop, outside the coil
  copper-free zone), route `LOAD_MOD` from pin 126 and re-run DRC. The existing routing is not touched by the schematic change (the parts are new). `manufacturing/RFIdSniffer_BOM.csv`
  already lists the new parts; the CPL/Gerbers do not.

### Antenna tuning budget (estimate, measure before trusting it)

Target: 13.56 MHz with L about 2.9 uH (model without parasitics, +-15 %) needs about 47.5 pF in total. Contributions at `ANT_P` (typical data sheet values from memory, not
measured):

| Contribution | pF |
|---|---|
| `C43` 15 pF + `C44` 3.3 pF (fixed 0402 parts) | 18 |
| `C45` 22 pF in series with `D3`/`D4` (BAT54, about 10 pF each) | about 7 |
| `C48` 3.3 pF in series with `D7`/`D8` and the comparator input | about 3 |
| modulator off state (`C62` in series with the two FET capacitances) | about 4 to 5 |
| track, pads, coil self capacitance | about 5 to 8 |
| **Total** | **about 37 to 41**, i.e. about 15 MHz unloaded with L = 2.9 uH (14 to 16 MHz for L = 2.5 to 3.3 uH) |

The first version had `C43` 47 pF + `C44` 10 pF (57 pF of fixed capacitance, total about 75 to 90 pF, resonance around 10 to 11 MHz): too low. This version aims at about 15 MHz unloaded,
because a reader field with the modulator and the detector loads the coil further down. **Measure the coil (NanoVNA with a pickup loop, or an LC meter) before assembly and fix
`C43`/`C44` for the measured value.** The envelope detector also damps the tank (Q drops about 2x), which helps the broadband sniffer. The switch capacitance is voltage dependent;
if that shows on the bench, replace the switch or increase the series capacitor ratio (see `C62`).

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

Synthesis and place and route (AGM Supra, AG10KL144, `gateware/supra/run_supra.sh`): **3251 of 10960 LUTs (29 %), 1666 registers** (with protocol detector and dual mode, gateware version 6), Fmax 42 to 43 MHz against the 13.57 MHz constraint (81 MHz domain: 106 to 108 MHz); bitstream generated. Bitstreams of this build in `gateware/bitstream/` (all from the same place and route run, gateware version 6):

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
* USB console protocol (text lines):

      E 04a1b2c3 [0400] [20]     start: UID (4 or 7 bytes), optional ATQA as sent on the air (low byte first), SAK (default 20)
      A 00a4040007a0000002471001  C-APDU received from the reader (complete, chained blocks reassembled)
      R 9000                      R-APDU for the pending command
      D                           reader gone / deselected
      X                           stop

* Field detection uses the RSSI input (`FIELD_ON_ADC`/`FIELD_OFF_ADC` in `main.c`, placeholders) and re-arms the pause detector when a field appears, because its idle baseline is taken
  from the first samples after a re-arm. The AGC is off during emulation (`EMU_GAIN_IDX`, placeholder).
* `main.c` and `fpga_if.c` pass a syntax check against stub headers only; the Pico SDK build was never run.

## Open points / risks

* Everything analogue (see above) and the real behaviour of the pause detector at the strong field close to a reader (gain, thresholds, clipping).
* Load modulation depth and its effect on the sniffer's own detector while emulating (the detector sees the tag's own modulation; the receiver is masked while the tag transmits).
* Readers that probe with bit oriented anticollision or send PPS with a higher bit rate are not served.
* Compatibility test with real readers (phone, PC/SC reader) is outstanding.
