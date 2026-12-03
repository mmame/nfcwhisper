/* Protocol decoders for the FIFO word stream of the NFCwhisper FPGA (see docs/firmware-architecture.md). Portable C99, no SDK dependency:
 * the same code runs on the RP2040 and in the host tests (firmware/test). Own code. */
#ifndef PROTO_H
#define PROTO_H
#include <stdint.h>
#include <stdbool.h>

#define PF_MAXBYTES 260            /* ISO 14443-4 frames are up to 256 bytes (FSD/FSC 256) */
enum { DIR_READER = 0, DIR_TAG = 1 };
enum { PF_TYPE_A = 0, PF_TYPE_B = 1 };
enum { FL_CRC_OK = 1, FL_PARITY_ERR = 2, FL_SHORT = 4, FL_FRAMING_ERR = 8, FL_TRUNCATED = 16, FL_NO_CRC = 32 };

typedef struct {
    uint64_t t;                 /* start time in samples of 13.56 MHz on the common time base: epoch of the run (set by a_reset_time / b_reset_time) + time since the detectors were started
                                 * (type A: window index * 16, type B: from the sync words). 64 bit: 32 bit would wrap after 316 s. */
    uint8_t  dir, type, flags;
    uint16_t nbits;             /* number of data bits (without parity/framing bits) */
    uint16_t len;               /* number of bytes in data[] */
    uint8_t  data[PF_MAXBYTES];
} pf_frame_t;
typedef void (*pf_cb)(const pf_frame_t *f, void *user);

/* Common time base. The FPGA counts the samples of its 13.56 MHz oscillator (Y1, runs without a field) from the moment the detectors are started (run bit or re-arm written); type A
 * words carry 16-sample windows, type B words carry sample times, both from the same origin (to within one window plus the detector latencies). So that the times of consecutive runs
 * (start, every re-arm after a gain change) and of both protocols line up, the caller gives every run an epoch: the host time of the write that restarted the detectors, in samples
 * (pf_us_to_samples(microseconds since a fixed zero)). Accuracy inside a run: one sample; between runs: the host timer (about 30 ppm) and the delay of the SPI write (a few us). */
static inline uint64_t pf_us_to_samples(uint64_t us) { return us * 1356u / 100u; }   /* 13.56 samples per microsecond */

uint16_t crc_a(const uint8_t *d, unsigned n);
uint16_t crc_b(const uint8_t *d, unsigned n);

/* ---- type A: per 16-sample window one reader bit (1 = carrier) and one tag bit; FIFO word 00: 7 windows {reader[6:0], tag[6:0]}, 01: gap of n idle windows ---- */
#define A_MAXWIN 18560             /* longest tag frame: 256 bytes * 9 bits * 8 windows + SOF and margin (was 4096 = 56 bytes: a real card's 64 byte blocks were cut) */
#define A_MAXPAUSE 2400            /* reader pauses per frame (256 bytes * 9 bits + SOF and EOF) */
typedef struct {
    pf_cb cb; void *user;
    uint64_t epoch;                    /* time of window 0 on the common time base (samples) */
    uint32_t win;                      /* index of the next window */
    /* reader */
    bool r_active; uint32_t r_start, r_last_end; uint16_t r_np; uint32_t r_pause[A_MAXPAUSE]; bool r_in_pause; uint32_t r_pause_start;
    /* tag */
    bool t_active; uint32_t t_start, t_last_tick; uint16_t t_n; uint8_t t_nticks; uint8_t t_ticks[A_MAXWIN];
} a_dec_t;
void a_init(a_dec_t *d, pf_cb cb, void *user);
void a_feed_word(a_dec_t *d, uint16_t w);
void a_flush(a_dec_t *d);
/* The FPGA restarted its detectors: forget the partial frames and the window count, the next window is window 0 at `epoch`. Call a_flush() first to deliver what is pending. */
void a_reset_time(a_dec_t *d, uint64_t epoch);

/* ---- type B: words {type[2:0], payload[12:0]}: 000 sync, 010/011 reader edge, 100 tag SOF, 101 eight tag bits, 110 tag end ---- */
#define B_MAXEDGE 256
#define B_MAXBITS 1400
typedef struct {
    pf_cb cb; void *user;
    uint64_t epoch;                    /* time of sample 0 of the current run on the common time base (samples) */
    uint32_t sync_full; bool have_sync; uint16_t last_sync_field;
    uint32_t edge_t[B_MAXEDGE]; uint8_t edge_d[B_MAXEDGE]; uint16_t ne; uint32_t last_edge_t;
    bool t_active; uint32_t t_start; uint8_t t_bits[B_MAXBITS]; uint16_t t_nb;
} b_dec_t;
void b_init(b_dec_t *d, pf_cb cb, void *user);
void b_feed_word(b_dec_t *d, uint16_t w);
void b_flush(b_dec_t *d);
/* The FPGA time base (sample counter n of event_pack) restarts at 0 whenever the detectors are started (run bit or re-arm bit written). Call this at that moment
 * (after a_flush / b_flush and after the words of the old run have been fed), before the first sync word arrives (it comes only after 8192 samples). `epoch`: see above. */
void b_reset_time(b_dec_t *d, uint64_t epoch);

/* ---- dual mode (ctrl bit 4): type A and type B words in one FIFO stream, a marker word precedes every change of the stream (gateware/rtl/stream_mux.v) ---- */
#define DUAL_MARK_A 0xF000u
#define DUAL_MARK_B 0xF001u
typedef struct { a_dec_t *a; b_dec_t *b; int stream; /* -1 = no marker seen yet (words are dropped), 0 = type A, 1 = type B */ } dual_t;
void dual_init(dual_t *d, a_dec_t *a, b_dec_t *b);
void dual_reset(dual_t *d);                      /* call whenever the FPGA FIFO is flushed or the detectors are started: the FPGA sends a marker first again */
void dual_reset_time(dual_t *d, uint64_t epoch); /* detectors restarted: a_reset_time + b_reset_time with the same epoch + dual_reset */
void dual_feed_word(dual_t *d, uint16_t w);
#endif
