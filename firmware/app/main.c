/* NFCwhisper RP2040 firmware (Pico SDK): drains the FPGA FIFO over SPI (DMA), decodes ISO 14443 A/B frames with firmware/proto, runs the automatic gain control (firmware/agc),
 * and talks to the host only through the binary USB protocol of docs/usb-protocol.md (one CDC port, no text console): commands from the host, responses and events (frames,
 * card emulation APDUs, gain changes, FIFO overflows) to the host. Compiled, not run on hardware. */
#include <string.h>
#include "pico/stdlib.h"
#include "pico/stdio_usb.h"
#include "pico/unique_id.h"
#include "pico/bootrom.h"
#include "hardware/adc.h"
#include "hardware/gpio.h"
#include "hardware/watchdog.h"
#include "fpga_if.h"
#include "fpga_config.h"
#include "../proto/proto.h"
#include "../agc/agc.h"
#include "../emu/emu.h"
#include "../usbproto/usbproto.h"

#define FW_VERSION 0x0100u   /* major in the high byte */
#define PIN_GAIN_A 0
#define PIN_GAIN_B 1
#define PIN_RSSI   29        /* ADC input 3 */
#define PIN_IRQ    20
#define PIN_LED    21        /* schematic: net LED_ACT on RP2040 pin 32 = GPIO21 (was 25, which is not connected) */
extern const uint8_t fpga_rbf[];                  /* top_sniffer_slave.rbf, generated fpga_rbf.c (CMake, rbf2c.py) */
extern const unsigned fpga_rbf_len;

enum { ST_IDLE = 0, ST_SNIFF = 1, ST_EMU = 2 };
static int state = ST_IDLE;
static a_dec_t adec;
static b_dec_t bdec;
static dual_t dual;
static agc_t agc;
static bool fpga_ok = false;
static bool agc_on = true, mode_b = false, mode_dual = false, mode_auto = false, tune_sw = false, os2 = false, os3 = false;
static uint8_t gain_idx = 0, cur_mode = 0;
static uint32_t n_frames = 0, n_overflow = 0;
static uint16_t words[2][256];                              /* DMA burst buffers */
static unsigned pend_n = 0; static int pend_buf = 0;      /* words of the last DMA burst, decoded while the next burst runs */
static emu_t emu; static bool field_on = false;
/* sniffing: when the sampling phase is checked again (fl_task) */
static absolute_time_t sn_last_frame, sn_last_card, sn_t_req;
static bool sn_field = false, sn_card_new = false;
static uint8_t sn_req = 0;     /* 0 none, 1 field came on (plain sweep), 2 a card started answering (change k only if clearly better) */
#define FIELD_ON_ADC  1000    /* RSSI (12 bit) above which a reader field counts as present (ACR122 on the board: about 2100, field off: about 12; measured 2026-12-02) */
#define FIELD_OFF_ADC  500
#define EMU_FL_K        3     /* start value / fallback of the field-locked sampling offset in emulation (gateware/rtl/fl_sampler.v); calibrated at every field-on (fl_sweep) */
#define EMU_DETUNE      0     /* detune switch during emulation: lowers the field amplitude at the ADC (clipping at gain x1 makes the subsampled pause detector phase dependent); experiment */
#define EMU_GAIN_IDX    0     /* fixed gain index during emulation (the AGC is off): x2. Measured 2026-12-03 on the ACR122: x2 322 of 322 detections, x1.47 (index 1) 79 of 299 */
static const uint16_t gain_x10[4] = { 20, 10, 43, 110 };      /* gain index = GAIN_A | GAIN_B << 1: x2 (power-up default), x1, x4.3, x11 */

/* control register value without the pulse bits */
static uint8_t ctrl_base(void) { return (uint8_t)((mode_b ? CTRL_MODE_B : 0) | (mode_dual ? CTRL_DUAL : 0) | (mode_auto ? CTRL_AUTO : 0) | (tune_sw ? CTRL_DETUNE : 0) | (os2 ? CTRL_OS2 : 0) | CTRL_RUN); }

/* ---------------------------------------------------------------- USB output */
static up_rx_t rx;

static void send_packet(uint8_t type, const uint8_t *p, size_t n)
{
    static uint8_t wire[UP_MAX_WIRE];
    if (!stdio_usb_connected()) return;
    size_t w = up_pack(type, p, n, wire);
    if (w) stdio_put_string((const char *)wire, (int)w, false, false);
}

static void respond(uint8_t cmd, uint8_t id, uint8_t status, const uint8_t *data, size_t n)
{
    static uint8_t b[UP_MAX_PAYLOAD];
    if (n > UP_MAX_PAYLOAD - 2) n = UP_MAX_PAYLOAD - 2;
    b[0] = id; b[1] = status; if (n) memcpy(b + 2, data, n);
    send_packet((uint8_t)(cmd | UP_RSP_FLAG), b, n + 2);
}

static void send_text(const char *s) { send_packet(UP_EVT_TEXT, (const uint8_t *)s, strlen(s)); }

/* ---------------------------------------------------------------- common time base */
/* samples of 13.56 MHz since the boot of the RP2040 (host timer, 64 bit) */
static uint64_t now_samples(void) { return pf_us_to_samples(time_us_64()); }

static void feed_words(const uint16_t *w, unsigned n)
{
    for (unsigned i = 0; i < n; i++) { if (mode_dual) dual_feed_word(&dual, w[i]); else if (mode_b) b_feed_word(&bdec, w[i]); else a_feed_word(&adec, w[i]); }
}

/* decode everything that was already read (the last DMA burst) and everything still in the FPGA FIFO, so that it is attributed to the old run before the detectors restart */
static void drain_all(void)
{
    if (pend_n) { feed_words(words[pend_buf], pend_n); pend_n = 0; }
    for (int k = 0; k < 8; k++) { unsigned n = fpga_fifo_read(words[0], 256); if (!n) break; feed_words(words[0], n); }
}

/* the detectors of the FPGA were just restarted (the write that did it has returned): the next run has its time zero now, on the common time base */
static void restart_time(void)
{
    uint64_t e = now_samples();
    a_reset_time(&adec, e); b_reset_time(&bdec, e); dual_reset(&dual);
}

static void on_frame(const pf_frame_t *f, void *user)
{
    (void)user;
    uint8_t b[15 + PF_MAXBYTES];
    size_t n = up_frame_payload(b, f->t, f->dir, f->type, f->flags, f->nbits, f->data, f->len);
    send_packet(UP_EVT_FRAME, b, n);
    n_frames++;
    absolute_time_t now = get_absolute_time();
    sn_last_frame = now;
    if (f->dir == DIR_TAG) {                                   /* the card side starts answering after a pause of 1 s: the load of the card changes the carrier, check the phase again */
        if (absolute_time_diff_us(sn_last_card, now) > 1000000) sn_card_new = true;
        sn_last_card = now;
    }
}

/* ---------------------------------------------------------------- gain and detector restart */
static void set_gain(uint8_t idx)
{
    gain_idx = idx & 3;
    gpio_put(PIN_GAIN_A, gain_idx & 1);
    gpio_put(PIN_GAIN_B, (gain_idx >> 1) & 1);
}

static unsigned rssi_avg(unsigned n)
{
    uint32_t sum = 0;
    adc_select_input(3);
    for (unsigned i = 0; i < n; i++) sum += adc_read();
    return sum / n;
}

static bool fl_on = false;     /* field locked sampling active (sniffing) */

/* pause thresholds of the type A reader detector for the current gain (docs/agc.md): (30 g + 20) / 4 and (15 g + 10) / 4 with g = g10 / 10 */
static void write_thresholds(void)
{
    unsigned g10 = gain_x10[gain_idx];
    unsigned on = (3 * g10 + 20) / 4, off = (15 * g10 / 10 + 10) / 4;
    if (state == ST_EMU) { on = 64; off = 32; }          /* on the reader a pause drops the level by about 500 codes */
    else if (fl_on) { if (on < 64) on = 64; if (off < 32) off = 32; }   /* field locked sampling: with the small thresholds (48/24) the ripple at the end of a pause counted as extra pauses */
    fpga_reg_write(REG_DROP_ON, on > 255 ? 255 : on);
    fpga_reg_write(REG_DROP_OFF, off > 255 ? 255 : off);
}

/* restart the detectors (new idle calibration): frames of the old run are finished with the old time base, the FIFO is flushed, the new run gets a new epoch */
static void rearm(void)
{
    if (state == ST_SNIFF) { drain_all(); a_flush(&adec); b_flush(&bdec); }
    fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_REARM | CTRL_FLUSH);
    restart_time();
}

/* field locked sampling: the ADC samples once per carrier cycle at offset k (0..5, 60 degree steps) after the field clock edge. Which k is best depends on gain
   and antenna loading. Sweep k, take 128 samples for each (raw capture memory of the gateware, immediate trigger) and keep the offset with the highest mean
   among those without clipped samples: at a clipped phase the card's load modulation is lost (reader frames still decode, card frames do not). If every
   phase clips, the highest mean wins. Without a field the previous k stays.
   Measured 2026-12-03 (sniffer on the reader antenna, after the front end rework, see docs/design-notes.md): at x2/x4.3 all phases sit between about 270
   and 700 codes, the highest one decoded best; before the rework the 13.56 MHz ripple at the ADC spanned the full range and the choice decided success.
   The card emulation uses the same sweep each time the reader field comes on (emu_field_task), with `bits` 0x08 (no relative pause thresholds). */
static uint8_t fl_k = EMU_FL_K;
static void fl_scan(uint8_t bits, unsigned sum[6], unsigned nclip[6])
{
    for (unsigned k = 0; k < 6; k++) {
        fpga_reg_write(REG_FL, bits | k); sleep_us(200);
        fpga_reg_write(REG_CAP_LEN, 127); fpga_reg_write(REG_CAP_CTRL, 0); fpga_reg_write(REG_CAP_CTRL, 1);
        absolute_time_t t_end = make_timeout_time_us(2000);
        while (!(fpga_reg_read(REG_CAP_CTRL) & 1u) && absolute_time_diff_us(get_absolute_time(), t_end) > 0) { }
        sum[k] = 0; nclip[k] = 0;
        for (unsigned i = 0; i < 128; i++) {
            fpga_reg_write(REG_CAP_ADDR_LO, (uint8_t)i); fpga_reg_write(REG_CAP_ADDR_HI, 0);
            unsigned v = fpga_reg_read(REG_CAP_DATA_LO) | ((unsigned)(fpga_reg_read(REG_CAP_DATA_HI) & 3u) << 8);
            sum[k] += v; if (v >= 1020) nclip[k]++;
        }
    }
}

/* the offset with the highest mean among those without clipped samples (see above); k_prev if there is no carrier */
static uint8_t fl_pick(const unsigned sum[6], const unsigned nclip[6], uint8_t k_prev)
{
    unsigned best = k_prev, best_sum = 0, best_any = k_prev, best_any_sum = 0;
    for (unsigned k = 0; k < 6; k++) {
        if (sum[k] > best_any_sum) { best_any_sum = sum[k]; best_any = k; }
        if (nclip[k] <= 2 && sum[k] > best_sum) { best_sum = sum[k]; best = k; }
    }
    unsigned k = k_prev;
    if (best_sum / 128 >= 200) k = best;                  /* a carrier is there, unclipped */
    else if (best_any_sum / 128 >= 200) k = best_any;
    return (uint8_t)k;
}

static uint8_t fl_sweep(uint8_t bits, uint8_t k_prev)
{
    unsigned sum[6], nclip[6];
    fl_scan(bits, sum, nclip);
    uint8_t k = fl_pick(sum, nclip, k_prev);
    fpga_reg_write(REG_FL, bits | k);
    return k;
}

static void fl_calibrate(void)
{
    if (!fl_on) return;
    fl_k = fl_sweep(0x28, fl_k);              /* bit 5: relative pause thresholds in the detector (sniffer) */
}

static uint8_t emu_k = EMU_FL_K;              /* sampling phase of the card emulation, calibrated at every field-on */

/* ask fl_task for a plain sweep, thresholds and re-arm after `ms` (in a quiet moment). The sweep and the idle calibration of the detectors right after a gain
   change or at the start see a front end that is still settling (AC coupling): the phase was often chosen wrong (k = 4, 84 % of the answers instead of 97 %), and a
   transient in the calibration of the tag detector can raise its threshold so that no card answer is detected until the next re-arm (bench 2026-12-04). */
static void fl_defer(unsigned ms)
{
    if (!fl_on) return;
    sn_req = 1; sn_t_req = delayed_by_ms(get_absolute_time(), ms);
}

/* after a gain change: let the AC coupling settle, adapt the thresholds, restart the detectors */
static void apply_gain_change(void)
{
    sleep_us(100);
    fl_calibrate();
    write_thresholds();
    rearm();
    if (state == ST_SNIFF) fl_defer(100);          /* and again when the front end has settled */
}

/* Sniffing: check the sampling phase again at the right moments, not only at the start and after a gain change.
   - the reader field comes on (rssi above FIELD_ON_ADC): plain sweep, 30 ms after the edge when the field has settled;
   - a card starts answering after at least 1 s without card frames: its load changes the carrier; the phase is changed only if the current one clips
     or another one has a clearly (12.5 %) higher mean, so that it cannot flip back and forth.
   A sweep takes about 30 ms and disturbs the sampling, so it only runs in a quiet moment: 40 ms after the last frame and without modulation activity (reader polls are
   about 200 ms apart); a request that finds no quiet moment within 2 s is dropped. */
static void fl_task(void)
{
    static absolute_time_t next;
    if (!fl_on || state != ST_SNIFF || absolute_time_diff_us(get_absolute_time(), next) > 0) return;
    absolute_time_t now = get_absolute_time();
    next = delayed_by_ms(now, 20);
    unsigned v = rssi_avg(16);
    if (!sn_field && v > FIELD_ON_ADC) { sn_field = true; sn_req = 1; sn_t_req = delayed_by_ms(now, 30); }
    else if (sn_field && v < FIELD_OFF_ADC) { sn_field = false; if (sn_req == 1) sn_req = 0; }
    if (sn_card_new) { sn_card_new = false; if (!sn_req && sn_field) { sn_req = 2; sn_t_req = now; } }
    if (!sn_req || absolute_time_diff_us(now, sn_t_req) > 0) return;
    if (absolute_time_diff_us(sn_t_req, now) > 2000000) { sn_req = 0; return; }
    if (absolute_time_diff_us(sn_last_frame, now) < 40000 || (fpga_reg_read(REG_MON) & 1u)) return;      /* not quiet yet: try again in 20 ms */
    unsigned sum[6], nclip[6];
    fl_scan(0x28, sum, nclip);
    uint8_t k = fl_pick(sum, nclip, fl_k);
    if (sn_req == 2 && k != fl_k && nclip[fl_k] <= 2 && sum[k] < sum[fl_k] + sum[fl_k] / 8) k = fl_k;
    fl_k = k;
    fpga_reg_write(REG_FL, 0x28 | k);
    write_thresholds();
    rearm();
    sn_req = 0;
}

static void send_gain_event(void)
{
    uint8_t b[4]; b[0] = gain_idx; b[1] = agc_on; up_put16(b + 2, (uint16_t)rssi_avg(4));
    send_packet(UP_EVT_GAIN, b, 4);
}

static void agc_task(void)
{
    static absolute_time_t next;
    if (!agc_on || state != ST_SNIFF || absolute_time_diff_us(get_absolute_time(), next) > 0) return;
    next = make_timeout_time_ms(20);
    bool activity = fpga_reg_read(REG_MON) & 1u;
    uint8_t g = agc_update(&agc, (uint16_t)rssi_avg(16), activity);
    if (g != gain_idx) { set_gain(g); apply_gain_change(); send_gain_event(); }
}

/* FIFO overflow of the FPGA (sticky until the FIFO is flushed): tell the host and restart, so that the times of the following frames are valid again */
static void overflow_task(void)
{
    static absolute_time_t next;
    if (state != ST_SNIFF || absolute_time_diff_us(get_absolute_time(), next) > 0) return;
    next = make_timeout_time_ms(20);
    if (fpga_reg_read(REG_LEVEL_HI) & 0x80u) {
        n_overflow++;
        uint8_t b[4]; up_put32(b, n_overflow);
        send_packet(UP_EVT_OVERFLOW, b, 4);
        rearm();
    }
}

static void stop_all(void);

/* ---------------------------------------------------------------- sniffing */
static void start_sniff(uint8_t mode, uint8_t flags, uint8_t gain)
{
    if (state == ST_EMU) stop_all();
    cur_mode = mode;
    mode_b = (mode == UP_MODE_B); mode_dual = (mode >= UP_MODE_DUAL); mode_auto = (mode == UP_MODE_DUAL_AUTO);
    os2 = (flags & UP_FLAG_OS2) != 0; os3 = (flags & UP_FLAG_OS3) != 0; tune_sw = (flags & UP_FLAG_DETUNE) != 0;
    agc_on = (gain == UP_GAIN_AUTO);
    if (agc_on) {                                   /* take the gain the carrier calls for right now (not the old gain, not the x2 default until the first quiet moment of the
                                                       gain control): the sampling phase depends on the gain, and x2 decodes the card side worst (bench 2026-12-04) */
        agc_init(&agc);
        uint8_t g = 0;
        for (unsigned i = 0; i < 4; i++) g = agc_update(&agc, (uint16_t)rssi_avg(16), false);
        set_gain(g);
    } else set_gain(gain);
    fpga_reg_write(REG_OS3, os3 ? 1 : 0);
    fl_on = !(os2 || os3);
    fpga_reg_write(REG_FL, fl_on ? (0x28 | fl_k) : 0);
    if (fl_on) { sleep_ms(30); fl_calibrate(); }      /* field locked sampling (see emu_start) unless the oversampling clocks are requested */
    fpga_reg_write(REG_MARGIN, fl_on ? 64 : 4);       /* type A tag threshold above the calibration: with field locked sampling the idle correlator output is
                                                         almost 0 (an unmodulated carrier sampled at the same phase), the jitter of the phase gives occasional windows
                                                         of 100..150; the card answers measured 2000..4600 */
    write_thresholds();
    a_init(&adec, on_frame, NULL); b_init(&bdec, on_frame, NULL); dual_init(&dual, &adec, &bdec);
    pend_n = 0; n_frames = 0; n_overflow = 0;
    sn_field = rssi_avg(16) > FIELD_ON_ADC; sn_req = 0; sn_card_new = false; sn_last_frame = sn_last_card = get_absolute_time();
    fl_defer(150);
    state = ST_SNIFF;
    fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_FLUSH | CTRL_REARM);               /* (re-)start the detectors: the time base restarts at 0 */
    restart_time();
}

/* ---------------------------------------------------------------- card emulation */
static void em_hw_tx(void *u, const uint8_t *f, unsigned n, bool crc) { (void)u; fpga_emu_tx(f, n, crc); }
static void emu_state_event(uint8_t s) { send_packet(UP_EVT_EMU_STATE, &s, 1); }
static void em_hw_cmd(void *u, uint8_t c)
{
    (void)u;
    /* S(DESELECT) answered. ISO 14443-3 would be a HALT (only WUPA wakes the card), but readers like the ACR122 poll with REQA only after a DESELECT
       (measured with the FPGA counters: 79 REQA, no WUPA in 15 s), so the card would stay invisible. Go to IDLE instead: REQA and WUPA both start it again. */
    fpga_reg_write(REG_EM_CMD, c == 1 ? 2 : c);
    if (c == 1) emu_state_event(UP_EMU_DESELECTED);
}
static uint32_t em_now(void *u) { (void)u; return to_ms_since_boot(get_absolute_time()); }

/* ---------------------------------------------------------------- air interface trace of the emulation (ring buffer, readable without a live link) */
#define TR_N 128
#define TR_D 40
typedef struct { uint32_t t; uint16_t nbits; uint8_t dir, flags, n, npt; uint8_t d[TR_D]; uint8_t pt[16]; } trace_t;
static trace_t tr[TR_N]; static unsigned tr_head, tr_count; static uint32_t tr_total, tr_noise; static bool tr_live = false;     /* tr_noise: reader 'frames' of fewer than 7 bits (pause detector glitches), counted, not stored */
static void trace_send(const trace_t *e)
{
    uint8_t b[9 + TR_D + 1 + 16];
    up_put32(b, e->t); b[4] = e->dir; b[5] = e->flags; up_put16(b + 6, e->nbits); b[8] = e->n; memcpy(b + 9, e->d, e->n);
    b[9 + e->n] = e->npt; memcpy(b + 10 + e->n, e->pt, e->npt);                        /* after the data: number of pause spacings and the spacings (clocks / 4) */
    send_packet(UP_EVT_EMU_TRACE, b, 10u + e->n + e->npt);
}
static void em_trace(void *u, uint8_t dir, uint8_t flags, uint16_t nbits, const uint8_t *data, unsigned len, const uint8_t *pts, unsigned npt)
{
    (void)u;
    if (dir == 0 && len == 0 && nbits < 7) { tr_noise++; return; }
    trace_t *e = &tr[tr_head];
    e->t = to_ms_since_boot(get_absolute_time()); e->dir = dir; e->flags = flags; e->nbits = nbits;
    e->n = (uint8_t)(len > TR_D ? TR_D : len); memcpy(e->d, data, e->n);
    e->npt = (uint8_t)(npt > 16 ? 16 : npt); if (e->npt) memcpy(e->pt, pts, e->npt);
    tr_head = (tr_head + 1) % TR_N; if (tr_count < TR_N) tr_count++; tr_total++;
    if (tr_live) trace_send(e);
}
static void em_host_apdu(void *u, const uint8_t *a, unsigned n) { (void)u; send_packet(UP_EVT_EMU_APDU, a, n); }

static void emu_stop(void)
{
    field_on = false;
    fpga_reg_write(REG_EM_CTRL, 0); fpga_reg_write(REG_CTRL, 0);
}

static void emu_start(const uint8_t *uid, unsigned n, uint16_t atqa, uint8_t sak)
{
    if (atqa == 0) atqa = (n == 7) ? 0x0044 : 0x0004;
    if (state == ST_SNIFF) { fpga_reg_write(REG_CTRL, 0); a_flush(&adec); b_flush(&bdec); pend_n = 0; }
    agc_on = false; set_gain(EMU_GAIN_IDX); mode_b = false; mode_dual = false; mode_auto = false; os2 = false; os3 = false; tune_sw = EMU_DETUNE;
    fpga_reg_write(REG_OS3, 0);
    fpga_reg_write(REG_FL, 0x08 | emu_k);                              /* sample the ADC once per carrier cycle at the carrier peak (the local oscillator beats against the reader carrier); calibrated again at field-on */
    state = ST_EMU; write_thresholds(); state = ST_IDLE;
    fpga_reg_write(REG_CTRL, CTRL_FLUSH);
    fpga_emu_config(uid, n, atqa, sak);
    emu_reset(&emu);
    fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_REARM);
    field_on = false; state = ST_EMU;
}

static void emu_field_task(void)
{
    static absolute_time_t next;
    if (state != ST_EMU || absolute_time_diff_us(get_absolute_time(), next) > 0) return;
    next = make_timeout_time_ms(20);
    unsigned v = rssi_avg(16);
    if (!field_on && v > FIELD_ON_ADC) {
        sleep_ms(30);                                                      /* let the reader field settle (a baseline taken while it is still rising makes the pause detector chatter), then take the idle baseline of the pause detector with the carrier on */
        if (rssi_avg(16) < FIELD_ON_ADC) return;                           /* it was only a glitch */
        field_on = true; gpio_put(PIN_LED, 1);
        emu_k = fl_sweep(0x08, emu_k);                                     /* sampling phase for this field (about 30 ms; the core is armed below, a REQA meanwhile is simply not answered) */
        fpga_reg_write(REG_EM_CMD, 2); emu_reset(&emu);
        fpga_reg_write(REG_CTRL, CTRL_RUN | CTRL_REARM);
        emu_state_event(UP_EMU_FIELD_ON);
    } else if (field_on && v < FIELD_OFF_ADC) {
        field_on = false; gpio_put(PIN_LED, 0);
        fpga_reg_write(REG_EM_CMD, 2); emu_reset(&emu);
        emu_state_event(UP_EMU_FIELD_OFF);
    }
}

static void emu_drain(void)
{
    static uint16_t ew[128];
    unsigned n = fpga_fifo_read(ew, 128);
    for (unsigned i = 0; i < n; i++) emu_feed_word(&emu, ew[i]);
}

static void stop_all(void)
{
    if (state == ST_SNIFF) { drain_all(); a_flush(&adec); b_flush(&bdec); fpga_reg_write(REG_CTRL, 0); }
    else if (state == ST_EMU) emu_stop();
    pend_n = 0; state = ST_IDLE;
}

/* ---------------------------------------------------------------- commands */
static void cmd_info(uint8_t id)
{
    uint8_t d[1 + 2 + 1 + 1 + 4 + 8], *p = d;
    pico_unique_board_id_t bid; pico_get_unique_board_id(&bid);
    *p++ = UP_VERSION; up_put16(p, FW_VERSION); p += 2;
    *p++ = fpga_ok ? fpga_reg_read(REG_ID) : 0; *p++ = fpga_ok ? fpga_reg_read(REG_VERSION) : 0;
    up_put32(p, UP_FEAT_A | UP_FEAT_B | UP_FEAT_DUAL | UP_FEAT_EMU | UP_FEAT_OS2 | UP_FEAT_OS3 | UP_FEAT_DETUNE | UP_FEAT_BOOTSEL); p += 4;
    memcpy(p, bid.id, 8); p += 8;
    respond(UP_CMD_INFO, id, UP_OK, d, (size_t)(p - d));
    if (!fpga_ok) { send_text("FPGA configuration failed:"); send_text(fpga_config_last_error()); }
}

static void cmd_status(uint8_t id)
{
    uint8_t d[28], *p = d;
    uint8_t flags = (uint8_t)((os2 ? UP_FLAG_OS2 : 0) | (os3 ? UP_FLAG_OS3 : 0) | (tune_sw ? UP_FLAG_DETUNE : 0));
    uint8_t pdf = fpga_ok ? fpga_reg_read(REG_PD_FLAGS) : 0;
    *p++ = (uint8_t)state; *p++ = cur_mode; *p++ = flags; *p++ = gain_idx; *p++ = agc_on;
    up_put16(p, (uint16_t)(fpga_ok && state != ST_EMU ? fpga_fifo_level() : 0)); p += 2;
    up_put32(p, n_overflow); p += 4; up_put32(p, n_frames); p += 4;
    *p++ = pdf; *p++ = fpga_ok ? fpga_reg_read(REG_PD_A) : 0; *p++ = fpga_ok ? fpga_reg_read(REG_PD_B) : 0;
    *p++ = fpga_ok ? (fpga_reg_read(REG_GAIN_IN) & 3u) : 0; *p++ = fpga_ok ? (fpga_reg_read(REG_CLIP) & 0xF) : 0;
    up_put16(p, (uint16_t)rssi_avg(4)); p += 2;
    respond(UP_CMD_STATUS, id, UP_OK, d, (size_t)(p - d));
}

static void handle_packet(uint8_t type, const uint8_t *pl, size_t len)
{
    if (type == 0 || type >= 0x40 || len < 1) return;                  /* only commands with a request id */
    uint8_t id = pl[0]; const uint8_t *a = pl + 1; size_t na = len - 1;
    if (!fpga_ok && type != UP_CMD_INFO && type != UP_CMD_STATUS && type != UP_CMD_BOOTSEL && type != UP_CMD_FPGA_CFG) { respond(type, id, UP_ERR_HW, NULL, 0); return; }   /* BOOTSEL must work without an FPGA: it is the way to load new firmware */
    switch (type) {
    case UP_CMD_FPGA_CFG: {
        /* diagnostics: (re)configure the FPGA once with DCLK = khz kHz (0 = 10 MHz) and options (bit0 reverse bits, bit1 DCLK idle high); answer: ok u8, bytes sent u32, nSTATUS after release u8, CONF_DONE before u8, nSTATUS end u8, CONF_DONE end u8, then the error text */
        if (na != 3 || (a[2] & ~3u)) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        stop_all();
        uint32_t khz = up_get16(a); fpga_cfg_report_t r;
        bool ok = fpga_configure_ex(fpga_rbf, fpga_rbf_len, khz ? khz * 1000u : 10000000u, a[2], &r);
        if (ok) { fpga_init(); ok = (fpga_reg_read(REG_ID) == 0xA5); }
        fpga_ok = ok;
        uint8_t d[9 + 100], *q = d; const char *e = ok ? "" : fpga_config_last_error();
        *q++ = ok; up_put32(q, r.sent); q += 4; *q++ = r.nstatus_released; *q++ = r.done_before; *q++ = r.nstatus_end; *q++ = r.done_end;
        size_t el = strlen(e); if (el > 100) el = 100; memcpy(q, e, el);
        respond(type, id, UP_OK, d, 9 + el);
        break; }
    case UP_CMD_BOOTSEL:
        /* reboot into the ROM USB bootloader (RPI-RP2 drive + PICOBOOT), no BOOTSEL button needed; the LED lights while the bootloader runs. The answer is sent first and given time to leave. */
        if (na != 0) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        stop_all();
        respond(type, id, UP_OK, NULL, 0);
        stdio_flush();
        sleep_ms(100);
        reset_usb_boot(1u << PIN_LED, 0);                                   /* does not return */

    case UP_CMD_INFO: cmd_info(id); break;
    case UP_CMD_STATUS: cmd_status(id); break;
    case UP_CMD_START:
        if (na != 3 || a[0] > UP_MODE_DUAL_AUTO || (a[1] & ~7u) || ((a[1] & UP_FLAG_OS3) && !(a[1] & UP_FLAG_OS2)) || (a[2] > 3 && a[2] != UP_GAIN_AUTO)) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        respond(type, id, UP_OK, NULL, 0);
        start_sniff(a[0], a[1], a[2]);
        break;
    case UP_CMD_STOP: stop_all(); respond(type, id, UP_OK, NULL, 0); break;
    case UP_CMD_SET:
        if (na != 2 || (a[0] & ~7u) || ((a[0] & UP_FLAG_OS3) && !(a[0] & UP_FLAG_OS2)) || (a[1] > 3 && a[1] != UP_GAIN_AUTO)) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        if (state != ST_SNIFF) { respond(type, id, UP_ERR_STATE, NULL, 0); break; }
        os2 = (a[0] & UP_FLAG_OS2) != 0; os3 = (a[0] & UP_FLAG_OS3) != 0; tune_sw = (a[0] & UP_FLAG_DETUNE) != 0;
        agc_on = (a[1] == UP_GAIN_AUTO);
        if (agc_on) agc_init(&agc); else set_gain(a[1]);
        fpga_reg_write(REG_OS3, os3 ? 1 : 0);
        apply_gain_change();
        respond(type, id, UP_OK, NULL, 0);
        break;
    case UP_CMD_REG_READ:
        if (na != 1 || a[0] > 0x3F) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        { uint8_t v = fpga_reg_read(a[0]); respond(type, id, UP_OK, &v, 1); }
        break;
    case UP_CMD_REG_WRITE:
        if (na != 2 || a[0] > 0x3F) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        fpga_reg_write(a[0], a[1]); respond(type, id, UP_OK, NULL, 0);
        break;
    case UP_CMD_CAP_READ:                       /* debug sample capture (FPGA registers 33..36): start u16, count u16 (max 500) -> count x u16 (10 bit samples, little endian) */
        if (na != 4 || up_get16(a + 2) > 500) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        {
            static uint8_t cb[1000]; unsigned st0 = up_get16(a), n = up_get16(a + 2);
            for (unsigned i = 0; i < n; i++) {
                unsigned ad = (st0 + i) & 0x7FFu;
                fpga_reg_write(REG_CAP_ADDR_LO, (uint8_t)ad); fpga_reg_write(REG_CAP_ADDR_HI, (uint8_t)(ad >> 8));
                cb[2 * i] = fpga_reg_read(REG_CAP_DATA_LO); cb[2 * i + 1] = fpga_reg_read(REG_CAP_DATA_HI) & 3u;
            }
            respond(type, id, UP_OK, cb, 2 * n);
        }
        break;
    case UP_CMD_EMU_START:
        if (na != 12 || (a[0] != 4 && a[0] != 7)) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        respond(type, id, UP_OK, NULL, 0);
        emu_start(a + 1, a[0], up_get16(a + 8), a[10]);
        break;
    case UP_CMD_EMU_STOP: stop_all(); respond(type, id, UP_OK, NULL, 0); break;
    case UP_CMD_EMU_TRACE: {                                             /* action u8: bit0 replay the ring as UP_EVT_EMU_TRACE events (oldest first), bit1 clear it afterwards, bit2 live events on, bit3 live events off */
        if (na != 1) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        uint8_t act = a[0];
        if (act & 4) tr_live = true;
        if (act & 8) tr_live = false;
        unsigned cnt = tr_count, first = (tr_head + TR_N - tr_count) % TR_N;
        if (act & 1) for (unsigned i = 0; i < cnt; i++) { trace_send(&tr[(first + i) % TR_N]); watchdog_update(); }
        uint8_t d[11]; up_put16(d, (uint16_t)cnt); up_put32(d + 2, tr_total); d[6] = tr_live ? 1 : 0; up_put32(d + 7, tr_noise);
        if (act & 2) { tr_head = 0; tr_count = 0; tr_total = 0; tr_noise = 0; }
        respond(type, id, UP_OK, d, sizeof d);
        break;
    }
    case UP_CMD_EMU_RESPONSE:
        if (state != ST_EMU || !emu_host_rapdu(&emu, a, (unsigned)na)) respond(type, id, UP_ERR_STATE, NULL, 0); else respond(type, id, UP_OK, NULL, 0);
        break;
    default: respond(type, id, UP_ERR_UNSUPPORTED, NULL, 0); break;
    }
}

static void usb_task(void)
{
    static bool was_connected;
    bool c = stdio_usb_connected();
    if (!c) { if (was_connected) { if (state != ST_EMU) stop_all(); up_rx_init(&rx); } was_connected = false; return; }     /* the host closed the port: stop sniffing; emulation keeps running on its own until the next START/STOP (a flaky USB link must not end a bench measurement) */
    was_connected = true;
    for (int i = 0; i < 512; i++) {
        int ch = getchar_timeout_us(0);
        if (ch == PICO_ERROR_TIMEOUT) break;
        if (up_rx_feed(&rx, (uint8_t)ch)) handle_packet(rx.type, rx.payload, rx.len);
    }
}

int main(void)
{
    stdio_init_all();
    gpio_init(PIN_GAIN_A); gpio_set_dir(PIN_GAIN_A, GPIO_OUT);
    gpio_init(PIN_GAIN_B); gpio_set_dir(PIN_GAIN_B, GPIO_OUT);
    set_gain(0);
    gpio_init(PIN_IRQ); gpio_set_dir(PIN_IRQ, GPIO_IN);
    gpio_init(PIN_LED); gpio_set_dir(PIN_LED, GPIO_OUT);
    adc_init(); adc_gpio_init(PIN_RSSI);
    fpga_ok = fpga_configure(fpga_rbf, fpga_rbf_len);
    fpga_init();
    if (fpga_ok) fpga_ok = (fpga_reg_read(REG_ID) == 0xA5);
    agc_init(&agc);
    up_rx_init(&rx);
    emu_ops_t eo = { em_hw_tx, em_hw_cmd, em_host_apdu, em_now, em_trace, NULL };
    emu_init(&emu, &eo, 8, 10);                       /* FWI 8 (77 ms), WTX multiplier 10 */
    int fill = 0;
    watchdog_enable(8000, true);                      /* a hang in the main loop reboots the board after 8 s (the maximum) instead of needing a replug */
    for (;;) {                                        /* after power-up the board is idle and fully passive (no load modulation, detune switch off) until the host starts sniffing or emulation */
        watchdog_update();
        usb_task();
        if (state == ST_EMU) { emu_field_task(); emu_drain(); emu_poll(&emu); continue; }
        if (state != ST_SNIFF) { pend_n = 0; continue; }
        agc_task();
        fl_task();
        overflow_task();
        unsigned n = fpga_fifo_begin(words[fill], 256);          /* reads the FIFO level, then one DMA burst at the full SPI rate (type A peaks at 106..121 k words/s) */
        if (pend_n) {                                            /* decode the previous burst while this one runs */
            feed_words(words[pend_buf], pend_n);
            pend_n = 0;
        }
        if (n) { fpga_fifo_end(); gpio_put(PIN_LED, !gpio_get(PIN_LED)); pend_n = n; pend_buf = fill; fill ^= 1; }
    }
}
