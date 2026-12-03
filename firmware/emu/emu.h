/* Card emulation glue: parses the FIFO words of the gateware in emulation mode into frames, feeds the ISO-DEP engine, forwards the engine's frames to the FPGA.
 * Word format (gateware/rtl/emu_core.v): header {4'hE, flags[3:0], 1'b0, nbytes[6:0]}, then the frame bytes two per word {byte 2k+1, byte 2k}.
 * Trace words (monitor on): {4'hC, flags, 1'b0, nbytes} + status {1'b0, lastx, ok, bad, par_err, ovf, nbits[9:0]} + pause count + pause spacings (two per word, clocks / 4) + bytes = reader frame; {4'hD, 4'h0, 1'b0, len} + bytes (as driven) + {4'hB, 11'b0, parity error} = transmitted frame. */
#ifndef EMU_H
#define EMU_H
#include "isodep.h"

typedef struct {
    void     (*hw_tx)(void *user, const uint8_t *frame, unsigned len, bool append_crc);     /* load the answer buffer of the FPGA and start it */
    void     (*hw_cmd)(void *user, uint8_t cmd);                                           /* register 31: 1 = halt, 2 = idle */
    void     (*host_apdu)(void *user, const uint8_t *apdu, unsigned len);
    uint32_t (*now_ms)(void *user);
    /* trace of the air interface (gateware `monitor`): dir 0 = reader frame (flags: bit0 short, bit1 parity error, bit2 CRC ok, bit3 handled in hardware, bit4 framing valid,
     * bit5 pause spacing bad, bit6 overflow, bit7 last pause was an X), dir 1 = what the card modulated (flags bit1 = parity error in the transmitted bits); nbits = bits received (dir 0) */
    void     (*trace)(void *user, uint8_t dir, uint8_t flags, uint16_t nbits, const uint8_t *data, unsigned len, const uint8_t *pts, unsigned npt);   /* pts: spacing of the last pauses of a reader frame in clocks / 4 */
    void      *user;
} emu_ops_t;

typedef struct {
    isodep_t   dep;
    emu_ops_t  ops;
    uint8_t    buf[130];
    unsigned   n, got, flags;
    bool       in_frame;
    uint8_t    kind;              /* 0 = frame for the ISO-DEP engine (E), 1 = trace of a reader frame (C), 2 = trace of a transmitted frame (D) */
    uint8_t    stage;             /* trace frame (C): 0 = status word expected, 1 = pause count, 2 = pause spacings, 3 = bytes */
    uint16_t   stw; uint8_t npt, ptn, pt[16];
    uint8_t    tbuf[130]; unsigned tn; bool tpend;
} emu_t;

void emu_init(emu_t *e, const emu_ops_t *ops, uint8_t fwi, uint8_t wtxm);
void emu_reset(emu_t *e);                                         /* field lost / emulation started */
void emu_feed_word(emu_t *e, uint16_t w);
static inline bool emu_host_rapdu(emu_t *e, const uint8_t *r, unsigned n) { return isodep_host_response(&e->dep, r, n); }
static inline void emu_poll(emu_t *e) { isodep_poll(&e->dep); }
#endif
