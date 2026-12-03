# RP2040 firmware: architecture sketch

## Data flow

```
 coil -> analog -> MS9280 -> AGRV2KL48 (detectors, packer, FIFO 512 x 16 bit) --SPI0 (GPIO16..19, IRQ GPIO20)--> RP2040
 RP2040: fpga_config (passive serial load of the bitstream at power-up), fpga_if (SPI, registers) -> word stream -> proto (A / B decoders) -> frames -> USB CDC text lines (later: binary vendor protocol, PCAP-like export)
         RSSI (GPIO29, ADC3) + FPGA register 9/10 -> agc -> GAIN_A / GAIN_B (GPIO0/1) -> re-arm + thresholds after a gain change
         DCLK/DATA0 (GPIO10/11), nCONFIG (GPIO26), CONF_DONE (GPIO27), nSTATUS (GPIO28): loading of the SRAM FPGA (AG10KL144) at every power-up, no configuration flash; JTAG header J2 for development
```

## SPI protocol (gateware/rtl/spi_slave.v)

16-bit words, mode 0, MSB first, CS low for a whole transaction. First word = command: `00..` FIFO read (all following words are FIFO words, 0 if empty), `01aa aaaa ----`
register read (next word = value), `10aa aaaa dddddddd` register write. The FPGA samples SCK with its 108.48 MHz PLL clock, so SCK can be up to about 13 MHz (firmware: 8 MHz).
Registers: `firmware/app/fpga_if.h` (ctrl, margin, FIFO level, id 0xA5, pause thresholds, IRQ level, version 2, activity/seq, clip count).

## Word formats (gateware/rtl/event_pack.v)

* **Mode A:** `{type[1:0], payload[13:0]}`: type 00 = **7 windows** `{reader[6:0], tag[6:0]}` (oldest window in the MSB; per 16-sample window one reader bit, 1 = carrier present, and one tag bit = subcarrier seen);
  type 01 = **gap** of `count` idle groups of 7 windows (carrier present, no subcarrier) that the FPGA did not send. Idle suppression: the first 5 idle groups after activity are sent normally (the decoders need
  the silence to see the end of a frame), further idle groups are only counted and announced by one gap word before the next group with activity (or after 2340 groups). Time = window index
  (data word = 7 windows, gap word = count * 7 windows) * 16 samples, valid as long as the FIFO did not overflow (register 3 bit 7). Model: `model/apack.py`.
* **Mode B:** `{type[2:0], payload[12:0]}`: 000 sync (payload = n[14:2], at n = 0 and every 4096 samples), 010/011 reader edge falling/rising (time modulo 8192), 100 tag SOF (window index modulo 512 times 16),
  101 eight tag ETU decisions, 110 end of the tag frame (bit count, remaining bits). The decoder places the 13-bit times within -4096 .. +4095 of the last sync time.

## Decoders (`firmware/proto/proto.c`)

* **A reader:** pause detection on the per-window carrier bit; the first pause is the start (Z), the pauses of the later bit periods (8 windows each) are classified as Z (start of the period) or X (middle);
  Y = no pause. Bits: X = 1, Y/Z = 0; the end of communication (logic 0 + Y) is resolved by trying both readings and keeping the one with valid length (7 bits = short frame, else 9 bits per byte) and
  odd parity. The ambiguity (Z after Y as data or as end marker) cannot be resolved by the signal alone, the byte/parity structure decides.
* **A tag:** Manchester at 8 windows per bit; SOF = first half only. Changed 2026-12-03 after measurements with a weak card on an ACR122:
  * the half with more ticks wins;
  * a cell with no ticks or a tie is an erasure, and the frame ends after the last decided cell;
  * one erasure per byte is restored from the odd parity (the CRC catches a wrong repair);
  * the grid is placed at the offset of -3..+3 windows from the first tick that gives the clearest decisions, because the first tick of a weak answer comes late;
  * a frame with fewer than 8 ticks followed by more than 12 windows without subcarrier restarts at the next tick. Raw captures of missed answers showed the cause: the field locked sampling switching to the next phase step makes a level step with spikes 16 samples apart (like the subcarrier), 2 to 3 bit cells before the answer;
  * a tag frame is dropped when a reader pause starts within its first 4 bit cells, since the tag detector reacts to the reader's modulation up to about 30 us before the pause is confirmed.

  Result at x2: 31 to 42 CRC-ok card frames per activation, up from 22 to 29.

  Fixed 2026-12-03 with a real payment card on the ACR122:
  * **A reader end of frame:** the end of communication (logic 0 followed by Y) is one extra pause after a data bit 0, whether that bit was coded Y or Z. Only "Z after Y" was dropped before, so every frame ending in the bits 0 0 failed (e.g. the card's SELECT AID, an all-zero command).
  * **Frame size:** frames are up to 260 bytes (FSD/FSC 256). Before, the card buffer held 4096 windows (56 bytes) and cut the card's 64-byte blocks.
  * `test/test_frames_a.c` encodes 300 random reader and card frames (3 to 256 bytes) into the window stream and checks every byte; the old decoder fails 220 of them.
  * Result without an earth connection: 22 of 22 C-APDUs and R-APDUs (chained answers of 101 bytes included), 90 of 90 reader and 90 of 90 card frames CRC ok.
* **B reader:** the frame starts with a falling edge, the SOF low must last about 10 to 12 etu, the first falling edge after it starts the first character; characters (start 0, 8 data bits LSB first,
  stop 1) are sampled in the middle of every etu from the edge list; the frame ends at the rising edge after an EOF low of at least 9 etu.
* **B tag:** SOF = at least 9 zeros and 2 ones in the ETU stream, then characters; a stop bit of 0 ends the frame. CRC_B is checked for both.
* Flags: CRC ok, parity error, short frame, framing error, truncated.

## Tests (host, `firmware/test`)

`model/fw_vectors.py` builds complete transactions (A: REQA/ATQA, anticollision, SELECT/SAK with CRC, HLTA; B: REQB/ATQB, ATTRIB/answer with CRC) through the signal chain model, the detector models
and the packer, and writes the FIFO word streams and the expected frames. `test_proto.c` feeds them to the decoders: **A 7 of 7 frames, B 4 of 4 frames, all CRCs ok** (2026-11-14).
These vectors have no noise on the word level beyond what the models produce, no bit errors, and one transaction type each: not a robustness test.

## Open problems

1. **SPI throughput in type A mode (solved; runs on the board).** The type A stream is at most 121 k words/s (7 windows per word) during activity and almost nothing in idle periods (idle suppression).
   The SPI logic of the FPGA now runs from the 108.48 MHz PLL clock, SCK up to about 12 MHz: 8 MHz = 500 k words/s, four times the peak rate. The per-word blocking SDK calls were too slow at that rate (about 2 us per word); `fpga_fifo_begin()` / `fpga_fifo_end()` in `fpga_if.c` now read a burst of up to 256 words with two DMA channels (TX sends zeros, RX fills the buffer, back to back at 8 MHz) and the main loop decodes the previous burst while the next one runs (two buffers; no other SPI access while a burst is open). On the board a SPI FIFO pop bug was found and fixed (see `gateware/README.md`, sniffer fixes). The register 7 / IRQ level is fixed at 32 words. Details and the timing margin of the fast domain: `gateware/README.md`.
2. **Time base (implemented 2026-11-16, host-tested).** The FPGA counts the samples of its own 13.56 MHz oscillator (Y1, it runs without a field) from the moment the detectors are started; type A (16-sample windows) and type B (sample times) share this origin to within one window plus the detector latencies. Every run (the start command and every re-arm after a gain change) gets an *epoch* in the decoders: the host time of the SPI write that restarted the detectors, in samples (`pf_us_to_samples(time_us_64())`, 13.56 samples per microsecond, zero = boot of the RP2040). Frame times (`pf_frame_t.t`, 64 bit, the 32 bit value would wrap after 316 s) are `epoch + time in the run`, so type A and B frames and consecutive runs line up on one axis. Before a re-arm the firmware decodes the last burst and the rest of the FIFO and finishes the pending frames (old epoch), then writes re-arm + flush so that no words of the old run reach the new time base (a few ms of data around a gain change are lost). Accuracy: one sample inside a run; between runs about the host timer (30 ppm of the elapsed time, relative to the 13.56 MHz oscillator) plus the delay of the SPI write (a few us). `test/test_proto.c` checks that a second run with an epoch above 2^32 shifts every frame time by exactly the epoch (type A, type B, dual).
3. **FPGA loading (works on the board):** passive serial with MSEL 000 as in the Cyclone III handbook; every byte of the stored `.rbf` has to be sent bit-reversed again (MSB first), `fpga_configure()` does this (see `docs/card-emulation.md`, first hardware results); the bitstream (335064 bytes, uncompressed, about 16 % of the 2 MB flash) is linked into the firmware.
4. **USB (runs on the board, protocol version 2):** the device is operated only through a binary protocol on one CDC port (COBS framing, CRC-16, commands with responses, frame / APDU / gain / overflow events), specified in `docs/usb-protocol.md`; C implementation `firmware/usbproto`, Python tools with PCAP export for Wireshark in `tools/nfcwhisper`. No text console any more. USB VID 0x2E8A, PID 0x119B (requested from Raspberry Pi, not confirmed yet).
5. **Resource limit:** solved by the move to the AG10KL144 (about 4800 of 10960 LUTs in version 10; the 2K device was at 84 %).
6. **Decoders with real signals:** type A was tuned with real recordings (erasure repair by parity, alignment search, glitch restart, reader end of frame; `test/test_frames_a.c` with 300 frames up to 256 bytes). Type B has not seen real signals yet.

## Dual mode (gateware version 6)

Control register bit 4 (`CTRL_DUAL`, console command `d`; bit 5 `CTRL_AUTO` with command `D` additionally mutes the tag side of the protocol that is not on the air, see `gateware/README.md`) makes the FPGA send the type A and the type B words in one FIFO stream. Both word formats are unchanged; a marker word precedes every change of the stream
(`0xF000` = type A words follow, `0xF001` = type B words follow). `dual_feed_word()` in `firmware/proto` splits the stream and feeds the two decoders (words before the first marker are dropped; call `dual_reset()` whenever the FIFO is flushed or the
detectors are started, because the FPGA sends a marker first again). Load estimate (not measured): the type A stream is the heavy one, up to about 121 k words per second (about 240 kB/s) while there is activity, 150 to 300 cycles per word
on the Cortex-M0+ (about 14 to 28 % of one core at 133 MHz); the type B stream is a few thousand words per second. The SPI link at 8 MHz carries about 1 MB/s raw, so the total stays well below it. In dual mode both streams contain noise from the other protocol
(the type A packer reports the BPSK subcarrier of a type B tag as activity, the type B detector reports type A pauses as edges); use the evidence counters (registers 11 to 13) and the frame checks (CRC, parity) to ignore the stream without valid frames.

