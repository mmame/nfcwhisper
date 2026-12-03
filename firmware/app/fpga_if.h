/* SPI interface to the FPGA (RP2040 = master, SPI0: MISO GPIO16, CS GPIO17, SCK GPIO18, MOSI GPIO19, IRQ GPIO20). Sketch, not compiled yet (needs the Pico SDK).
 * Protocol (16-bit words, mode 0, SCK at most about 13 MHz because the FPGA samples SCK with its 81.36 MHz PLL clock (8 MHz used)):
 *   command word, first word after CS falls:  00xx xxxx xxxx xxxx  FIFO read: every following word returns one FIFO word (0 if empty)
 *                                             01aa aaaa ---- ----  register read: the next word returns {8'h00, reg[a]}
 *                                             10aa aaaa dddddddd   register write */
#ifndef FPGA_IF_H
#define FPGA_IF_H
#include <stdint.h>
#include <stdbool.h>

/* register map of gateware version 8 (gateware/rtl/top_sniffer.v) */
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
    REG_CLIP      = 10,  /* ADC samples at the rails in the last interval of 8192 samples, 0..15 */
    /* protocol detection (detection only, gateware/rtl/proto_detect.v); the counters are cleared by a re-arm */
    REG_PD_FLAGS  = 11,  /* bit0 type A seen, bit1 type B seen, bit2 latest evidence was type B, bit3 any evidence, bits5:4 state: 0 unknown, 1 type A, 2 type B (type of the last reader frame) */
    REG_PD_A      = 12,  /* type A evidence count: short reader pauses (saturates at 255) */
    REG_GAIN_IN   = 15,  /* read only: levels of the 74HC4052 gain select lines seen by the FPGA (bit0 GAIN_A = RP2040 GPIO0, bit1 GAIN_B = GPIO1): link check and later use in the gateware */
    REG_OS3       = 14,  /* bit0: with CTRL_OS2 sample at 40.68 MS/s and average three samples (experimental, 16 % above the 35 MS/s of the datasheet) instead of 27.12 MS/s and two */
    REG_PD_B      = 13,  /* type B evidence count: reader start/end of frame, long low level of 10..11 etu (saturates at 255) */
    /* card emulation (type A tag), gateware/rtl/emu_core.v */
    REG_EM_CTRL   = 16,  /* bit0 enable, bit1 7 byte UID, bit2 monitor (also forward the frames handled in hardware) */
    REG_EM_ATQA0  = 17, REG_EM_ATQA1 = 18, REG_EM_SAK = 19,
    REG_EM_UID    = 20,  /* 20..26: UID bytes 0..6 */
    REG_EM_ADJ    = 27,  /* frame delay adjust, signed, clocks of 13.56 MHz */
    REG_EM_TXDATA = 28,  /* write: push a byte into the answer buffer */
    REG_EM_TXCTL  = 29,  /* write: bit0 go, bit1 append CRC_A, bit2 clear buffer / cancel */
    REG_EM_STATUS = 30,  /* read: {rx active, frame error, rx overflow, answer pending, tx busy, state[2:0]} */
    REG_EM_CMD    = 31,  /* write: bit0 state halt, bit1 state idle, bit2 clear the sticky status bits */
    REG_CAP_CTRL  = 32,  /* debug sample capture: write bit0 arm (0 -> 1 starts), read bit0 done; 33/34 address, 35/36 data (10 bit), 37 trigger frame length (127 = immediately) */
    REG_CAP_ADDR_LO = 33, REG_CAP_ADDR_HI = 34, REG_CAP_DATA_LO = 35, REG_CAP_DATA_HI = 36,
    REG_CAP_LEN   = 37,
    REG_FL        = 39   /* field-locked ADC sampling: bit3 enable, bit4 manual phase, bits 2:0 offset k; read 38: {field clock active, 0, sel[2:0], edge phase[2:0]} */
};
#define EM_STATE_IDLE 0
#define EM_STATE_ACTIVE 3
#define EM_STATE_HALT 4
#define EM_STATE_PROTO 5
#define CTRL_MODE_B 0x01
#define CTRL_RUN    0x02
#define CTRL_FLUSH  0x04
#define CTRL_REARM  0x08
#define CTRL_DUAL   0x10   /* type A and B words in one stream, separated by marker words 0xF000 / 0xF001 */
#define CTRL_DETUNE 0x40   /* pin detune_sw high: switched tuning capacitor connected (emulation tuning); the gateware also sets the pin while the card emulation is enabled */
#define CTRL_OS2    0x80   /* ADC clock 27.12 MHz, two samples averaged per detector sample (about 3 dB less ADC noise); re-arm after changing it */
#define CTRL_AUTO   0x20   /* dual mode only: switch off the tag side of the protocol that is not on the air (type of the last reader frame, REG_PD_FLAGS bits 5:4) */

void     fpga_init(void);
void     fpga_reg_write(uint8_t addr, uint8_t value);
uint8_t  fpga_reg_read(uint8_t addr);
unsigned fpga_fifo_level(void);                              /* words in the FIFO (0..512) */
unsigned fpga_fifo_read(uint16_t *buf, unsigned max_words);  /* reads min(level, max_words) words in one DMA burst, returns the count (blocks until done) */
unsigned fpga_fifo_begin(uint16_t *buf, unsigned max_words); /* starts the DMA burst and returns the count (0: nothing to read, no burst open); no other SPI access until fpga_fifo_end() */
void     fpga_fifo_end(void);                                /* waits for the burst, releases chip select */
void     fpga_emu_config(const uint8_t *uid, unsigned uid_len, uint16_t atqa, uint8_t sak);   /* UID of 4 or 7 bytes, then enables the emulation */
void     fpga_emu_tx(const uint8_t *frame, unsigned len, bool append_crc);  /* answer buffer in one chip select (register writes can follow each other), then go */
#endif
