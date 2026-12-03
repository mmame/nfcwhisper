#include "proto.h"
#include <string.h>

/* ------------------------------------------------------------------ CRC ------------------------------------------------------------------ */
static uint16_t crc_upd(uint16_t crc, uint8_t b)
{
    b ^= (uint8_t)(crc & 0xFF);
    b = (uint8_t)(b ^ (b << 4));
    return (uint16_t)((crc >> 8) ^ ((uint16_t)b << 8) ^ ((uint16_t)b << 3) ^ (b >> 4));
}
uint16_t crc_a(const uint8_t *d, unsigned n) { uint16_t c = 0x6363; while (n--) c = crc_upd(c, *d++); return c; }
uint16_t crc_b(const uint8_t *d, unsigned n) { uint16_t c = 0xFFFF; while (n--) c = crc_upd(c, *d++); return (uint16_t)~c; }

static unsigned popc8(unsigned v) { unsigned n = 0; while (v) { n += v & 1; v >>= 1; } return n; }

/* bits (LSB first per byte, odd parity bit after every 8 data bits) -> bytes; returns the number of bytes or -1 on a bad length */
static int bits_to_bytes_parity(const uint8_t *bits, unsigned nb, uint8_t *out, bool *perr)
{
    unsigned nbytes = nb / 9;
    if (nb == 0 || nb % 9 != 0 || nbytes > PF_MAXBYTES) return -1;
    *perr = false;
    for (unsigned i = 0; i < nbytes; i++) {
        unsigned v = 0;
        for (unsigned b = 0; b < 8; b++) v |= (unsigned)(bits[i * 9 + b] & 1) << b;
        if (((popc8(v) + (bits[i * 9 + 8] & 1)) & 1) == 0) *perr = true;       /* odd parity: popcount + parity bit must be odd */
        out[i] = (uint8_t)v;
    }
    return (int)nbytes;
}

static void emit_a(pf_cb cb, void *user, uint64_t t, uint8_t dir, const uint8_t *data, unsigned len, unsigned nbits, uint8_t flags)
{
    pf_frame_t f; memset(&f, 0, sizeof f);
    f.t = t; f.dir = dir; f.type = PF_TYPE_A; f.flags = flags; f.nbits = (uint16_t)nbits; f.len = (uint16_t)len;
    memcpy(f.data, data, len);
    if (!(flags & FL_SHORT) && len >= 3) { uint16_t c = crc_a(data, len - 2); if ((c & 0xFF) == data[len - 2] && (c >> 8) == data[len - 1]) f.flags |= FL_CRC_OK; }
    cb(&f, user);
}

/* ------------------------------------------------------------------ type A ------------------------------------------------------------------ */
void a_init(a_dec_t *d, pf_cb cb, void *user) { memset(d, 0, sizeof *d); d->cb = cb; d->user = user; }

/* interpret n bits as an A frame: 7 bits = short frame, otherwise 9 bits per byte with parity. returns validity */
static bool a_try(const uint8_t *bits, unsigned n, uint8_t *data, unsigned *len, unsigned *nbits, uint8_t *flags)
{
    bool perr = false;
    *flags = 0; *len = 0; *nbits = 0;
    if (n == 7) {
        unsigned v = 0; for (unsigned b = 0; b < 7; b++) v |= (unsigned)(bits[b] & 1) << b;
        data[0] = (uint8_t)v; *len = 1; *nbits = 7; *flags = FL_SHORT; return true;
    }
    int nb = bits_to_bytes_parity(bits, n, data, &perr);
    if (nb < 0) return false;
    *len = (unsigned)nb; *nbits = (unsigned)nb * 8;
    if (perr) { *flags = FL_PARITY_ERR; return false; }
    return true;
}

static void a_finish_reader(a_dec_t *d)
{
    d->r_active = false;
    if (d->r_np < 2) { d->r_np = 0; return; }
    /* letters: 0 = Y (no pause), 1 = Z (pause at the start of the period), 2 = X (pause in the middle) */
    static uint8_t L[A_MAXPAUSE + 8];
    uint32_t s0 = d->r_pause[0];
    unsigned K = 0;
    memset(L, 0, sizeof L);
    L[0] = 1;
    for (unsigned i = 1; i < d->r_np; i++) {
        unsigned rel = d->r_pause[i] - s0;
        unsigned k = (rel + 2) / 8;
        int o = (int)rel - (int)(8 * k);
        if (k >= sizeof L - 1) break;
        if (L[k] == 0) L[k] = (o <= 2) ? 1 : 2;
        if (k > K) K = k;
    }
    static uint8_t bits[A_MAXPAUSE + 8];
    unsigned nall = 0;
    for (unsigned k = 1; k <= K; k++) bits[nall++] = (L[k] == 2) ? 1 : 0;
    uint8_t data1[PF_MAXBYTES], data2[PF_MAXBYTES], fl1, fl2; unsigned len1 = 0, len2 = 0, nb1 = 0, nb2 = 0;
    bool v1 = a_try(bits, nall, data1, &len1, &nb1, &fl1);
    bool v2 = false;
    /* end of communication = logic 0 followed by Y. After a data bit 0 (coded Y or Z) that 0 is a Z: one pause more than the data. After a data bit 1 (X)
       it is a Y, no extra pause. So drop the last letter when it is a Z and the one before is not an X. (Before, only "Z after Y" was dropped: frames
       whose last two bits were 0 0 failed, measured with a real card's SELECT AID, 2026-12-03.) */
    if (K >= 2 && L[K] == 1 && L[K - 1] != 2) v2 = a_try(bits, nall - 1, data2, &len2, &nb2, &fl2);
    if (v2 && !v1) emit_a(d->cb, d->user, d->epoch + (uint64_t)s0 * 16, DIR_READER, data2, len2, nb2, fl2);
    else if (v1) emit_a(d->cb, d->user, d->epoch + (uint64_t)s0 * 16, DIR_READER, data1, len1, nb1, fl1);
    else emit_a(d->cb, d->user, d->epoch + (uint64_t)s0 * 16, DIR_READER, data1, len1, nb1, (uint8_t)(fl1 | FL_FRAMING_ERR));
    d->r_np = 0;
}

static int tick_at(const a_dec_t *d, int i) { return (i >= 0 && i < (int)d->t_n && i < A_MAXWIN) ? d->t_ticks[i] : 0; }

static void a_finish_tag(a_dec_t *d)
{
    d->t_active = false;
    unsigned nwin = d->t_n;
    static uint8_t bits[A_MAXWIN / 8 + 8];
    unsigned nb = 0;
    unsigned netu = nwin / 8 + 1;
    /* every bit cell: the half with more ticks wins (one stray or one missing tick does not matter). A cell with no ticks or a tie is an erasure (2) as
       long as decided cells follow (the subcarrier of a weak card drops out for a cell now and then); the frame ends after the last decided cell. */
    /* cell alignment: the frame starts at the first tick, which comes a window or two late when the first windows of the answer stay below the threshold.
       Try offsets of -3..+3 windows and keep the one with the clearest decisions (largest sum of |first half - second half|). */
    int off = 0; unsigned best = 0;
    for (int o = -3; o <= 3; o++) {
        unsigned score = 0;
        for (unsigned k = 0; k < netu; k++) {
            int c1 = 0, c2 = 0;
            for (int i = 0; i < 4; i++) { c1 += tick_at(d, 8 * (int)k + o + i); c2 += tick_at(d, 8 * (int)k + o + 4 + i); }
            score += (unsigned)(c1 > c2 ? c1 - c2 : c2 - c1);
        }
        if (score > best || (score == best && o == 0)) { best = score; off = o; }
    }
    unsigned last = 0;
    for (unsigned k = 0; k < netu && 8 * k + 7 < A_MAXWIN; k++) {
        int c1 = 0, c2 = 0;
        for (int i = 0; i < 4; i++) { c1 += tick_at(d, 8 * (int)k + off + i); c2 += tick_at(d, 8 * (int)k + off + 4 + i); }
        if (k == 0) { if (!(c1 > c2)) return; continue; }                /* SOF = modulation in the first half, otherwise: noise, drop */
        bits[nb] = c1 > c2 ? 1 : (c2 > c1 ? 0 : 2);
        if (bits[nb] != 2) last = nb + 1;
        if (++nb >= sizeof bits) break;
    }
    nb = last;
    /* one erasure in a byte (8 data bits + parity) is restored from the odd parity; with more the byte keeps 0s and fails the parity check.
       A wrong repair is caught by the CRC like any other bit error. */
    for (unsigned i = 0; i + 9 <= nb; i += 9) {
        unsigned ne = 0, at = 0, ones = 0;
        for (unsigned b = 0; b < 9; b++) { if (bits[i + b] == 2) { ne++; at = i + b; } else ones += bits[i + b]; }
        if (ne == 1) bits[at] = (ones & 1) ? 0 : 1;
    }
    for (unsigned i = 0; i < nb; i++) if (bits[i] == 2) bits[i] = 0;
    if (nb == 0) return;
    uint8_t data[PF_MAXBYTES], fl = 0; unsigned len = 0, nbits = 0;
    bool ok = a_try(bits, nb, data, &len, &nbits, &fl);
    if (!ok && len == 0) {                                                 /* length not a multiple of 9: report the complete bytes as a framing error */
        unsigned n9 = nb / 9 * 9; if (n9 == 0) return;
        a_try(bits, n9, data, &len, &nbits, &fl); fl |= FL_FRAMING_ERR;
    }
    emit_a(d->cb, d->user, d->epoch + (uint64_t)d->t_start * 16, DIR_TAG, data, len, nbits, fl);
}

static void a_window(a_dec_t *d, bool carrier, bool tick)
{
    uint32_t win = d->win++;
    /* reader channel */
    if (!carrier) {
        if (!d->r_in_pause) {
            d->r_in_pause = true; d->r_pause_start = win;
            /* a reader pause within the first 4 bit cells of a tag frame: the tag detector reacted to the reader's modulation (measured: up to
               about 30 us before the first confirmed pause), not to a card answer */
            if (d->t_active && win - d->t_start < 32) d->t_active = false;
        }
    } else if (d->r_in_pause) {
        d->r_in_pause = false;
        if (!d->r_active) { d->r_active = true; d->r_np = 0; }
        if (d->r_np < A_MAXPAUSE) d->r_pause[d->r_np++] = d->r_pause_start;
        d->r_last_end = win - 1;
    }
    if (d->r_active && !d->r_in_pause && win - d->r_last_end > 24) a_finish_reader(d);
    /* tag channel (only while the reader is quiet) */
    if (tick && !d->r_active && !d->r_in_pause) {
        if (!d->t_active) { d->t_active = true; d->t_start = win; d->t_n = 0; d->t_last_tick = win; d->t_nticks = 0; memset(d->t_ticks, 0, sizeof d->t_ticks); }
    }
    /* a few ticks followed by more than 1.5 bit cells without subcarrier are not the start of a Manchester frame (it has modulation in every bit cell):
       measured, the field locked sampling switching to the next phase step makes a level step with a few spikes 16 samples apart, which the tag detector
       takes for subcarrier, 2..3 bit cells before a card answer. Restart the frame at the next tick. */
    if (tick && d->t_active && win - d->t_last_tick > 12 && d->t_nticks < 8 && !d->r_active && !d->r_in_pause) {
        d->t_start = win; d->t_n = 0; d->t_last_tick = win; d->t_nticks = 0; memset(d->t_ticks, 0, sizeof d->t_ticks);
    }
    if (d->t_active) {
        uint32_t idx = win - d->t_start;
        if (idx < A_MAXWIN) { d->t_ticks[idx] = tick ? 1 : 0; d->t_n = (uint16_t)(idx + 1); }
        if (tick) { d->t_last_tick = win; if (d->t_nticks < 255) d->t_nticks++; }
        if (win - d->t_last_tick > 24) { d->t_n = (uint16_t)(d->t_last_tick - d->t_start + 1); a_finish_tag(d); }
    }
}

/* idle windows (carrier present, no subcarrier) skipped by the FPGA: the first 40 are fed to the state machines (they finish frames after 25 idle windows),
 * the rest only advances the window counter */
static void a_gap(a_dec_t *d, uint32_t n)
{
    uint32_t k = n < 40 ? n : 40;
    for (uint32_t i = 0; i < k; i++) a_window(d, true, false);
    d->win += n - k;
}

/* word types: 00 = 7 windows {reader[6:0], tag[6:0]} (oldest window in the MSB), 01 = gap of n idle groups of 7 windows */
void a_feed_word(a_dec_t *d, uint16_t w)
{
    unsigned type = w >> 14;
    if (type == 1) { a_gap(d, (uint32_t)(w & 0x3FFFu) * 7u); return; }      /* the count is in groups of 7 windows */
    if (type != 0) return;
    for (int i = 6; i >= 0; i--) a_window(d, (w >> (7 + i)) & 1, (w >> i) & 1);
}

void a_reset_time(a_dec_t *d, uint64_t epoch)
{
    pf_cb cb = d->cb; void *user = d->user;
    memset(d, 0, sizeof *d); d->cb = cb; d->user = user; d->epoch = epoch;
}

void a_flush(a_dec_t *d)
{
    if (d->r_active) { d->r_in_pause = false; a_finish_reader(d); }
    if (d->t_active) { d->t_n = (uint16_t)(d->t_last_tick - d->t_start + 1); a_finish_tag(d); }
}

/* ------------------------------------------------------------------ type B ------------------------------------------------------------------ */
#define ETU 128u

void b_init(b_dec_t *d, pf_cb cb, void *user) { memset(d, 0, sizeof *d); d->cb = cb; d->user = user; }

static void emit_b(b_dec_t *d, uint64_t t, uint8_t dir, const uint8_t *data, unsigned len, uint8_t flags)
{
    pf_frame_t f; memset(&f, 0, sizeof f);
    f.t = d->epoch + t; f.dir = dir; f.type = PF_TYPE_B; f.flags = flags; f.nbits = (uint16_t)(len * 8); f.len = (uint16_t)len;
    memcpy(f.data, data, len);
    if (len >= 3) { uint16_t c = crc_b(data, len - 2); if ((c & 0xFF) == data[len - 2] && (c >> 8) == data[len - 1]) f.flags |= FL_CRC_OK; }
    d->cb(&f, d->user);
}

/* A 13 bit time field (sample time modulo 8192) is placed within -4096 .. +4095 of the last sync word (the FPGA sends a sync word every 4096 samples and
 * events lag their time by less than 64 samples, so this is unambiguous). */
static uint32_t unwrap13(const b_dec_t *d, uint16_t field)
{
    int32_t delta = (int32_t)((field - (d->sync_full & 0x1FFFu)) & 0x1FFFu);
    if (delta >= 4096) delta -= 8192;
    int64_t cand = (int64_t)d->sync_full + delta;
    if (cand < 0) cand = 0;
    return (uint32_t)cand;
}

static int level_at(const b_dec_t *d, uint32_t tau)
{
    int lv = 1;
    for (unsigned i = 0; i < d->ne; i++) { if (d->edge_t[i] <= tau) lv = d->edge_d[i]; else break; }
    return lv;
}

static void b_finish_reader(b_dec_t *d, bool complete)
{
    unsigned ne = d->ne;
    uint8_t data[PF_MAXBYTES]; unsigned len = 0; uint8_t fl = 0;
    if (ne >= 5 && d->edge_d[0] == 0 && d->edge_d[1] == 1) {
        uint32_t sof_low = d->edge_t[1] - d->edge_t[0];
        if (sof_low < 9 * ETU || sof_low > 12 * ETU + ETU / 2) fl |= FL_FRAMING_ERR;
        unsigned j = 2; while (j < ne && d->edge_d[j] != 0) j++;                 /* start bit of the first character */
        if (j + 1 < ne) {
            uint32_t ts = d->edge_t[j];
            uint32_t t_eof = d->edge_t[complete ? ne - 2 : ne - 1];
            unsigned nchar = (unsigned)((t_eof - ts + 5 * ETU) / (10 * ETU));
            if (nchar > PF_MAXBYTES) nchar = PF_MAXBYTES;
            for (unsigned c = 0; c < nchar; c++) {
                uint32_t base = ts + c * 10 * ETU;
                unsigned v = 0;
                if (level_at(d, base + ETU / 2) != 0) fl |= FL_FRAMING_ERR;               /* start bit */
                for (unsigned b = 0; b < 8; b++) v |= (unsigned)level_at(d, base + (b + 1) * ETU + ETU / 2) << b;
                if (level_at(d, base + 9 * ETU + ETU / 2) != 1) fl |= FL_FRAMING_ERR;     /* stop bit */
                data[len++] = (uint8_t)v;
            }
        } else fl |= FL_FRAMING_ERR;
    } else fl |= FL_FRAMING_ERR;
    if (!complete) fl |= FL_TRUNCATED;
    if (len) emit_b(d, d->edge_t[0], DIR_READER, data, len, fl);
    d->ne = 0;
}

static void b_finish_tag(b_dec_t *d, bool complete)
{
    d->t_active = false;
    unsigned i = 0, z = 0, o = 0, nb = d->t_nb;
    const uint8_t *bt = d->t_bits;
    while (i < nb && bt[i] == 0) { i++; z++; }
    while (i < nb && bt[i] == 1) { i++; o++; }
    uint8_t data[PF_MAXBYTES], fl = 0; unsigned len = 0;
    if (z < 9 || o < 2) fl |= FL_FRAMING_ERR;
    while (i + 10 <= nb && len < PF_MAXBYTES) {
        if (bt[i] != 0) { fl |= FL_FRAMING_ERR; break; }
        if (bt[i + 9] != 1) break;                                                 /* stop bit 0: end of frame */
        unsigned v = 0; for (unsigned b = 0; b < 8; b++) v |= (unsigned)bt[i + 1 + b] << b;
        data[len++] = (uint8_t)v; i += 10;
    }
    if (!complete) fl |= FL_TRUNCATED;
    if (len) emit_b(d, d->t_start, DIR_TAG, data, len, fl);
}

void b_feed_word(b_dec_t *d, uint16_t w)
{
    unsigned type = w >> 13, pl = w & 0x1FFF;
    switch (type) {
    case 0: {                                                                      /* sync: payload = n[14:2] */
        uint32_t ts = (uint32_t)pl << 2;
        if (!d->have_sync) { d->sync_full = ts; d->have_sync = true; }
        else { uint32_t nf = (d->sync_full & ~0x7FFFu) | ts; if (nf < d->sync_full) nf += 0x8000; d->sync_full = nf; }
        break; }
    case 2: case 3: {                                                              /* reader edge */
        if (!d->have_sync) break;
        uint32_t t = unwrap13(d, (uint16_t)pl); uint8_t dir = type & 1;
        if (d->ne && t - d->last_edge_t > 40 * ETU) b_finish_reader(d, false);       /* long gap inside a frame: truncated */
        if (d->ne == 0 && dir != 0) break;                                           /* a frame starts with a falling edge */
        if (d->ne < B_MAXEDGE) { d->edge_t[d->ne] = t; d->edge_d[d->ne] = dir; d->ne++; }
        d->last_edge_t = t;
        if (dir == 1 && d->ne >= 5 && t - d->edge_t[d->ne - 2] >= 9 * ETU) b_finish_reader(d, true);   /* rising edge after >= 9 etu low: EOF */
        break; }
    case 4:                                                                        /* tag SOF */
        if (!d->have_sync) break;
        if (d->t_active) b_finish_tag(d, false);
        d->t_active = true; d->t_start = unwrap13(d, (uint16_t)pl); d->t_nb = 0;
        break;
    case 5:
        if (d->t_active) for (int i = 7; i >= 0 && d->t_nb < B_MAXBITS; i--) d->t_bits[d->t_nb++] = (pl >> i) & 1;
        break;
    case 6:
        if (d->t_active) {
            unsigned nb = (pl >> 8) & 0xF, acc = pl & 0xFF;
            for (int i = (int)nb - 1; i >= 0 && d->t_nb < B_MAXBITS; i--) d->t_bits[d->t_nb++] = (acc >> i) & 1;
            b_finish_tag(d, true);
        }
        break;
    default: break;
    }
}

void b_reset_time(b_dec_t *d, uint64_t epoch)
{
    d->ne = 0; d->t_active = false;
    d->sync_full = 0; d->have_sync = true; d->epoch = epoch;
}

void b_flush(b_dec_t *d)
{
    if (d->ne) b_finish_reader(d, false);
    if (d->t_active) b_finish_tag(d, false);
}

/* ---- dual mode: split the word stream at the marker words ---- */
void dual_init(dual_t *d, a_dec_t *a, b_dec_t *b) { d->a = a; d->b = b; d->stream = -1; }
void dual_reset(dual_t *d) { d->stream = -1; }
void dual_reset_time(dual_t *d, uint64_t epoch) { a_reset_time(d->a, epoch); b_reset_time(d->b, epoch); d->stream = -1; }
void dual_feed_word(dual_t *d, uint16_t w)
{
    if ((w & 0xFFFEu) == DUAL_MARK_A) { d->stream = w & 1; return; }
    if (d->stream == 0) a_feed_word(d->a, w);
    else if (d->stream == 1) b_feed_word(d->b, w);
}
