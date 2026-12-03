#include "agc.h"
#include "agc_table.h"

/* Last table position the AGC may use. The table ends with x1 (position 3), but on the board the gain stage oscillates at x1 (R25 = 0 ohm feedback,
 * about 0.7 Vpp near 21 MHz at OPA_OUT even without a field, measured 2026-12-03), so the AGC stops at x2 (position 2). x2 is stable only with the
 * 22 pF compensation capacitor across R20 (see docs/design-notes.md, rework); x4.3 and x11 are stable as built. model/agc_tables.py keeps the full
 * table (it checks the integer algorithm against the floating point reference); this limit is applied on top of it. */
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
