#include "agc.h"
#include "agc_table.h"

/* Last table position the AGC may use: x2 (position 2). The lowest step (position 3, gain index 1) was x1 with R25 = 0 ohm and oscillated (about 0.7 Vpp
 * near 21 MHz); with 4.7 k || 47 pF instead of R25 it is x1.47 and stable (2026-12-03), but next to a reader the card answers are then mostly lost
 * (physical card on the ACR122: x2 12 of 12 R-APDUs, x1.47 0 of 12 in three of four runs). Close to a reader the RSSI is saturated, so the AGC would
 * always pick x1.47; it stops at x2 instead. x1.47 stays available as a manual gain for very strong fields. model/agc_tables.py keeps the full table
 * (it checks the integer algorithm against the floating point reference); this limit is applied on top of it. */
#define AGC_POS_LAST (AGC_POS_COUNT - 2)

void agc_init(agc_t *a) { a->pos = AGC_POS_DEFAULT; }

uint8_t agc_update(agc_t *a, uint16_t rssi, bool activity)
{
    if (activity || rssi < AGC_CODE_FLOOR)
        return agc_gain_of_pos[a->pos];
    if (rssi > agc_dn[a->pos] && a->pos < AGC_POS_LAST) {
        /* field too strong for this gain: step down until A * gain <= T (but not below x2) */
        while (a->pos < AGC_POS_LAST && rssi > agc_code_max[a->pos])
            a->pos++;
    } else if (a->pos > 0 && rssi < agc_up[a->pos]) {
        /* room for more gain: step up while the higher gain still keeps A * gain well below T */
        while (a->pos > 0 && rssi < agc_up[a->pos])
            a->pos--;
    }
    return agc_gain_of_pos[a->pos];
}
