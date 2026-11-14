/* Host test of the protocol decoders against the vectors from model/fw_vectors.py (word streams of complete transactions + expected frames).
 * Build: gcc -O2 -Wall -Wextra -I../proto test_proto.c ../proto/proto.c -o test_proto && ./test_proto vectors */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "proto.h"

typedef struct { char dir; unsigned nbits, len; uint8_t data[PF_MAXBYTES]; } exp_t;
static exp_t expv[64]; static unsigned nexp;
static unsigned got_n, errors;

static void on_frame(const pf_frame_t *f, void *user)
{
    (void)user;
    char dir = f->dir == DIR_READER ? 'R' : 'T';
    printf("  %c t=%-8u nbits=%-3u flags=0x%02x :", dir, (unsigned)f->t, f->nbits, f->flags);
    for (unsigned i = 0; i < f->len; i++) printf(" %02x", f->data[i]);
    printf("%s\n", (f->flags & FL_CRC_OK) ? "  [CRC ok]" : "");
    if (got_n < nexp) {
        const exp_t *e = &expv[got_n];
        if (e->dir != dir || e->nbits != f->nbits || e->len != f->len || memcmp(e->data, f->data, f->len) != 0) { printf("    ^^ MISMATCH with expected frame %u\n", got_n); errors++; }
    } else { printf("    ^^ unexpected extra frame\n"); errors++; }
    got_n++;
}

static void load_expected(const char *path)
{
    FILE *fp = fopen(path, "r"); char line[512]; nexp = 0;
    if (!fp) { perror(path); exit(2); }
    while (fgets(line, sizeof line, fp) && nexp < 64) {
        exp_t *e = &expv[nexp]; char *p = line + 1; e->dir = line[0]; e->len = 0;
        e->nbits = (unsigned)strtoul(p, &p, 10);
        while (*p) { char *q; unsigned v = (unsigned)strtoul(p, &q, 16); if (q == p) break; e->data[e->len++] = (uint8_t)v; p = q; }
        nexp++;
    }
    fclose(fp);
}

static int run(const char *dir, const char *name, int is_b)
{
    char path[512]; unsigned w; FILE *fp;
    snprintf(path, sizeof path, "%s/%s_expected.txt", dir, name); load_expected(path);
    snprintf(path, sizeof path, "%s/%s_words.hex", dir, name); fp = fopen(path, "r"); if (!fp) { perror(path); return 1; }
    static a_dec_t ad; static b_dec_t bd; got_n = 0; errors = 0;
    printf("type %s: %u expected frames\n", is_b ? "B" : "A", nexp);
    if (is_b) { b_init(&bd, on_frame, NULL); b_reset_time(&bd); } else a_init(&ad, on_frame, NULL);
    while (fscanf(fp, "%x", &w) == 1) { if (is_b) b_feed_word(&bd, (uint16_t)w); else a_feed_word(&ad, (uint16_t)w); }
    if (is_b) b_flush(&bd); else a_flush(&ad);
    fclose(fp);
    if (got_n != nexp) { printf("  frame count %u, expected %u\n", got_n, nexp); errors++; }
    printf("  -> %s (%u errors)\n", errors ? "FAIL" : "PASS", errors);
    return errors != 0;
}

int main(int argc, char **argv)
{
    const char *dir = argc > 1 ? argv[1] : "vectors";
    uint8_t t1[] = { 0x50, 0x00 }, t2[] = { 0x05, 0x00, 0x00 };
    printf("CRC_A(50 00) = %04x (cd57), CRC_B(05 00 00) = %04x (ff71)\n", crc_a(t1, 2), crc_b(t2, 3));
    int rc = (crc_a(t1, 2) != 0xcd57) + (crc_b(t2, 3) != 0xff71);
    rc += run(dir, "a", 0);
    rc += run(dir, "b", 1);
    return rc;
}
