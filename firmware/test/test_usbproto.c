/* Host test of the USB protocol framing (firmware/usbproto). Build: gcc -O2 -Wall -Wextra -I../usbproto test_usbproto.c ../usbproto/usbproto.c -o test_usbproto && ./test_usbproto
 * `./test_usbproto --emit` prints "type payload-hex wire-hex" lines (also used by tools/nfcwhisper/tests to check that the Python side produces the same bytes). */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "usbproto.h"

static unsigned long long lcg = 12345;
static unsigned rnd(void) { lcg = lcg * 6364136223846793005ull + 1442695040888963407ull; return (unsigned)(lcg >> 33); }
static unsigned errors;
#define CHECK(c, ...) do { if (!(c)) { errors++; printf("FAIL line %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void make(uint8_t *p, size_t n, int mode)           /* mode 0 random, 1 all zero, 2 no zero, 3 sparse zeros */
{
    for (size_t i = 0; i < n; i++) {
        if (mode == 0) p[i] = (uint8_t)rnd();
        else if (mode == 1) p[i] = 0;
        else if (mode == 2) p[i] = (uint8_t)(1 + rnd() % 255);
        else p[i] = (rnd() % 50 == 0) ? 0 : (uint8_t)(1 + rnd() % 255);
    }
}

static void hex(const uint8_t *p, size_t n) { for (size_t i = 0; i < n; i++) printf("%02x", p[i]); }

int main(int argc, char **argv)
{
    static uint8_t pl[UP_MAX_PAYLOAD], wire[UP_MAX_WIRE], back[UP_MAX_PAYLOAD + 8];
    if (argc > 1 && strcmp(argv[1], "--emit") == 0) {
        size_t sizes[] = { 0, 1, 2, 3, 10, 100, 250, 251, 252, 253, 254, 255, 256, 300, 508, 509, 510, 511, 512, 1100, 1200 };
        for (unsigned s = 0; s < sizeof sizes / sizeof *sizes; s++)
            for (int mode = 0; mode < 4; mode++) {
                make(pl, sizes[s], mode); uint8_t type = (uint8_t)(0x01 + (s * 7 + mode) % 0x7E);
                size_t w = up_pack(type, pl, sizes[s], wire);
                printf("%02x ", type); hex(pl, sizes[s]); printf(" "); hex(wire, w); printf("\n");
            }
        return 0;
    }
    /* known CRC (CRC-16/CCITT-FALSE of "123456789" = 0x29B1) */
    CHECK(up_crc16((const uint8_t *)"123456789", 9) == 0x29B1, "crc");
    /* COBS examples from the specification of the algorithm */
    { uint8_t in[] = { 0x00 }, out[8]; size_t n = up_cobs_encode(in, 1, out); CHECK(n == 2 && out[0] == 1 && out[1] == 1, "cobs 00"); }
    { uint8_t in[] = { 0x11, 0x22, 0x00, 0x33 }, out[8]; size_t n = up_cobs_encode(in, 4, out); CHECK(n == 5 && out[0] == 3 && out[1] == 0x11 && out[2] == 0x22 && out[3] == 2 && out[4] == 0x33, "cobs 1122 00 33"); }
    /* round trips over sizes and patterns, receiver fed byte by byte, several packets back to back */
    up_rx_t rx; up_rx_init(&rx); unsigned good = 0;
    for (unsigned s = 0; s <= UP_MAX_PAYLOAD; s += (s < 600 ? 1 : 7))
        for (int mode = 0; mode < 4; mode++) {
            make(pl, s, mode); uint8_t type = (uint8_t)(rnd() & 0xFF);
            size_t w = up_pack(type, pl, s, wire);
            CHECK(w > 0 && w <= UP_MAX_WIRE, "size %u wire %zu", s, w);
            CHECK(memchr(wire, 0, w - 1) == NULL && wire[w - 1] == 0, "zero inside the encoded packet, size %u", s);
            int got = 0;
            for (size_t i = 0; i < w; i++) if (up_rx_feed(&rx, wire[i])) { got++; CHECK(i == w - 1, "early"); CHECK(rx.type == type && rx.len == s && memcmp(rx.payload, pl, s) == 0, "content, size %u mode %d", s, mode); }
            CHECK(got == 1, "size %u mode %d: %d packets", s, mode, got); good += got;
        }
    CHECK(up_pack(1, pl, UP_MAX_PAYLOAD + 1, wire) == 0, "too long accepted");
    /* damaged packets must be dropped and the receiver must resynchronise */
    unsigned bad0 = rx.bad;
    for (int k = 0; k < 2000; k++) {
        size_t s = rnd() % 60; make(pl, s, 3);
        size_t w = up_pack(0x40, pl, s, wire);
        size_t at = rnd() % (w - 1);                                 /* flip one bit somewhere before the delimiter */
        uint8_t v = (uint8_t)(wire[at] ^ (1u << (rnd() % 8)));
        wire[at] = v;
        int got = 0;
        for (size_t i = 0; i < w; i++) if (up_rx_feed(&rx, wire[i])) got++;
        if (v == 0) { /* a flipped bit made a new delimiter: the two halves are dropped too (count may differ), only check that the next packet is fine */ }
        else CHECK(got == 0, "damaged packet accepted (size %zu at %zu)", s, at);
        make(pl, 5, 2); size_t w2 = up_pack(0x41, pl, 5, back); got = 0;
        for (size_t i = 0; i < w2; i++) if (up_rx_feed(&rx, back[i])) got++;
        CHECK(got == 1 && rx.type == 0x41, "no resync after damage");
    }
    CHECK(rx.bad > bad0, "bad counter");
    /* garbage without delimiter longer than the buffer, then a good packet */
    for (int i = 0; i < 3000; i++) up_rx_feed(&rx, 0x55);
    up_rx_feed(&rx, 0);
    { make(pl, 20, 0); size_t w = up_pack(0x42, pl, 20, wire); int got = 0; for (size_t i = 0; i < w; i++) if (up_rx_feed(&rx, wire[i])) got++; CHECK(got == 1, "after overflow"); }
    /* frame payload */
    { uint8_t d[3] = { 0x26 }, p[32]; size_t n = up_frame_payload(p, 0x0102030405060708ull, 1, 0, 0x21, 7, d, 1);
      CHECK(n == 16 && p[0] == 8 && p[7] == 1 && p[8] == 1 && p[9] == 0 && p[10] == 0x21 && p[11] == 7 && p[12] == 0 && p[13] == 1 && p[14] == 0 && p[15] == 0x26, "frame payload"); }
    printf("usbproto: %u packets round-tripped, %u error(s)\n", good, errors);
    return errors != 0;
}
