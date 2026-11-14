/* ISO/IEC 14443-4 (ISO-DEP) card side for the card emulation: RATS/ATS, I/R/S blocks, chaining in both directions, S(WTX), S(DESELECT), retransmission.
 * Pure C, no hardware access: frames go out through callbacks (the FPGA appends the CRC_A). Own implementation from the standard text.
 *
 * Block number rules (PICC side): the PICC block number starts at 1 and is toggled when a new I-block (or the acknowledge of a chained I-block) arrives, so the answer
 * carries the number of the request. A repeated block number means the reader did not get the answer: the last frame is sent again.
 * Waiting time extension: after a complete C-APDU went to the host the engine sends S(WTX) requests until the host answers, so that the host may take as long as it needs
 * (FWT = 302 us * 2^FWI; first request after 40 % of FWT, then every 40 % of FWT * WTXM; the reader's S(WTX) response restarts the timer). */
#ifndef ISODEP_H
#define ISODEP_H
#include <stdint.h>
#include <stdbool.h>

#define ISODEP_MAX_APDU   1100u    /* longest C-APDU / R-APDU (reassembly and chunk buffers) */
#define ISODEP_MAX_FRAME  125u     /* longest frame without CRC the hardware can send (127 bytes buffer) */

/* flags of a received frame (FIFO header, gateware/rtl/emu_core.v) */
#define EMU_F_SHORT   0x1u
#define EMU_F_PARERR  0x2u
#define EMU_F_CRCOK   0x4u
#define EMU_F_HW      0x8u

typedef struct {
    void     (*send)(void *user, const uint8_t *frame, unsigned len, bool append_crc);
    void     (*apdu)(void *user, const uint8_t *apdu, unsigned len);     /* complete C-APDU for the host */
    void     (*deselect)(void *user);                                    /* S(DESELECT) answered: leave the protocol state (halt) */
    uint32_t (*now_ms)(void *user);
    void      *user;
} isodep_ops_t;

typedef struct {
    isodep_ops_t ops;
    uint8_t  ats[32]; uint8_t ats_len;        /* answer to RATS incl. TL */
    uint8_t  fwi, wtxm;                       /* frame waiting time integer (from the ATS TB1), WTX multiplier 1..59 */
    /* state */
    bool     active;                          /* RATS seen */
    uint8_t  bn;                              /* PICC block number */
    unsigned frame_max;                       /* longest frame we may send (reader's FSD, limited by the hardware) */
    uint8_t  cid; bool use_cid;
    enum { DEP_IDLE = 0, DEP_RX_CHAIN, DEP_WAIT_HOST, DEP_TX_CHAIN } ph;
    uint8_t  rx[ISODEP_MAX_APDU]; unsigned rx_len;
    uint8_t  tx[ISODEP_MAX_APDU]; unsigned tx_len, tx_pos;
    uint8_t  last[ISODEP_MAX_FRAME]; unsigned last_len;
    uint32_t t_wait, wait_ms;
} isodep_t;

/* default ATS: TL=5, T0=0x75 (TA, TB, TC present, FSCI=5: 64 byte frames), TA1=0 (106 kbit/s only), TB1=(FWI<<4)|SFGI, TC1=0 (no CID, no NAD) */
void isodep_init(isodep_t *d, const isodep_ops_t *ops, uint8_t fwi, uint8_t wtxm);
void isodep_reset(isodep_t *d);                                           /* field lost or deselected */
void isodep_rx(isodep_t *d, const uint8_t *frame, unsigned len, unsigned flags);   /* frame as received, with CRC */
bool isodep_host_response(isodep_t *d, const uint8_t *rapdu, unsigned len);        /* R-APDU from the host; false if no command is pending */
void isodep_poll(isodep_t *d);                                            /* call regularly: S(WTX) timer */
#endif
