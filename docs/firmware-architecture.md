# RP2040 firmware: architecture sketch

## Data flow

```
 coil -> analog -> MS9280 -> AGRV2KL48 (detectors, packer, FIFO 512 x 16 bit) --SPI0 (GPIO16..19, IRQ GPIO20)--> RP2040
 RP2040: fpga_if (SPI, registers) -> word stream -> proto (A / B decoders) -> frames -> USB CDC text lines (later: binary vendor protocol, PCAP-like export)
         RSSI (GPIO29, ADC3) + FPGA register 9/10 -> agc -> GAIN_A / GAIN_B (GPIO0/1) -> re-arm + thresholds after a gain change
         NRST (GPIO26), TMS/TCK (GPIO22/21): programming/debug link of the AGRV2KL48 (an external DAP-Link/J-Link is the documented way; the RP2040 as programmer is not verified)
```

## SPI protocol (gateware/rtl/spi_slave.v)

16-bit words, mode 0, MSB first, CS low for a whole transaction. First word = command: `00..` FIFO read (all following words are FIFO words, 0 if empty), `01aa aaaa ----`
register read (next word = value), `10aa aaaa dddddddd` register write. The FPGA samples SCK with its 13.56 MHz clock, so SCK must stay below about 2.2 MHz (firmware: 2 MHz).
Registers: `firmware/app/fpga_if.h` (ctrl, margin, FIFO level, id 0xA5, pause thresholds, IRQ level, version 2, activity/seq, clip count).

## Word formats (gateware/rtl/event_pack.v)

* **Mode A:** `{type[1:0], payload[13:0]}`: type 00 = **7 windows** `{reader[6:0], tag[6:0]}` (oldest window in the MSB; per 16-sample window one reader bit, 1 = carrier present, and one tag bit = subcarrier seen);
  type 01 = **gap** of `count` idle windows (carrier present, no subcarrier) that the FPGA did not send. Idle suppression: the first 5 idle groups after activity are sent normally (the decoders need
  the silence to see the end of a frame), further idle groups are only counted and announced by one gap word before the next group with activity (or after 16380 windows). Time = window index
  (data word = 7 windows, gap word = count windows) * 16 samples, valid as long as the FIFO did not overflow (register 3 bit 7). Model: `model/apack.py`.
* **Mode B:** `{type[2:0], payload[12:0]}`: 000 sync (payload = n[14:2], at n = 0 and every 4096 samples), 010/011 reader edge falling/rising (time modulo 8192), 100 tag SOF (window index modulo 512 times 16),
  101 eight tag ETU decisions, 110 end of the tag frame (bit count, remaining bits). The decoder places the 13-bit times within -4096 .. +4095 of the last sync time.

## Decoders (`firmware/proto/proto.c`)

* **A reader:** pause detection on the per-window carrier bit; the first pause is the start (Z), the pauses of the later bit periods (8 windows each) are classified as Z (start of the period) or X (middle);
  Y = no pause. Bits: X = 1, Y/Z = 0; the end of communication (logic 0 + Y) is resolved by trying both readings and keeping the one with valid length (7 bits = short frame, else 9 bits per byte) and
  odd parity. The ambiguity (Z after Y as data or as end marker) cannot be resolved by the signal alone, the byte/parity structure decides.
* **A tag:** Manchester at 8 windows per bit; the grid starts at the first window with subcarrier; half bit = at least 2 of 4 windows; SOF = first half only; both halves empty = end.
* **B reader:** the frame starts with a falling edge, the SOF low must last about 10 to 12 etu, the first falling edge after it starts the first character; characters (start 0, 8 data bits LSB first,
  stop 1) are sampled in the middle of every etu from the edge list; the frame ends at the rising edge after an EOF low of at least 9 etu.
* **B tag:** SOF = at least 9 zeros and 2 ones in the ETU stream, then characters; a stop bit of 0 ends the frame. CRC_B is checked for both.
* Flags: CRC ok, parity error, short frame, framing error, truncated.

## Tests (host, `firmware/test`)

`model/fw_vectors.py` builds complete transactions (A: REQA/ATQA, anticollision, SELECT/SAK with CRC, HLTA; B: REQB/ATQB, ATTRIB/answer with CRC) through the signal chain model, the detector models
and the packer, and writes the FIFO word streams and the expected frames. `test_proto.c` feeds them to the decoders: **A 7 of 7 frames, B 4 of 4 frames, all CRCs ok** (2026-11-14).
These vectors have no noise on the word level beyond what the models produce, no bit errors, and one transaction type each: not a robustness test.

## Open problems

1. **SPI throughput in type A mode (reduced, not solved).** Without suppression the stream was 105.9 k words/s = 1.69 Mbit/s against 2 Mbit/s of SCK. Idle suppression (done, gateware version 2) removes the
   idle periods: in the test transactions the word count fell from 353 to 334 for a dense sequence of four transactions with short gaps and from 119 to 46 for a single REQA/ATQA exchange, and a
   completely idle field produces 6 words for 300000 samples. During activity the rate is now 121 k words/s (7 windows per word) = 1.94 Mbit/s, i.e. about the capacity of a 2 MHz SCK: bursts have to be absorbed by the FIFO
   (512 words = 4.2 ms of continuous activity; a long frame of 256 bytes lasts about 20 ms and would overflow it unless the SPI keeps up). Still needed: DMA reads in `fpga_if.c`, and for margin a faster SCK
   (the SPI logic from the PLL clock, with a clock domain crossing) or a denser word for activity.
2. **Time base:** type A has none, type B restarts at 0 when the detectors are re-armed (gain change); the firmware has to add an epoch offset. A common time base would help to correlate A and B or to log.
3. **Pins:** the NRST/programming pins (GPIO21/22/26) are untested; the RP2040 as programmer needs an AGM-compatible debug protocol (not known).
4. **USB:** only a text console is sketched; a binary protocol with frame records, config commands and a PCAP/Wireshark export are still to be defined.
5. **Resource limit:** the AGRV2KL48 is at 80 % of its LUTs; idle suppression or a faster SPI clock in the gateware needs LUTs (a few tens).
6. The decoders were tested with the model's signals only: tolerances (window grid jitter of one window, merged pauses, tag SOF alignment) have to be checked with real recordings.
