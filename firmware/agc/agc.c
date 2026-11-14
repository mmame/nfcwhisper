#include "agc.h"
#include "agc_table.h"

void agc_init(agc_t *a) { a->pos = AGC_POS_DEFAULT; }

uint8_t agc_update(agc_t *a, uint16_t rssi, bool activity)
{
    if (activity || rssi < AGC_CODE_FLOOR)
        return agc_gain_of_pos[a->pos];
    if (rssi > agc_dn[a->pos] && a->pos < AGC_POS_COUNT - 1) {
        /* field too strong for this gain: step down until A * gain <= T */
        while (a->pos < AGC_POS_COUNT - 1 && rssi > agc_code_max[a->pos])
            a->pos++;
    } else if (a->pos > 0 && rssi < agc_up[a->pos]) {
        /* room for more gain: step up while the higher gain still keeps A * gain well below T */
        while (a->pos > 0 && rssi < agc_up[a->pos])
            a->pos--;
    }
    return agc_gain_of_pos[a->pos];
}
