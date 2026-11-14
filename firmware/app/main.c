/* RFIdSniffer RP2040 firmware sketch (Pico SDK, not compiled yet): drains the FPGA FIFO over SPI, decodes ISO 14443 A/B frames with firmware/proto,
 * runs the automatic gain control (firmware/agc) and prints the frames as text lines on the USB CDC console.
 * Console commands: a = mode A, b = mode B, s = stop, 0..3 = manual gain index (disables the AGC), g = AGC on, ? = status.
 * Frame line: "<R|T> <A|B> t=<samples> bits=<n> f=<flags hex> <bytes hex>" */
#include <stdio.h>
#include "pico/stdlib.h"
#include "hardware/adc.h"
#include "hardware/gpio.h"
#include "fpga_if.h"
#include "fpga_config.h"
#include "../proto/proto.h"
#include "../agc/agc.h"

#define PIN_GAIN_A 0
#define PIN_GAIN_B 1
#define PIN_RSSI   29        /* ADC input 3 */
#define PIN_IRQ    20
extern const uint8_t fpga_rbf[];                  /* top_sniffer_slave.rbf linked into the firmware (CMake: binary include), TODO */
extern const unsigned fpga_rbf_len;
#define PIN_LED    25

static a_dec_t adec;
static b_dec_t bdec;
static agc_t agc;
static bool agc_on = true, mode_b = false, running = false;
static uint8_t gain_idx = 0;                       /* power-up default x2 */
static const uint16_t gain_x10[4] = { 20, 10, 43, 110 };

static void on_frame(const pf_frame_t *f, void *user)
{
    (void)user;
    printf("%c %c t=%lu bits=%u f=%02x", f->dir == DIR_READER ? 'R' : 'T', f->type == PF_TYPE_A ? 'A' : 'B', (unsigned long)f->t, f->nbits, f->flags);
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
    fpga_reg_write(REG_CTRL, (mode_b ? CTRL_MODE_B : 0) | CTRL_RUN | CTRL_REARM);
    a_flush(&adec); b_flush(&bdec); b_reset_time(&bdec);                   /* the FPGA time base restarts at the re-arm */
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

static void start(bool b)
{
    mode_b = b; running = true;
    a_init(&adec, on_frame, NULL); b_init(&bdec, on_frame, NULL); b_reset_time(&bdec);
    fpga_reg_write(REG_CTRL, (b ? CTRL_MODE_B : 0) | CTRL_RUN | CTRL_FLUSH);
    printf("# running, mode %c, gain x%u.%u, AGC %s\n", b ? 'B' : 'A', gain_x10[gain_idx] / 10, gain_x10[gain_idx] % 10, agc_on ? "on" : "off");
}

static void console(void)
{
    int c = getchar_timeout_us(0);
    if (c == PICO_ERROR_TIMEOUT) return;
    if (c == 'a') start(false);
    else if (c == 'b') start(true);
    else if (c == 's') { running = false; fpga_reg_write(REG_CTRL, 0); a_flush(&adec); b_flush(&bdec); }
    else if (c >= '0' && c <= '3') { agc_on = false; set_gain((uint8_t)(c - '0')); if (running) apply_gain_change(); }
    else if (c == 'g') { agc_on = true; agc_init(&agc); }
    else if (c == '?') printf("# id=%02x version=%02x level=%u clip=%u mon=%02x gain idx %u agc %d\n", fpga_reg_read(REG_ID), fpga_reg_read(REG_VERSION),
                              fpga_fifo_level(), fpga_reg_read(REG_CLIP), fpga_reg_read(REG_MON), gain_idx, agc_on);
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
    if (!fpga_configure(fpga_rbf, fpga_rbf_len)) { printf("# FPGA configuration failed (nSTATUS / CONF_DONE)
"); }
    fpga_init();
    agc_init(&agc);
    printf("# RFIdSniffer sketch: FPGA id %02x version %02x\n", fpga_reg_read(REG_ID), fpga_reg_read(REG_VERSION));
    static uint16_t words[256];
    for (;;) {
        console();
        agc_task();
        if (running && (gpio_get(PIN_IRQ) || fpga_fifo_level() > 0)) {                 /* TODO: sleep until the IRQ edge; drain faster than the FIFO fills (type A: 106 k words/s) */
            unsigned n = fpga_fifo_read(words, 256);
            gpio_put(PIN_LED, !gpio_get(PIN_LED));
            for (unsigned i = 0; i < n; i++) { if (mode_b) b_feed_word(&bdec, words[i]); else a_feed_word(&adec, words[i]); }
        }
    }
}
