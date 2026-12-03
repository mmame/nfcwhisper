/* USB protocol of NFCwhisper (binary only, over one CDC serial port), see docs/usb-protocol.md. Portable C99, no SDK dependency: runs on the RP2040 and in the host tests.
 * Packet on the wire: COBS( type | payload | crc16 ) followed by one 0x00 byte. crc16 = CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over type and payload, low byte first. Own code. */
#ifndef USBPROTO_H
#define USBPROTO_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

#define UP_VERSION      2                     /* 2 (2026-12-03): FRAME len u16 (frames up to 260 bytes) */
#define UP_MAX_PAYLOAD  1200                  /* longest payload of a packet (a C-APDU / R-APDU of the ISO-DEP engine is at most 1100 bytes) */
#define UP_MAX_WIRE     (UP_MAX_PAYLOAD + 3 + (UP_MAX_PAYLOAD + 3) / 254 + 3)    /* worst case size of an encoded packet incl. the delimiter */

/* packet types: commands 0x01..0x3F (host -> device), responses = command | 0x80 (device -> host), events 0x40..0x7F (device -> host) */
enum {
    UP_CMD_INFO = 0x01, UP_CMD_START = 0x02, UP_CMD_STOP = 0x03, UP_CMD_STATUS = 0x04, UP_CMD_SET = 0x05, UP_CMD_BOOTSEL = 0x06, UP_CMD_FPGA_CFG = 0x07,
    UP_CMD_REG_READ = 0x10, UP_CMD_REG_WRITE = 0x11, UP_CMD_CAP_READ = 0x12,
    UP_CMD_EMU_START = 0x20, UP_CMD_EMU_STOP = 0x21, UP_CMD_EMU_RESPONSE = 0x22, UP_CMD_EMU_TRACE = 0x23,
    UP_RSP_FLAG = 0x80,
    UP_EVT_FRAME = 0x40, UP_EVT_EMU_APDU = 0x41, UP_EVT_EMU_STATE = 0x42, UP_EVT_GAIN = 0x43, UP_EVT_OVERFLOW = 0x44, UP_EVT_TEXT = 0x45, UP_EVT_EMU_TRACE = 0x46
};
/* response status */
enum { UP_OK = 0, UP_ERR_ARG = 1, UP_ERR_STATE = 2, UP_ERR_UNSUPPORTED = 3, UP_ERR_HW = 4 };
/* START / SET */
enum { UP_MODE_A = 0, UP_MODE_B = 1, UP_MODE_DUAL = 2, UP_MODE_DUAL_AUTO = 3 };
enum { UP_FLAG_OS2 = 1, UP_FLAG_OS3 = 2, UP_FLAG_DETUNE = 4 };
#define UP_GAIN_AUTO 0xFF
/* UP_EVT_EMU_STATE */
enum { UP_EMU_FIELD_OFF = 0, UP_EMU_FIELD_ON = 1, UP_EMU_DESELECTED = 2 };
/* feature bits of the INFO response */
enum { UP_FEAT_A = 1, UP_FEAT_B = 2, UP_FEAT_DUAL = 4, UP_FEAT_EMU = 8, UP_FEAT_OS2 = 16, UP_FEAT_OS3 = 32, UP_FEAT_DETUNE = 64, UP_FEAT_BOOTSEL = 128 };

uint16_t up_crc16(const uint8_t *d, size_t n);
size_t   up_cobs_encode(const uint8_t *in, size_t n, uint8_t *out);          /* out needs n + n / 254 + 1 bytes; returns the encoded length (no delimiter) */
int      up_cobs_decode(const uint8_t *in, size_t n, uint8_t *out);          /* returns the decoded length or -1 (zero byte inside, truncated block) */
/* builds the wire form of one packet (type, payload, crc, COBS, delimiter) into out (UP_MAX_WIRE bytes); returns its length, 0 if the payload is too long */
size_t   up_pack(uint8_t type, const uint8_t *payload, size_t n, uint8_t *out);

static inline void up_put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void up_put32(uint8_t *p, uint32_t v) { up_put16(p, (uint16_t)v); up_put16(p + 2, (uint16_t)(v >> 16)); }
static inline void up_put64(uint8_t *p, uint64_t v) { up_put32(p, (uint32_t)v); up_put32(p + 4, (uint32_t)(v >> 32)); }
static inline uint16_t up_get16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }

/* receiver: feed the bytes of the serial port one by one; up_rx_feed() returns true when a complete packet with a valid CRC is available in rx->type / rx->payload / rx->len
 * (valid until the next call). Packets with a bad CRC or length are dropped and counted in rx->bad. */
typedef struct {
    uint8_t  buf[UP_MAX_PAYLOAD + 3 + (UP_MAX_PAYLOAD + 3) / 254 + 2];
    size_t   n;
    bool     overflow;
    uint8_t  dec[UP_MAX_PAYLOAD + 3];
    uint8_t  type; uint8_t *payload; size_t len;
    uint32_t bad;
} up_rx_t;
void up_rx_init(up_rx_t *rx);
bool up_rx_feed(up_rx_t *rx, uint8_t byte);

/* frame event payload: t u64 (samples of 13.56 MHz on the common time base), dir u8 (0 reader, 1 tag), type u8 (0 A, 1 B), flags u8 (proto.h FL_*), nbits u16, len u8, data[len] */
size_t up_frame_payload(uint8_t *out, uint64_t t, uint8_t dir, uint8_t type, uint8_t flags, uint16_t nbits, const uint8_t *data, unsigned len);
#endif
