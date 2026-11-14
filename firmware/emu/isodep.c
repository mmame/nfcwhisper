/* ISO-DEP card side, see isodep.h. */
#include <string.h>
#include "isodep.h"

static const uint16_t fsd_table[9] = { 16, 24, 32, 40, 48, 64, 96, 128, 256 };

static uint32_t fwt_ms(const isodep_t *d)               /* FWT = 302 us * 2^FWI, rounded up */
{
    return (302u << d->fwi) / 1000u + 1u;
}

static void send_frame(isodep_t *d, const uint8_t *f, unsigned n, bool keep)
{
    if (keep) { memcpy(d->last, f, n); d->last_len = n; }
    d->ops.send(d->ops.user, f, n, true);
}

static unsigned put_head(isodep_t *d, uint8_t *f, uint8_t pcb)         /* PCB and CID (if the reader uses one); returns the header length */
{
    if (d->use_cid) { f[0] = pcb | 0x08; f[1] = d->cid; return 2; }
    f[0] = pcb; return 1;
}

void isodep_reset(isodep_t *d)
{
    d->active = false; d->ph = DEP_IDLE; d->rx_len = d->tx_len = d->tx_pos = 0; d->last_len = 0; d->bn = 1; d->use_cid = false;
}

void isodep_init(isodep_t *d, const isodep_ops_t *ops, uint8_t fwi, uint8_t wtxm)
{
    memset(d, 0, sizeof *d);
    d->ops = *ops; d->fwi = fwi > 14 ? 14 : fwi; d->wtxm = (wtxm < 1 || wtxm > 59) ? 10 : wtxm;
    static const uint8_t ats_def[5] = { 0x05, 0x75, 0x00, 0x00, 0x00 };
    memcpy(d->ats, ats_def, 5); d->ats_len = 5; d->ats[3] = (uint8_t)(d->fwi << 4);        /* TB1: FWI, SFGI = 0 */
    isodep_reset(d);
}

static void send_next_chunk(isodep_t *d)
{
    uint8_t f[ISODEP_MAX_FRAME];
    unsigned hl = put_head(d, f, 0x02), room = d->frame_max - hl, left = d->tx_len - d->tx_pos;
    unsigned n = left > room ? room : left;
    bool chain = left > n;
    f[0] = (uint8_t)(0x02 | (d->bn & 1) | (chain ? 0x10 : 0) | (d->use_cid ? 0x08 : 0));
    memcpy(f + hl, d->tx + d->tx_pos, n);
    d->tx_pos += n;
    d->ph = chain ? DEP_TX_CHAIN : DEP_IDLE;
    send_frame(d, f, hl + n, true);
}

static void send_ack(isodep_t *d)                         /* R(ACK) with the current block number */
{
    uint8_t f[2]; unsigned hl = put_head(d, f, (uint8_t)(0xA2 | (d->bn & 1)));
    send_frame(d, f, hl, true);
}

static void resend_last(isodep_t *d)
{
    if (d->last_len) d->ops.send(d->ops.user, d->last, d->last_len, true);
}

static void do_rats(isodep_t *d, uint8_t param)
{
    unsigned fsdi = param >> 4;
    unsigned fsd = fsdi > 8 ? 256u : fsd_table[fsdi];
    unsigned lim = fsd - 2u;                              /* CRC is not counted in our buffers */
    d->frame_max = lim > ISODEP_MAX_FRAME ? ISODEP_MAX_FRAME : lim;
    isodep_reset(d);
    d->active = true; d->bn = 1;
    d->ops.send(d->ops.user, d->ats, d->ats_len, true);
}

void isodep_rx(isodep_t *d, const uint8_t *f, unsigned n, unsigned flags)
{
    if ((flags & (EMU_F_SHORT | EMU_F_PARERR)) || !(flags & EMU_F_CRCOK) || n < 3) return;
    n -= 2;                                               /* strip the CRC */
    uint8_t pcb = f[0];
    if (pcb == 0xE0 && n == 2) { do_rats(d, f[1]); return; }
    if (!d->active) return;
    if ((pcb & 0xF0) == 0xD0) {                            /* PPS request: only 106 kbit/s is offered, echo PPSS */
        uint8_t r = pcb; d->ops.send(d->ops.user, &r, 1, true); return;
    }
    unsigned hl = 1;
    if (pcb & 0x08) { d->cid = n > 1 ? f[1] : 0; d->use_cid = true; hl++; }
    if ((pcb & 0xC2) == 0x02 && (pcb & 0x04)) hl++;        /* NAD byte (not supported by the ATS, skipped if sent) */
    if (hl > n) return;
    if ((pcb & 0xC2) == 0x02) {                            /* I-block */
        uint8_t nr = pcb & 1;
        if (nr == (uint8_t)(d->bn ^ 1)) {                  /* new block */
            d->bn = nr;
            if (d->ph != DEP_RX_CHAIN) d->rx_len = 0;
            if (d->rx_len + (n - hl) > sizeof d->rx) { d->rx_len = 0; d->ph = DEP_IDLE; return; }     /* too long: dropped, the reader will time out */
            memcpy(d->rx + d->rx_len, f + hl, n - hl); d->rx_len += n - hl;
            if (pcb & 0x10) { d->ph = DEP_RX_CHAIN; send_ack(d); }
            else {
                d->ph = DEP_WAIT_HOST; d->t_wait = d->ops.now_ms(d->ops.user); d->wait_ms = fwt_ms(d) * 4u / 10u;
                d->ops.apdu(d->ops.user, d->rx, d->rx_len);
                d->rx_len = 0;
            }
        } else if (d->ph != DEP_WAIT_HOST) resend_last(d);   /* same number again: the answer got lost (while the host still works the next S(WTX) comes) */
    } else if ((pcb & 0xE6) == 0xA2) {                     /* R-block */
        bool nak = (pcb & 0x10) != 0; uint8_t nr = pcb & 1;
        if (!nak && nr != d->bn && d->ph == DEP_TX_CHAIN) { d->bn ^= 1; send_next_chunk(d); }
        else if (d->last_len) resend_last(d);
    } else if ((pcb & 0xC7) == 0xC2) {                     /* S-block */
        unsigned type = (pcb >> 4) & 3;
        if (type == 0) {                                   /* DESELECT: echo, leave the protocol */
            uint8_t r[2]; unsigned h = put_head(d, r, 0xC2);
            d->ops.send(d->ops.user, r, h, true);
            isodep_reset(d);
            d->ops.deselect(d->ops.user);
        } else if (type == 3) {                            /* WTX response: the reader waits FWT * WTXM from now */
            if (d->ph == DEP_WAIT_HOST) { d->t_wait = d->ops.now_ms(d->ops.user); d->wait_ms = fwt_ms(d) * d->wtxm * 4u / 10u; }
        }
    }
}

bool isodep_host_response(isodep_t *d, const uint8_t *r, unsigned n)
{
    if (!d->active || d->ph != DEP_WAIT_HOST || n > sizeof d->tx) return false;
    memcpy(d->tx, r, n); d->tx_len = n; d->tx_pos = 0;
    d->bn &= 1;
    send_next_chunk(d);
    return true;
}

void isodep_poll(isodep_t *d)
{
    if (!d->active || d->ph != DEP_WAIT_HOST) return;
    uint32_t now = d->ops.now_ms(d->ops.user);
    if ((uint32_t)(now - d->t_wait) < d->wait_ms) return;
    uint8_t f[3]; unsigned hl = put_head(d, f, 0xF2);
    f[hl] = d->wtxm;
    send_frame(d, f, hl + 1, true);
    d->t_wait = now; d->wait_ms = fwt_ms(d) * d->wtxm * 4u / 10u;       /* if the reader does not answer: try again later */
}
