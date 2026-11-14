/* SPI interface to the FPGA (RP2040 = master, SPI0: MISO GPIO16, CS GPIO17, SCK GPIO18, MOSI GPIO19, IRQ GPIO20). Sketch, not compiled yet (needs the Pico SDK).
 * Protocol (16-bit words, mode 0, SCK at most about 12 MHz because the FPGA samples SCK with its 108.48 MHz PLL clock (8 MHz used)):
 *   command word, first word after CS falls:  00xx xxxx xxxx xxxx  FIFO read: every following word returns one FIFO word (0 if empty)
 *                                             01aa aaaa ---- ----  register read: the next word returns {8'h00, reg[a]}
 *                                             10aa aaaa dddddddd   register write */
#ifndef FPGA_IF_H
#define FPGA_IF_H
#include <stdint.h>

/* register map of gateware version 3 (gateware/rtl/top_sniffer.v) */
enum {
    REG_CTRL      = 0,   /* bit0 mode (0 = A, 1 = B), bit1 run, bit2 flush FIFO (pulse), bit3 re-arm detectors (pulse) */
    REG_MARGIN    = 1,   /* type A tag detector margin (default 4) */
    REG_LEVEL_LO  = 2,   /* FIFO level, low byte */
    REG_LEVEL_HI  = 3,   /* bit7 overflow, bits1:0 = level[9:8] */
    REG_ID        = 4,   /* 0xA5 */
    REG_DROP_ON   = 5,   /* type A pause threshold (x4 = codes below the baseline), default 32 */
    REG_DROP_OFF  = 6,   /* default 16 */
    REG_IRQ_LEVEL = 7,   /* read only: the IRQ pin is high while the FIFO holds at least 32 words (reads 32) */
    REG_VERSION   = 8,   /* 3 */
    REG_MON       = 9,   /* bit0 activity (modulation seen in the last 0.6..1.2 ms), bit1 sequence toggle */
    REG_CLIP      = 10   /* ADC samples at the rails in the last interval of 8192 samples, 0..15 */
};
#define CTRL_MODE_B 0x01
#define CTRL_RUN    0x02
#define CTRL_FLUSH  0x04
#define CTRL_REARM  0x08

void     fpga_init(void);
void     fpga_reg_write(uint8_t addr, uint8_t value);
uint8_t  fpga_reg_read(uint8_t addr);
unsigned fpga_fifo_level(void);                              /* words in the FIFO (0..512) */
unsigned fpga_fifo_read(uint16_t *buf, unsigned max_words);  /* reads min(level, max_words) words in one burst, returns the count */
#endif
