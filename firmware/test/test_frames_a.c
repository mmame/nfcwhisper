/* Host test of the type A decoder with synthetic window streams: random reader frames (Miller, 1..256 bytes incl. CRC_A) and card frames
   (Manchester, 1..256 bytes), each must come out byte for byte with a correct CRC. Covers the end of a reader frame after the bits 0 0 (wrongly
   decoded before 2026-12-03) and card frames longer than 56 bytes (cut before). Build: gcc -O2 -Wall -Wextra -I../proto test_frames_a.c ../proto/proto.c */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "proto.h"

static a_dec_t dec;
static uint8_t want[300]; static unsigned want_len; static int want_dir, got, bad;
static void cb(const pf_frame_t *f, void *u)
{
    (void)u;
    if (f->dir != want_dir || f->len != want_len || memcmp(f->data, want, want_len) || !(f->flags & FL_CRC_OK)) {
        bad++; printf("  mismatch: dir %d len %u (want %u) flags %02x\n", f->dir, f->len, want_len, f->flags);
    } else got++;
}
/* window stream: one reader bit (1 = carrier) and one tag bit per window, packed into type 00 words of 7 windows */
static uint8_t rw[40000], tw[40000]; static unsigned nw;
static void win(int carrier, int tick) { rw[nw] = (uint8_t)carrier; tw[nw] = (uint8_t)tick; nw++; }
static void flush_words(void)
{
    while (nw % 7) win(1, 0);
    for (unsigned i = 0; i < nw; i += 7) {
        uint16_t w = 0;
        for (int j = 0; j < 7; j++) w |= (uint16_t)((rw[i + j] << (7 + 6 - j)) | (tw[i + j] << (6 - j)));
        a_feed_word(&dec, w);
    }
    nw = 0;
}
static unsigned make_frame(uint8_t *b, unsigned n) { for (unsigned i = 0; i < n - 2; i++) b[i] = (uint8_t)rand(); uint16_t c = crc_a(b, n - 2); b[n - 2] = (uint8_t)c; b[n - 1] = (uint8_t)(c >> 8); return n; }
static unsigned to_bits(const uint8_t *b, unsigned n, uint8_t *bits)
{
    unsigned k = 0;
    for (unsigned i = 0; i < n; i++) { unsigned ones = 0; for (int j = 0; j < 8; j++) { bits[k] = (b[i] >> j) & 1; ones += bits[k++]; } bits[k++] = !(ones & 1); }
    return k;
}
static void reader_frame(const uint8_t *b, unsigned n)
{
    static uint8_t bits[3000]; unsigned nb = to_bits(b, n, bits);
    /* Miller: SOF = Z; 1 = X (pause at 4 windows); 0 after 0 (or after SOF) = Z (pause at 0), 0 after 1 = Y; EOF = logic 0 then Y. Pause = 2 windows low. */
    int prev = 0;
    for (unsigned k = 0; k <= nb + 1; k++) {
        int bit = (k == 0) ? 0 : (k <= nb ? bits[k - 1] : 0); int letter;     /* k = 0: SOF (Z), k = nb + 1: EOF logic 0 */
        if (k == 0) letter = 1; else if (bit) letter = 2; else letter = prev ? 0 : 1;
        for (int w = 0; w < 8; w++) win(!((letter == 1 && w < 2) || (letter == 2 && (w == 4 || w == 5))), 0);
        prev = (k == 0) ? 0 : bit;
    }
    for (int w = 0; w < 80; w++) win(1, 0);
}
static void tag_frame(const uint8_t *b, unsigned n)
{
    static uint8_t bits[3000]; unsigned nb = to_bits(b, n, bits);
    /* Manchester at 8 windows per bit: 1 = ticks in the first half, 0 = second half; SOF = 1; a tick missing now and then (10 %) */
    for (unsigned k = 0; k <= nb; k++) {
        int bit = (k == 0) ? 1 : bits[k - 1];
        for (int w = 0; w < 8; w++) win(1, ((w < 4) == (bit == 1)) && (rand() % 10 != 0));
    }
    for (int w = 0; w < 80; w++) win(1, 0);
}
int main(void)
{
    a_init(&dec, cb, NULL); srand(1);
    int nr = 0, nt = 0;
    for (int i = 0; i < 300; i++) {
        unsigned n = (i < 40) ? 3 + (unsigned)i : 3 + (unsigned)(rand() % 254);
        want_len = make_frame(want, n);
        if (i % 2 == 0) { want_dir = DIR_READER; reader_frame(want, n); nr++; } else { want_dir = DIR_TAG; tag_frame(want, n); nt++; }
        flush_words();
    }
    printf("type A frames: %d reader + %d card, %d decoded correctly, %d wrong, %d missing\n", nr, nt, got, bad, nr + nt - got - bad);
    int err = got != nr + nt;
    printf("%s\n", err ? "FAIL" : "PASS");
    return err;
}
