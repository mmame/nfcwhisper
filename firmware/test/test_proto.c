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
    printf("  %c t=%-8llu nbits=%-3u flags=0x%02x :", dir, (unsigned long long)f->t, f->nbits, f->flags);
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
    if (is_b) { b_init(&bd, on_frame, NULL); b_reset_time(&bd, 0); } else a_init(&ad, on_frame, NULL);
    while (fscanf(fp, "%x", &w) == 1) { if (is_b) b_feed_word(&bd, (uint16_t)w); else a_feed_word(&ad, (uint16_t)w); }
    if (is_b) b_flush(&bd); else a_flush(&ad);
    fclose(fp);
    if (got_n != nexp) { printf("  frame count %u, expected %u\n", got_n, nexp); errors++; }
    printf("  -> %s (%u errors)\n", errors ? "FAIL" : "PASS", errors);
    return errors != 0;
}


/* ---- dual mode: the word streams of the two single mode vectors, cut into chunks of 3 (A) and 5 (B) words, each chunk preceded by a marker word. Both decoders must
 *      deliver exactly the frames of the single mode runs, in their own order. Words before the first marker must be dropped. ---- */
static exp_t expa[64], expb[64]; static unsigned na_exp, nb_exp, na_got, nb_got, dual_err;
static void cmp_frame(const pf_frame_t *f, const exp_t *e, unsigned nexp_, unsigned *got, const char *who)
{
    char dir = f->dir == DIR_READER ? 'R' : 'T';
    if (*got >= nexp_) { printf("  %s: unexpected extra frame\n", who); dual_err++; }
    else if (e[*got].dir != dir || e[*got].nbits != f->nbits || e[*got].len != f->len || memcmp(e[*got].data, f->data, f->len) != 0) { printf("  %s: frame %u differs\n", who, *got); dual_err++; }
    (*got)++;
}
static void on_frame_dual(const pf_frame_t *f, void *user) { (void)user; if (f->type == PF_TYPE_A) cmp_frame(f, expa, na_exp, &na_got, "A"); else cmp_frame(f, expb, nb_exp, &nb_got, "B"); }
static unsigned read_words(const char *path, uint16_t *w, unsigned max)
{
    FILE *fp = fopen(path, "r"); unsigned v, n = 0; if (!fp) { perror(path); exit(2); }
    while (n < max && fscanf(fp, "%x", &v) == 1) w[n++] = (uint16_t)v;
    fclose(fp); return n;
}
static int run_dual(const char *dir)
{
    char path[512]; static uint16_t wa[20000], wb[20000]; static a_dec_t ad; static b_dec_t bd; static dual_t du;
    snprintf(path, sizeof path, "%s/a_expected.txt", dir); load_expected(path); memcpy(expa, expv, sizeof expa); na_exp = nexp;
    snprintf(path, sizeof path, "%s/b_expected.txt", dir); load_expected(path); memcpy(expb, expv, sizeof expb); nb_exp = nexp;
    snprintf(path, sizeof path, "%s/a_words.hex", dir); unsigned na = read_words(path, wa, 20000);
    snprintf(path, sizeof path, "%s/b_words.hex", dir); unsigned nb = read_words(path, wb, 20000);
    na_got = nb_got = dual_err = 0;
    a_init(&ad, on_frame_dual, NULL); b_init(&bd, on_frame_dual, NULL); b_reset_time(&bd, 0); dual_init(&du, &ad, &bd);
    dual_feed_word(&du, 0x1234); dual_feed_word(&du, 0x4001); dual_feed_word(&du, 0xA123);          /* dropped: no marker yet */
    unsigned ia = 0, ib = 0, chunks = 0;
    while (ia < na || ib < nb) {
        if (ia < na) { dual_feed_word(&du, DUAL_MARK_A); for (unsigned k = 0; k < 3 && ia < na; k++) dual_feed_word(&du, wa[ia++]); chunks++; }
        if (ib < nb) { dual_feed_word(&du, DUAL_MARK_B); for (unsigned k = 0; k < 5 && ib < nb; k++) dual_feed_word(&du, wb[ib++]); chunks++; }
    }
    a_flush(&ad); b_flush(&bd);
    if (na_got != na_exp || nb_got != nb_exp) { printf("  dual: frames A %u/%u, B %u/%u\n", na_got, na_exp, nb_got, nb_exp); dual_err++; }
    printf("dual mode: %u + %u words in %u chunks -> A frames %u/%u, B frames %u/%u  -> %s (%u errors)\n", na, nb, chunks, na_got, na_exp, nb_got, nb_exp, dual_err ? "FAIL" : "PASS", dual_err);
    return dual_err != 0;
}

/* ---- time base: the same word stream fed in two runs; the second run starts after a_reset_time / b_reset_time / dual_reset_time with an epoch. Every frame of the second run must have exactly the time of
 *      the same frame of the first run plus the epoch (also beyond 2^32 samples), the frame contents must not change. ---- */
static uint64_t t_run[2][64]; static unsigned n_run[2]; static int cur_run; static unsigned epoch_err;
static void on_frame_time(const pf_frame_t *f, void *user) { (void)user; if (n_run[cur_run] < 64) t_run[cur_run][n_run[cur_run]++] = f->t; }
static int run_epoch(const char *dir)
{
    static uint16_t wa[20000], wb[20000]; static a_dec_t ad; static b_dec_t bd; static dual_t du; char path[512];
    snprintf(path, sizeof path, "%s/a_words.hex", dir); unsigned na = read_words(path, wa, 20000);
    snprintf(path, sizeof path, "%s/b_words.hex", dir); unsigned nb = read_words(path, wb, 20000);
    const uint64_t E = 5000000000ull + 12345;              /* about 6 minutes: beyond a 32 bit sample count */
    epoch_err = 0;
    for (int mode = 0; mode < 3; mode++) {                 /* 0 = type A alone, 1 = type B alone, 2 = dual */
        n_run[0] = n_run[1] = 0;
        a_init(&ad, on_frame_time, NULL); b_init(&bd, on_frame_time, NULL); b_reset_time(&bd, 0); dual_init(&du, &ad, &bd);
        for (int run = 0; run < 2; run++) {
            cur_run = run;
            if (run == 1) {
                if (mode == 0) { a_flush(&ad); a_reset_time(&ad, E); } else if (mode == 1) { b_flush(&bd); b_reset_time(&bd, E); } else { a_flush(&ad); b_flush(&bd); dual_reset_time(&du, E); }
            }
            if (mode == 0) { for (unsigned i = 0; i < na; i++) a_feed_word(&ad, wa[i]); a_flush(&ad); }
            else if (mode == 1) { for (unsigned i = 0; i < nb; i++) b_feed_word(&bd, wb[i]); b_flush(&bd); }
            else { dual_feed_word(&du, DUAL_MARK_A); for (unsigned i = 0; i < na; i++) dual_feed_word(&du, wa[i]); dual_feed_word(&du, DUAL_MARK_B); for (unsigned i = 0; i < nb; i++) dual_feed_word(&du, wb[i]); a_flush(&ad); b_flush(&bd); }
        }
        if (n_run[0] == 0 || n_run[0] != n_run[1]) { printf("  time base mode %d: frames %u / %u\n", mode, n_run[0], n_run[1]); epoch_err++; continue; }
        for (unsigned i = 0; i < n_run[0]; i++) if (t_run[1][i] != t_run[0][i] + E) { printf("  time base mode %d frame %u: %llu, expected %llu\n", mode, i, (unsigned long long)t_run[1][i], (unsigned long long)(t_run[0][i] + E)); epoch_err++; }
    }
    printf("time base: epoch %llu applied to %s frames, a_reset_time / b_reset_time / dual_reset_time  -> %s (%u errors)\n", (unsigned long long)E, "all", epoch_err ? "FAIL" : "PASS", epoch_err);
    return epoch_err != 0;
}

int main(int argc, char **argv)
{
    const char *dir = argc > 1 ? argv[1] : "vectors";
    uint8_t t1[] = { 0x50, 0x00 }, t2[] = { 0x05, 0x00, 0x00 };
    printf("CRC_A(50 00) = %04x (cd57), CRC_B(05 00 00) = %04x (ff71)\n", crc_a(t1, 2), crc_b(t2, 3));
    int rc = (crc_a(t1, 2) != 0xcd57) + (crc_b(t2, 3) != 0xff71);
    rc += run(dir, "a", 0);
    rc += run(dir, "b", 1);
    rc += run_dual(dir);
    rc += run_epoch(dir);
    if (pf_us_to_samples(1000000) != 13560000) { printf("pf_us_to_samples wrong\n"); rc++; }
    return rc;
}
