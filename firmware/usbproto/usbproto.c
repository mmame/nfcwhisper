/* USB protocol of NFCwhisper: framing, CRC, receiver, see usbproto.h and docs/usb-protocol.md. Own code. */
#include "usbproto.h"
#include <string.h>

uint16_t up_crc16(const uint8_t *d, size_t n)
{
    uint16_t c = 0xFFFF;
    while (n--) { c ^= (uint16_t)(*d++ << 8); for (int i = 0; i < 8; i++) c = (c & 0x8000) ? (uint16_t)((c << 1) ^ 0x1021) : (uint16_t)(c << 1); }
    return c;
}

size_t up_cobs_encode(const uint8_t *in, size_t n, uint8_t *out)
{
    size_t o = 1, code_at = 0; uint8_t code = 1;
    for (size_t i = 0; i < n; i++) {
        if (in[i] == 0) { out[code_at] = code; code_at = o++; code = 1; }
        else { out[o++] = in[i]; if (++code == 0xFF) { out[code_at] = code; code_at = o++; code = 1; } }
    }
    out[code_at] = code;
    return o;
}

int up_cobs_decode(const uint8_t *in, size_t n, uint8_t *out)
{
    size_t i = 0, o = 0;
    while (i < n) {
        uint8_t code = in[i++];
        if (code == 0) return -1;
        for (uint8_t k = 1; k < code; k++) { if (i >= n || in[i] == 0) return -1; out[o++] = in[i++]; }
        if (code != 0xFF && i < n) out[o++] = 0;
    }
    return (int)o;
}

size_t up_pack(uint8_t type, const uint8_t *payload, size_t n, uint8_t *out)
{
    if (n > UP_MAX_PAYLOAD) return 0;
    uint8_t raw[UP_MAX_PAYLOAD + 3];
    raw[0] = type; if (n) memcpy(raw + 1, payload, n);
    uint16_t c = up_crc16(raw, n + 1);
    raw[n + 1] = (uint8_t)c; raw[n + 2] = (uint8_t)(c >> 8);
    size_t e = up_cobs_encode(raw, n + 3, out);
    out[e++] = 0;
    return e;
}

void up_rx_init(up_rx_t *rx) { memset(rx, 0, sizeof *rx); }

bool up_rx_feed(up_rx_t *rx, uint8_t b)
{
    if (b != 0) {
        if (rx->n < sizeof rx->buf) rx->buf[rx->n++] = b; else rx->overflow = true;
        return false;
    }
    size_t n = rx->n; bool ovf = rx->overflow;
    rx->n = 0; rx->overflow = false;
    if (n == 0) return false;                                  /* empty frame: delimiter after delimiter, ignore */
    if (ovf) { rx->bad++; return false; }
    int d = up_cobs_decode(rx->buf, n, rx->dec);
    if (d < 3 || (size_t)d > UP_MAX_PAYLOAD + 3) { rx->bad++; return false; }
    uint16_t c = up_crc16(rx->dec, (size_t)d - 2);
    if (c != up_get16(rx->dec + d - 2)) { rx->bad++; return false; }
    rx->type = rx->dec[0]; rx->payload = rx->dec + 1; rx->len = (size_t)d - 3;
    return true;
}

size_t up_frame_payload(uint8_t *out, uint64_t t, uint8_t dir, uint8_t type, uint8_t flags, uint16_t nbits, const uint8_t *data, unsigned len)
{
    up_put64(out, t); out[8] = dir; out[9] = type; out[10] = flags; up_put16(out + 11, nbits); up_put16(out + 13, (uint16_t)len);
    if (len) memcpy(out + 15, data, len);
    return 15u + len;
}
