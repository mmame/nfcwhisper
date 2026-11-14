/* Automatic gain control for the RFIdSniffer analog front end (RP2040 side). Own code, no SDK dependency.
 * The gain is selected by GAIN_A (RP2040 GPIO0) and GAIN_B (GPIO1) at the 74HC4052; index = GAIN_A | GAIN_B << 1:
 *   0 = x2 (power-up default), 1 = x1, 2 = x4.3, 3 = x11.
 * Inputs: RSSI = 12 bit ADC code of GPIO29 (detector DC level / 2) and the 'activity' bit of FPGA register 9 (reader or tag modulation seen in the last 0.6..1.2 ms).
 * The gain is never changed while activity is reported and is kept when no field is present (RSSI below AGC_CODE_FLOOR).
 * Algorithm and thresholds: see model/agc_ref.py, model/agc_tables.py (generates agc_table.h) and docs/agc.md. */
#ifndef AGC_H
#define AGC_H
#include <stdint.h>
#include <stdbool.h>

typedef struct { uint8_t pos; } agc_t;          /* position in the table: 0 = x11 ... 3 = x1 */

void    agc_init(agc_t *a);
/* returns the gain index (bit 0 = GAIN_A, bit 1 = GAIN_B). rssi: averaged 12 bit ADC code. */
uint8_t agc_update(agc_t *a, uint16_t rssi, bool activity);
#endif
