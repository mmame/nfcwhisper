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

void emu_reset(emu_t *e) { isodep_reset(&e->dep); e->in_frame = false; e->tpend = false; }

static uint8_t trace_flags(unsigned hdr_flags, uint16_t sw)
{
    return (uint8_t)(hdr_flags & 0x0F) | (uint8_t)(((sw >> 13) & 1u) << 4) | (uint8_t)(((sw >> 12) & 1u) << 5) | (uint8_t)(((sw >> 10) & 1u) << 6) | (uint8_t)(((sw >> 14) & 1u) << 7);
}

void emu_feed_word(emu_t *e, uint16_t w)
{
    if (!e->in_frame) {
        switch (w >> 12) {
        case 0xE:                                                   /* frame for the ISO-DEP engine */
        case 0xC:                                                   /* trace of a reader frame */
            e->kind = ((w >> 12) == 0xC) ? 1 : 0; e->stage = (e->kind == 1) ? 0 : 3;
            e->n = w & 0x7Fu; e->flags = (w >> 8) & 0xFu; e->got = 0;
            if (e->n > sizeof e->buf) return;
            if (e->kind == 0 && e->n == 0) return;
            e->in_frame = true;
            return;
        case 0xD:                                                   /* trace of a transmitted frame: bytes into tbuf, emitted with the trailer */
            e->kind = 2; e->stage = 3; e->n = w & 0x7Fu; e->got = 0; e->tpend = false;
            if (e->n > sizeof e->tbuf) return;
            e->in_frame = (e->n != 0);
            e->tn = e->n;
            if (e->n == 0) e->tpend = true;
            return;
        case 0xB:                                                   /* trailer of a transmitted frame */
            if (e->tpend && e->ops.trace) e->ops.trace(e->ops.user, 1, (uint8_t)((w & 1u) << 1), 0, e->tbuf, e->tn, NULL, 0);
            e->tpend = false;
            return;
        default: return;                                            /* not a header: ignore (resynchronise) */
        }
    }
    if (e->kind == 1 && e->stage < 3) {
        if (e->stage == 0) { e->stw = w; e->stage = 1; return; }
        if (e->stage == 1) { e->npt = (uint8_t)(w & 0x1F); if (e->npt > 16) e->npt = 16; e->ptn = 0; e->stage = e->npt ? 2 : 3; }
        else {
            e->pt[e->ptn++] = (uint8_t)w;
            if (e->ptn < e->npt) e->pt[e->ptn++] = (uint8_t)(w >> 8);
            if (e->ptn >= e->npt) e->stage = 3;
        }
        if (e->stage == 3 && e->n == 0) {
            e->in_frame = false;
            if (e->ops.trace) e->ops.trace(e->ops.user, 0, trace_flags(e->flags, e->stw), (uint16_t)(e->stw & 0x3FFu), e->buf, 0, e->pt, e->npt);
        }
        return;
    }
    uint8_t *dst = (e->kind == 2) ? e->tbuf : e->buf;
    dst[e->got++] = (uint8_t)w;
    if (e->got < e->n) dst[e->got++] = (uint8_t)(w >> 8);
    if (e->got >= e->n) {
        e->in_frame = false;
        if (e->kind == 2) { e->tpend = true; return; }
        if (e->kind == 1) {
            if (e->ops.trace) e->ops.trace(e->ops.user, 0, trace_flags(e->flags, e->stw), (uint16_t)(e->stw & 0x3FFu), e->buf, e->n, e->pt, e->npt);
            return;
        }
        if (!(e->flags & EMU_F_HW)) isodep_rx(&e->dep, e->buf, e->n, e->flags & 7u);      /* frames handled in hardware (layer 3) are only monitor output */
    }
}
