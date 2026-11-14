#include <string.h>
#include "emu.h"

static void d_send(void *u, const uint8_t *f, unsigned n, bool crc) { emu_t *e = u; e->ops.hw_tx(e->ops.user, f, n, crc); }
static void d_apdu(void *u, const uint8_t *a, unsigned n) { emu_t *e = u; e->ops.host_apdu(e->ops.user, a, n); }
static void d_desel(void *u) { emu_t *e = u; e->ops.hw_cmd(e->ops.user, 1); }
static uint32_t d_now(void *u) { emu_t *e = u; return e->ops.now_ms(e->ops.user); }

void emu_init(emu_t *e, const emu_ops_t *ops, uint8_t fwi, uint8_t wtxm)
{
    memset(e, 0, sizeof *e);
    e->ops = *ops;
    isodep_ops_t io = { d_send, d_apdu, d_desel, d_now, e };
    isodep_init(&e->dep, &io, fwi, wtxm);
}

void emu_reset(emu_t *e) { isodep_reset(&e->dep); e->in_frame = false; }

void emu_feed_word(emu_t *e, uint16_t w)
{
    if (!e->in_frame) {
        if ((w & 0xF000u) != 0xE000u) return;                       /* not a header: ignore (resynchronise) */
        e->n = w & 0x7Fu; e->flags = (w >> 8) & 0xFu; e->got = 0;
        if (e->n == 0 || e->n > sizeof e->buf) return;
        e->in_frame = true;
        return;
    }
    e->buf[e->got++] = (uint8_t)w;
    if (e->got < e->n) e->buf[e->got++] = (uint8_t)(w >> 8);
    if (e->got >= e->n) {
        e->in_frame = false;
        if (!(e->flags & EMU_F_HW)) isodep_rx(&e->dep, e->buf, e->n, e->flags & 7u);      /* frames handled in hardware (layer 3) are only monitor output */
    }
}
