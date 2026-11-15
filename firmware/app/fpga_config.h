/* Passive serial configuration of the AGM AG10KL144 from the RP2040 at power-up (sketch, Pico SDK, not compiled).
 * Pins: DCLK GPIO10 (SPI1 SCK), DATA0 GPIO11 (SPI1 TX), nCONFIG GPIO26 (output), CONF_DONE GPIO27 (input), nSTATUS GPIO28 (input); MSEL[2:0] = 000 by resistors (to be checked against the mode table).
 * The bitstream is the file top_sniffer_slave.rbf of the Supra flow (generate_binary -slave ... -reverse, about 107 kB), linked into the firmware or read from the RP2040 flash.
 * Sequence as in the Cyclone III handbook (the AGM part is a pin and configuration compatible clone, not verified): nCONFIG low >= 500 ns, release, wait for nSTATUS high,
 * clock the data on DCLK, wait for CONF_DONE, send some extra clocks for the initialisation. */
#ifndef FPGA_CONFIG_H
#define FPGA_CONFIG_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
bool fpga_configure(const uint8_t *rbf, size_t len);   /* true when CONF_DONE went high */
#endif
