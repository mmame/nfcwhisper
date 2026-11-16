/* NFCwhisper RP2040 firmware (Pico SDK): drains the FPGA FIFO over SPI (DMA), decodes ISO 14443 A/B frames with firmware/proto, runs the automatic gain control (firmware/agc),
 * and talks to the host only through the binary USB protocol of docs/usb-protocol.md (one CDC port, no text console): commands from the host, responses and events (frames,
 * card emulation APDUs, gain changes, FIFO overflows) to the host. Compiled, not run on hardware. */
#include <stdio.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/stdio_usb.h"
#include "pico/unique_id.h"
#include "hardware/adc.h"
#include "hardware/gpio.h"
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
#define FIELD_ON_ADC  120     /* RSSI (12 bit) above which a reader field counts as present; placeholder, to be calibrated on hardware */
#define FIELD_OFF_ADC  60
#define EMU_GAIN_IDX    1     /* fixed gain index during emulation (the AGC is off); placeholder, to be tuned on hardware */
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
    uint8_t b[14 + PF_MAXBYTES];
    size_t n = up_frame_payload(b, f->t, f->dir, f->type, f->flags, f->nbits, f->data, f->len);
    send_packet(UP_EVT_FRAME, b, n);
    n_frames++;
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

/* pause thresholds of the type A reader detector for the current gain (docs/agc.md): (30 g + 20) / 4 and (15 g + 10) / 4 with g = g10 / 10 */
static void write_thresholds(void)
{
    unsigned g10 = gain_x10[gain_idx];
    unsigned on = (3 * g10 + 20) / 4, off = (15 * g10 / 10 + 10) / 4;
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

/* after a gain change: let the AC coupling settle, adapt the thresholds, restart the detectors */
static void apply_gain_change(void)
{
    sleep_us(100);
    write_thresholds();
    rearm();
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
    if (agc_on) agc_init(&agc); else set_gain(gain);
    fpga_reg_write(REG_OS3, os3 ? 1 : 0);
    write_thresholds();
    a_init(&adec, on_frame, NULL); b_init(&bdec, on_frame, NULL); dual_init(&dual, &adec, &bdec);
    pend_n = 0; n_frames = 0; n_overflow = 0;
    state = ST_SNIFF;
    fpga_reg_write(REG_CTRL, ctrl_base() | CTRL_FLUSH | CTRL_REARM);               /* (re-)start the detectors: the time base restarts at 0 */
    restart_time();
}

/* ---------------------------------------------------------------- card emulation */
static void em_hw_tx(void *u, const uint8_t *f, unsigned n, bool crc) { (void)u; fpga_emu_tx(f, n, crc); }
static void emu_state_event(uint8_t s) { send_packet(UP_EVT_EMU_STATE, &s, 1); }
static void em_hw_cmd(void *u, uint8_t c)
{
    (void)u; fpga_reg_write(REG_EM_CMD, c);
    if (c == 1) emu_state_event(UP_EMU_DESELECTED);                                     /* S(DESELECT) answered: halt */
}
static uint32_t em_now(void *u) { (void)u; return to_ms_since_boot(get_absolute_time()); }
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
    agc_on = false; set_gain(EMU_GAIN_IDX); mode_b = false; mode_dual = false; mode_auto = false; os2 = false; os3 = false; tune_sw = false;
    fpga_reg_write(REG_OS3, 0);
    fpga_reg_write(REG_CTRL, CTRL_FLUSH);
    fpga_emu_config(uid, n, atqa, sak);
    emu_reset(&emu);
    fpga_reg_write(REG_CTRL, CTRL_RUN | CTRL_REARM);
    field_on = false; state = ST_EMU;
}

static void emu_field_task(void)
{
    static absolute_time_t next;
    if (state != ST_EMU || absolute_time_diff_us(get_absolute_time(), next) > 0) return;
    next = make_timeout_time_ms(20);
    unsigned v = rssi_avg(16);
    if (!field_on && v > FIELD_ON_ADC) {
        field_on = true;
        sleep_ms(5);                                                       /* let the detector settle, then take the idle baseline of the pause detector with the carrier on */
        fpga_reg_write(REG_EM_CMD, 2); emu_reset(&emu);
        fpga_reg_write(REG_CTRL, CTRL_RUN | CTRL_REARM);
        emu_state_event(UP_EMU_FIELD_ON);
    } else if (field_on && v < FIELD_OFF_ADC) {
        field_on = false;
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
    up_put32(p, UP_FEAT_A | UP_FEAT_B | UP_FEAT_DUAL | UP_FEAT_EMU | UP_FEAT_OS2 | UP_FEAT_OS3 | UP_FEAT_DETUNE); p += 4;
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
    if (!fpga_ok && type != UP_CMD_INFO && type != UP_CMD_STATUS) { respond(type, id, UP_ERR_HW, NULL, 0); return; }
    switch (type) {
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
    case UP_CMD_EMU_START:
        if (na != 12 || (a[0] != 4 && a[0] != 7)) { respond(type, id, UP_ERR_ARG, NULL, 0); break; }
        respond(type, id, UP_OK, NULL, 0);
        emu_start(a + 1, a[0], up_get16(a + 8), a[10]);
        break;
    case UP_CMD_EMU_STOP: stop_all(); respond(type, id, UP_OK, NULL, 0); break;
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
    if (!c) { if (was_connected) { stop_all(); up_rx_init(&rx); } was_connected = false; return; }     /* the host closed the port: stop */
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
    emu_ops_t eo = { em_hw_tx, em_hw_cmd, em_host_apdu, em_now, NULL };
    emu_init(&emu, &eo, 8, 10);                       /* FWI 8 (77 ms), WTX multiplier 10 */
    int fill = 0;
    for (;;) {
        usb_task();
        if (state == ST_EMU) { emu_field_task(); emu_drain(); emu_poll(&emu); continue; }
        if (state != ST_SNIFF) { pend_n = 0; continue; }
        agc_task();
        overflow_task();
        unsigned n = fpga_fifo_begin(words[fill], 256);          /* reads the FIFO level, then one DMA burst at the full SPI rate (type A peaks at 106..121 k words/s) */
        if (pend_n) {                                            /* decode the previous burst while this one runs */
            feed_words(words[pend_buf], pend_n);
            pend_n = 0;
        }
        if (n) { fpga_fifo_end(); gpio_put(PIN_LED, !gpio_get(PIN_LED)); pend_n = n; pend_buf = fill; fill ^= 1; }
    }
}
