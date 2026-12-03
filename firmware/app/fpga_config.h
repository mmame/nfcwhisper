/* Passive serial (PS) configuration of the AGM AG10KL144 from the RP2040 at power-up (Pico SDK; only syntax-checked against stub headers, never run on hardware).
 * Pins: DCLK GPIO10 (SPI1 SCK), DATA0 GPIO11 (SPI1 TX), nCONFIG GPIO26 (output, 10 k pull-up on the board), CONF_DONE GPIO27 and nSTATUS GPIO28 (inputs, 10 k pull-ups on the board);
 * MSEL[2:0] = 000 by resistors, nCE = GND (pin 21). For the Cyclone III handbook (the part the AGM chip is said to replace) 000 is the PS scheme on the E144 package (no MSEL3 pin); the AGM data sheet
 * has no mode table. Evidence for the Cyclone convention: the MegaPill board (same chip) straps AS mode as 010, and the AG10K guide says PS mode exists. Still to be confirmed on the first board.
 * AGM data sheet table 3-2: the supply ramp time must be below 50 ms (standard POR) or below 3 ms (fast POR) - measure the ramp of 1V2, 2V5 and 3V3 on the first board.
 * The bitstream is top_sniffer_slave.rbf of the Supra flow (generate_binary -slave ... -reverse, 335064 bytes, UNCOMPRESSED: the AG10K does not accept compressed bitstreams in PS mode, so gateware/supra/top_sniffer.asf sets ON_CHIP_BITSTREAM_DECOMPRESSION OFF): every byte is bit-reversed, so that the hardware SPI (MSB first)
 * sends the least significant bit first, which is the order the Altera .rbf format and the PS interface use (data is latched on the rising DCLK edge: SPI mode 0).
 *
 * Sequence (Cyclone III handbook, passive serial): wait until the device has left its power-on reset (nSTATUS high; the firmware waits up to 300 ms), pull nCONFIG low
 * for >= 500 ns (nSTATUS must follow it low), release it, nSTATUS goes high again within about 230 us, then send the data on DCLK (up to 133 MHz on Cyclone III; 10 MHz here,
 * about 270 ms for the file), CONF_DONE goes high at the end, at least 300 more DCLK cycles for the initialisation are sent in any case. nSTATUS low during the transfer = error. */
#ifndef FPGA_CONFIG_H
#define FPGA_CONFIG_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
bool fpga_configure(const uint8_t *rbf, size_t len);   /* true when CONF_DONE went high (up to 3 attempts) */
/* FIRST BOARD RESULT (2026-12-02): the AG10K needs the bytes MSB first, i.e. the stored .rbf (bit-reversed for an LSB-first interface, see above) has to be reversed again on the way out:
 * fpga_configure() therefore uses FPGA_CFG_REVERSE_BITS (without it nSTATUS dropped after the first 64 bytes at 10 MHz, 1 MHz and 100 kHz; with it CONF_DONE went high at 10 MHz and 1 MHz).
 * Next time the gateware is rebuilt, generate the slave .rbf without -reverse and drop the runtime reversal. */
/* diagnostic variant (USB command FPGA_CFG): one attempt with a chosen DCLK and options, and a report of how far it got */
#define FPGA_CFG_REVERSE_BITS 1u    /* send every byte bit-reversed relative to the stored image */
#define FPGA_CFG_CLK_IDLE_HIGH 2u   /* DCLK idles high (SPI mode 3) instead of low (mode 0) */
typedef struct { uint32_t sent; uint8_t nstatus_released, done_before, nstatus_end, done_end; } fpga_cfg_report_t;
bool fpga_configure_ex(const uint8_t *rbf, size_t len, uint32_t hz, unsigned flags, fpga_cfg_report_t *rep);
const char *fpga_config_last_error(void);              /* text of the failure of the last attempt, "" after a success */
#endif
