/* NFCwhisper RP2040 firmware sketch (Pico SDK, not compiled yet): drains the FPGA FIFO over SPI, decodes ISO 14443 A/B frames with firmware/proto,
 * runs the automatic gain control (firmware/agc) and prints the frames as text lines on the USB CDC console.
 * Console commands: a = mode A, b = mode B, s = stop, 0..3 = manual gain index (disables the AGC), g = AGC on, ? = status.
 * Frame line: "<R|T> <A|B> t=<samples> bits=<n> f=<flags hex> <bytes hex>"; t = time in samples of 13.56 MHz (13.56 per microsecond) since the boot of the RP2040, common to type A and B and continuous across re-arms
 * (see the time base comment in firmware/proto/proto.h).
 * Card emulation (type A tag, ISO-DEP towards a reader, APDUs over the console):
 *   host -> device:  "E <uid hex, 4 or 7 bytes> [atqa hex4, as on the air] [sak hex2]" starts (defaults ATQA 0400 / 4400 for 7 bytes, SAK 20), "X" stops, "R <R-APDU hex>" answers
 *   device -> host:  "A <C-APDU hex>" (complete command from the reader, chained blocks are reassembled), "D" (reader gone / deselected), "# ..." comments (lines end with newline)
 *   S(WTX) requests keep the reader waiting while the host computes the answer (firmware/emu/isodep.c). */
#include <stdio.h>
#include "pico/stdlib.h"
#include "hardware/adc.h"
#include "hardware/gpio.h"
#include "fpga_if.h"
#include "fpga_config.h"
#include "../proto/proto.h"
#include "../agc/agc.h"
#include "../emu/emu.h"
#include <string.h>
#include <ctype.h>

#define PIN_GAIN_A 0
#define PIN_GAIN_B 1
#define PIN_RSSI   29        /* ADC input 3 */
#define PIN_IRQ    20
extern const uint8_t fpga_rbf[];                  /* top_sniffer_slave.rbf, generated fpga_rbf.c (CMake, rbf2c.py) */
extern const unsigned fpga_rbf_len;
#define PIN_LED    21        /* schematic: net LED_ACT on RP2040 pin 32 = GPIO21 (was 25, which is not connected) */

static a_dec_t adec;
static b_dec_t bdec;
static dual_t dual;
static agc_t agc;
static bool agc_on = true, mode_b = false, mode_dual = false, mode_auto = false, tune_sw = false, os2 = false, os3 = false, running = false;
static uint8_t gain_idx = 0;
static uint16_t words[2][256];                              /* DMA burst buffers */
static unsigned pend_n = 0; static int pend_buf = 0;      /* words of the last DMA burst, decoded while the next burst runs (dropped by start() and stop) */
/* control register value without the pulse bits: mode, dual, auto, run and the manual tuning switch (the card emulation switches the tuning capacitor on by itself) */
static uint8_t ctrl_base(void) { return (uint8_t)((mode_b ? CTRL_MODE_B : 0) | (mode_dual ? CTRL_DUAL : 0) | (mode_auto ? CTRL_AUTO : 0) | (tune_sw ? CTRL_DETUNE : 0) | (os2 ? CTRL_OS2 : 0) | CTRL_RUN); }
static emu_t emu; static bool emu_on = false, field_on = false;
#define FIELD_ON_ADC  120     /* RSSI (12 bit) above which a reader field counts as present; placeholder, to be calibrated on hardware */
#define FIELD_OFF_ADC  60
#define EMU_GAIN_IDX    1     /* fixed gain index during emulation (the AGC is off); placeholder, to be tuned on hardware */                       /* power-up default x2 */
static const uint16_t gain_x10[4] = { 20, 10, 43, 110 };

/* common time base: samples of 13.56 MHz since the boot of the RP2040 (host timer, 64 bit) */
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
    printf("%c %c t=%llu bits=%u f=%02x", f->dir == DIR_READER ? 'R' : 'T', f->type == PF_TYPE_A ? 'A' : 'B', (unsigned long long)f->t, f->nbits, f->flags);
    for (unsigned i = 0; i < f->len; i++) printf(" %02x", f->data[i]);
    printf("%s\n", (f->flags & FL_CRC_OK) ? " [crc ok]" : "");
}

static void set_gain(uint8_t idx)
{
    gain_idx = idx & 3;
    gpio_put(PIN_GAIN_A, gain_idx & 1);
    gpio_put(PIN_GAIN_B, (gain_idx >> 1) & 1);
}

/* after a gain change: let the AC coupling settle, adapt the type A pause thresholds (docs/agc.md), restart the detectors (new idle calibration) */
static void apply_gain_change(void)
{
    unsigned g10 = gain_x10[gain_idx];
    unsigned on = (3 * g10 + 20) / 4, off = (15 * g10 / 10 + 10) / 4;     /* (30 g + 20) / 4 and (15 g + 10) / 4 with g = g10 / 10 */
    sleep_us(100);
    fpga_reg_write(REG_DROP_ON, on > 255 ? 255 : on);
    fpga_reg_write(REG_DROP_OFF, off > 255 ? 255 : off);
    if (running) { drain_all(); a_flush(&adec); b_flush(&bdec); }                  /* frames of the old run are finished with the old time base */
    fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_REARM | CTRL_FLUSH);               /* the FPGA time base restarts at the re-arm; words of the old run still in the FIFO would be misread */
    restart_time();
}

static void agc_task(void)
{
    static absolute_time_t next;
    if (!agc_on || !running || absolute_time_diff_us(get_absolute_time(), next) > 0) return;
    next = make_timeout_time_ms(20);
    uint32_t sum = 0;
    adc_select_input(3);
    for (int i = 0; i < 16; i++) sum += adc_read();
    bool activity = fpga_reg_read(REG_MON) & 1u;
    uint8_t g = agc_update(&agc, (uint16_t)(sum / 16), activity);
    if (g != gain_idx) { set_gain(g); apply_gain_change(); }
}

static void start(bool b, bool both, bool autoc)
{
    mode_b = b; mode_dual = both; mode_auto = both && autoc; running = true; pend_n = 0;
    a_init(&adec, on_frame, NULL); b_init(&bdec, on_frame, NULL); dual_init(&dual, &adec, &bdec);
    fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_FLUSH | CTRL_REARM);               /* (re-)start the detectors: the time base restarts at 0 */
    restart_time();
    printf("# running, mode %c, gain x%u.%u, AGC %s\n", both ? (mode_auto ? 'E' : 'D') : (b ? 'B' : 'A'), gain_x10[gain_idx] / 10, gain_x10[gain_idx] % 10, agc_on ? "on" : "off");
}

/* ---- card emulation glue ---- */
static void em_hw_tx(void *u, const uint8_t *f, unsigned n, bool crc) { (void)u; fpga_emu_tx(f, n, crc); }
static void em_hw_cmd(void *u, uint8_t c) { (void)u; fpga_reg_write(REG_EM_CMD, c); }
static uint32_t em_now(void *u) { (void)u; return to_ms_since_boot(get_absolute_time()); }
static void em_host_apdu(void *u, const uint8_t *a, unsigned n)
{
    (void)u; putchar('A'); putchar(' ');
    for (unsigned i = 0; i < n; i++) printf("%02x", a[i]);
    putchar('\n');
}

static int hexval(int c) { return isdigit(c) ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1; }
static unsigned parse_hex(const char *p, uint8_t *out, unsigned max, const char **end)    /* hex digits (pairs) up to a space or the end */
{
    unsigned n = 0;
    while (n < max && hexval(p[0]) >= 0 && hexval(p[1]) >= 0) { out[n++] = (uint8_t)(hexval(p[0]) * 16 + hexval(p[1])); p += 2; }
    if (end) *end = p;
    return n;
}

static void emu_stop(void)
{
    emu_on = false; field_on = false;
    fpga_reg_write(REG_EM_CTRL, 0); fpga_reg_write(REG_CTRL, 0);
}

static void emu_start(const char *args)
{
    uint8_t uid[7]; const char *p = args; while (*p == ' ') p++;
    unsigned n = parse_hex(p, uid, 7, &p);
    if (n != 4 && n != 7) { printf("# E: UID must have 4 or 7 bytes\n"); return; }
    uint16_t atqa = (n == 7) ? 0x0044 : 0x0004; uint8_t sak = 0x20, t[2];
    while (*p == ' ') p++;
    if (parse_hex(p, t, 2, &p) == 2) { atqa = (uint16_t)(t[1] << 8 | t[0]); while (*p == ' ') p++; if (parse_hex(p, t, 1, &p) == 1) sak = t[0]; }   /* ATQA as sent on the air: low byte first */
    running = false; agc_on = false; set_gain(EMU_GAIN_IDX); mode_b = false; mode_dual = false; mode_auto = false;
    fpga_reg_write(REG_CTRL, CTRL_FLUSH);
    fpga_emu_config(uid, n, atqa, sak);
    emu_reset(&emu);
    fpga_reg_write(REG_CTRL, CTRL_RUN | CTRL_REARM);
    emu_on = true; field_on = false; running = true;
    printf("# emulating UID");
    for (unsigned i = 0; i < n; i++) printf(" %02x", uid[i]);
    printf(", ATQA %02x%02x SAK %02x, waiting for a reader field\n", atqa & 0xFF, atqa >> 8, sak);
}

static void emu_field_task(void)
{
    static absolute_time_t next;
    if (!emu_on || absolute_time_diff_us(get_absolute_time(), next) > 0) return;
    next = make_timeout_time_ms(20);
    uint32_t sum = 0;
    adc_select_input(3);
    for (int i = 0; i < 16; i++) sum += adc_read();
    unsigned v = sum / 16;
    if (!field_on && v > FIELD_ON_ADC) {
        field_on = true;
        sleep_ms(5);                                                       /* let the detector settle, then take the idle baseline of the pause detector with the carrier on */
        fpga_reg_write(REG_EM_CMD, 2); emu_reset(&emu);
        fpga_reg_write(REG_CTRL, CTRL_RUN | CTRL_REARM);
        printf("# field on\n");
    } else if (field_on && v < FIELD_OFF_ADC) {
        field_on = false;
        fpga_reg_write(REG_EM_CMD, 2); emu_reset(&emu);
        printf("D\n# field off\n");
    }
}

static void emu_drain(void)
{
    static uint16_t words[128];
    if (!(gpio_get(PIN_IRQ) || fpga_fifo_level() > 0)) return;
    unsigned n = fpga_fifo_read(words, 128);
    for (unsigned i = 0; i < n; i++) emu_feed_word(&emu, words[i]);
}

/* host lines in emulation mode: E ..., X, R ... */
static void host_line(char *line)
{
    if (line[0] == 'E') emu_start(line + 1);
    else if (line[0] == 'X') { emu_stop(); printf("# emulation stopped\n"); }
    else if (line[0] == 'R') {
        static uint8_t buf[ISODEP_MAX_APDU]; const char *p = line + 1; while (*p == ' ') p++;
        unsigned n = parse_hex(p, buf, sizeof buf, NULL);
        if (!emu_on || !emu_host_rapdu(&emu, buf, n)) printf("# R: no command pending\n");
    }
}

static void console(void)
{
    static char line[2 * ISODEP_MAX_APDU + 8]; static unsigned ll; static bool in_line;
    int c0 = getchar_timeout_us(0);
    if (c0 == PICO_ERROR_TIMEOUT) return;
    if (in_line) {
        if (c0 == '\n' || c0 == '\r') { line[ll] = 0; in_line = false; if (ll) host_line(line); ll = 0; }
        else if (ll < sizeof line - 1) line[ll++] = (char)c0;
        return;
    }
    if (c0 == 'E' || c0 == 'X' || c0 == 'R') { in_line = true; ll = 0; line[ll++] = (char)c0; return; }
    int c = c0;
    if (c == 'a') start(false, false, false);
    else if (c == 'b') start(true, false, false);
    else if (c == 'd') start(false, true, false);                             /* dual: type A and B at the same time */
    else if (c == 'D') start(false, true, true);                              /* dual with automatic choice of the tag side (mode E in the status line) */
    else if (c == 'T') { tune_sw = !tune_sw; if (running) fpga_reg_write(REG_CTRL, ctrl_base()); else if (tune_sw) fpga_reg_write(REG_CTRL, CTRL_DETUNE); else fpga_reg_write(REG_CTRL, 0); }   /* switched tuning capacitor on/off (bench) */
    else if (c == 'o') { os2 = !os2; printf("# oversampling x2 %s\n", os2 ? "on" : "off"); if (running) { fpga_reg_write(REG_CTRL, ctrl_base()); fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_REARM); } }   /* ADC at 27.12 MHz, pairs averaged */
    else if (c == 'x') { os3 = !os3; fpga_reg_write(REG_OS3, os3 ? 1 : 0); printf("# oversampling x3 (40.68 MS/s, experimental) %s, needs 'o' on; re-arm follows\n", os3 ? "on" : "off"); if (running) fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_REARM); }
    else if (c == 's') { running = false; pend_n = 0; fpga_reg_write(REG_CTRL, 0); a_flush(&adec); b_flush(&bdec); }
    else if (c >= '0' && c <= '3') { agc_on = false; set_gain((uint8_t)(c - '0')); if (running) apply_gain_change(); }
    else if (c == 'g') { agc_on = true; agc_init(&agc); }
    else if (c == '?') printf("# id=%02x version=%02x level=%u clip=%u mon=%02x gain idx %u agc %d proto flags %x state %u A %u B %u gain lines seen by the FPGA %u\n", fpga_reg_read(REG_ID), fpga_reg_read(REG_VERSION),
                              fpga_fifo_level(), fpga_reg_read(REG_CLIP), fpga_reg_read(REG_MON), gain_idx, agc_on,
                              fpga_reg_read(REG_PD_FLAGS) & 0xF, (fpga_reg_read(REG_PD_FLAGS) >> 4) & 3u, fpga_reg_read(REG_PD_A), fpga_reg_read(REG_PD_B), fpga_reg_read(REG_GAIN_IN) & 3u);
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
    if (!fpga_configure(fpga_rbf, fpga_rbf_len)) { printf("# FPGA configuration failed: %s\n", fpga_config_last_error()); }
    fpga_init();
    agc_init(&agc);
    emu_ops_t eo = { em_hw_tx, em_hw_cmd, em_host_apdu, em_now, NULL };
    emu_init(&emu, &eo, 8, 10);                       /* FWI 8 (77 ms), WTX multiplier 10 */
    printf("# NFCwhisper sketch: FPGA id %02x version %02x\n", fpga_reg_read(REG_ID), fpga_reg_read(REG_VERSION));
    int fill = 0;
    for (;;) {
        console();
        if (emu_on) { emu_field_task(); emu_drain(); emu_poll(&emu); continue; }
        agc_task();
        if (running) {
            unsigned n = fpga_fifo_begin(words[fill], 256);          /* reads the FIFO level, then one DMA burst at the full SPI rate (type A peaks at 106..121 k words/s) */
            if (pend_n) {                                                                           /* decode the previous burst while this one runs */
                feed_words(words[pend_buf], pend_n);
                pend_n = 0;
            }
            if (n) { fpga_fifo_end(); gpio_put(PIN_LED, !gpio_get(PIN_LED)); pend_n = n; pend_buf = fill; fill ^= 1; }
        } else pend_n = 0;
    }
}
