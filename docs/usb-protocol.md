# NFCwhisper USB protocol (version 2)

The device is operated only through tools; there is no text console. It shows up as one USB CDC serial port (virtual COM port). All data are binary packets.

## USB identification

| | |
|---|---|
| Vendor ID | `0x2E8A` (Raspberry Pi) |
| Product ID | `0x119B` (**requested from Raspberry Pi, not confirmed yet**, see https://github.com/raspberrypi/usb-pid; until the assignment it may still change. Set `NFCWHISPER_USB_PID` in `firmware/app/CMakeLists.txt` and `USB_PID` in `tools/nfcwhisper/nfcwhisper/device.py`. Firmware before 2026-12-03 used the placeholder `0x117A`, which belongs to another product; the host tool does not look for it (on Windows the product string is not visible either), so update such a board once with `nfcwhisper --port COMx flash ...`) |
| Manufacturer / product string | `NFCwhisper` / `NFCwhisper` |
| Serial number string | unique ID of the RP2040 flash chip (16 hex digits) |

Tools find the device by VID/PID (and the product string); the baud rate setting of the port is ignored.

## Framing

```
packet on the wire = COBS( type | payload | crc16 ) , 0x00
```

* `type`: 1 byte; `payload`: 0 to 1200 bytes; `crc16`: CRC-16/CCITT-FALSE (polynomial 0x1021, initial value 0xFFFF, no reflection, no final XOR) over `type` and `payload`, **low byte first**.
* COBS (consistent overhead byte stuffing) removes all zero bytes from the data, so the zero byte is an unambiguous packet delimiter. A receiver that loses sync (or starts in the middle of a packet) discards bytes up to the next zero byte. Empty packets (two zero bytes in a row) are ignored. Packets with a bad CRC are dropped.
* All multi-byte numbers are **little endian**.
* Reference code: `firmware/usbproto/usbproto.c` (C) and `tools/nfcwhisper/nfcwhisper/protocol.py` (Python); the two are checked against each other (`tools/nfcwhisper/tests`).

## Packet types

* `0x01..0x3F` commands (host to device): payload = `request id (u8)` followed by the arguments.
* `command | 0x80` responses (device to host): payload = `request id (u8)`, `status (u8)`, then the data. The id is copied from the request.
* `0x40..0x7F` events (device to host), without id, at any time while a measurement or an emulation runs.

Status codes: 0 OK, 1 bad argument, 2 wrong state, 3 not supported, 4 hardware error (FPGA not answering).

## Commands

| Cmd | Name | Arguments | Response data |
|---|---|---|---|
| `0x01` | INFO | - | `protocol version u8` (2; version 1 had `len u8` in FRAME), `firmware version u16` (major in the high byte), `FPGA id u8` (0xA5), `FPGA gateware version u8`, `features u32` (bit0 type A, 1 type B, 2 dual, 3 card emulation, 4 oversampling x2, 5 x3, 6 detune switch, 7 bootloader command), `board id` (8 bytes, unique ID of the flash chip) |
| `0x02` | START | `mode u8` (0 A, 1 B, 2 dual, 3 dual with automatic choice of the tag side), `flags u8` (bit0 oversampling x2, bit1 x3 (needs bit0), bit2 detune switch), `gain u8` (0..3 fixed gain index, `0xFF` automatic gain control) | - |
| `0x03` | STOP | - | - |
| `0x04` | STATUS | - | `state u8` (0 idle, 1 sniffing, 2 emulating), `mode u8`, `flags u8`, `gain u8`, `agc u8`, `fifo level u16`, `overflows u32` (number of FPGA FIFO overflows since START), `frames u32` (frame events since START), `protocol flags u8` (FPGA register 11), `A evidence u8`, `B evidence u8`, `gain lines u8` (register 15), `clip u8`, `rssi u16` (12 bit ADC value of the RSSI pin) |
| `0x05` | SET | `flags u8`, `gain u8` (as in START), while sniffing: changes the settings and restarts the detectors (re-arm; times stay continuous) | - |
| `0x06` | BOOTSEL | - | - (the device answers, then reboots into the ROM USB bootloader: `RPI-RP2` drive + PICOBOOT, the activity LED lights; works even if the FPGA did not configure). Feature bit 7. Also available: the Pico SDK's 1200 baud touch on the CDC port (handled in the USB interrupt, works while the main loop is busy) |
| `0x10` | REG_READ | `address u8` | `value u8` (FPGA register, `firmware/app/fpga_if.h`) |
| `0x11` | REG_WRITE | `address u8`, `value u8` | - |
| `0x12` | CAP_READ | `start u16`, `count u16` (at most 500) | `count` x `u16` (little endian, 10 bit samples) of the debug sample capture memory of the FPGA (registers 32..37, 40..42, `gateware/rtl/sample_cap.v`): one request instead of 4 register accesses per sample. Debug only |
| `0x20` | EMU_START | `uid length u8` (4 or 7), `uid[7]` (unused bytes 0), `atqa u16` (as sent on the air, low byte first; 0 = default for the UID length: 0x0004 for 4 bytes, 0x0044 for 7), `sak u8` (default 0x20), `reserved u8` (0) | - |
| `0x21` | EMU_STOP | - | - |
| `0x22` | EMU_RESPONSE | R-APDU bytes (including SW1 SW2), up to 1100 bytes | - (status 2 if no command is pending) |

START while a measurement or an emulation is running restarts it (the status after that is the new one). Commands that do not fit the state (EMU_RESPONSE while sniffing, ...) return status 2.

## Events

| Type | Name | Payload |
|---|---|---|
| `0x40` | FRAME | `t u64`, `dir u8` (0 reader to card, 1 card to reader), `type u8` (0 ISO 14443 A, 1 B), `flags u8`, `nbits u16`, `len u16`, `data[len]` |
| `0x41` | EMU_APDU | C-APDU from the reader (chained blocks are reassembled); answer it with EMU_RESPONSE |
| `0x42` | EMU_STATE | `state u8`: 0 reader field off, 1 reader field on, 2 deselected (the reader sent S(DESELECT)) |
| `0x43` | GAIN | `gain index u8`, `agc u8` (1 = automatic), `rssi u16`: the gain changed (AGC) |
| `0x44` | OVERFLOW | `overflows u32` (total since START): the FPGA FIFO overflowed, frames were lost; the firmware restarts the detectors (a new time epoch starts, times stay continuous) |
| `0x45` | TEXT | UTF-8 diagnostic text (no terminator), for tools to log |

* **Time `t`:** samples of the 13.56 MHz oscillator (13.56 per microsecond) since the boot of the RP2040, common to type A and B and continuous across re-arms (`docs/firmware-architecture.md`, open problem 2). 64 bit.
* **Frame flags:** bit0 CRC ok, bit1 parity error, bit2 short frame (7 bits), bit3 framing error, bit4 truncated, bit5 no CRC. `nbits` = number of data bits without parity or framing bits; `data` holds `len` bytes (the CRC bytes included); frames are up to 260 bytes long.
* Frame events are produced by the decoders in the firmware (`firmware/proto`); the type A decoder reports a frame after the carrier has been idle again, so events may come a few hundred microseconds after the frame itself (use `t`).

## Flow

1. The host opens the port and sends INFO (check the protocol version and the features).
2. START (sniffing) or EMU_START (card emulation); events follow.
3. STOP / EMU_STOP, or close the port: the firmware stops when the port is closed (DTR low).

Type A / B, dual mode and the card emulation are described in `docs/card-emulation.md` and `gateware/README.md`.
