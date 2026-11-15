/* Passive serial (PS) configuration of the AGM AG10KL144 from the RP2040 at power-up (Pico SDK; only syntax-checked against stub headers, never run on hardware).
 * Pins: DCLK GPIO10 (SPI1 SCK), DATA0 GPIO11 (SPI1 TX), nCONFIG GPIO26 (output, 10 k pull-up on the board), CONF_DONE GPIO27 and nSTATUS GPIO28 (inputs, 10 k pull-ups on the board);
 * MSEL[2:0] = 000 by resistors, nCE = GND (pin 21). For the Cyclone III handbook (the part the AGM chip is said to replace) 000 is the PS scheme with standard power-on reset
 * on the E144 package (no MSEL3 pin); the AGM data sheet does not give a mode table, so this has to be confirmed on the first board.
 * The bitstream is top_sniffer_slave.rbf of the Supra flow (generate_binary -slave ... -reverse, about 107 kB): every byte is bit-reversed, so that the hardware SPI (MSB first)
 * sends the least significant bit first, which is the order the Altera .rbf format and the PS interface use (data is latched on the rising DCLK edge: SPI mode 0).
 *
 * Sequence (Cyclone III handbook, passive serial): wait until the device has left its power-on reset (nSTATUS high; standard POR takes up to about 200 ms), pull nCONFIG low
 * for >= 500 ns (nSTATUS must follow it low), release it, nSTATUS goes high again within about 230 us, then send the data on DCLK (up to 133 MHz on Cyclone III; 10 MHz here,
 * about 85 ms for the file), CONF_DONE goes high at the end, at least 300 more DCLK cycles for the initialisation are sent in any case. nSTATUS low during the transfer = error. */
#ifndef FPGA_CONFIG_H
#define FPGA_CONFIG_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
bool fpga_configure(const uint8_t *rbf, size_t len);   /* true when CONF_DONE went high (up to 3 attempts) */
const char *fpga_config_last_error(void);              /* text of the failure of the last attempt, "" after a success */
#endif
