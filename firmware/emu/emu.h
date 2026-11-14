/* Card emulation glue: parses the FIFO words of the gateware in emulation mode into frames, feeds the ISO-DEP engine, forwards the engine's frames to the FPGA.
 * Word format (gateware/rtl/emu_core.v): header {4'hE, flags[3:0], 1'b0, nbytes[6:0]}, then the frame bytes two per word {byte 2k+1, byte 2k}. */
#ifndef EMU_H
#define EMU_H
#include "isodep.h"

typedef struct {
    void     (*hw_tx)(void *user, const uint8_t *frame, unsigned len, bool append_crc);     /* load the answer buffer of the FPGA and start it */
    void     (*hw_cmd)(void *user, uint8_t cmd);                                           /* register 31: 1 = halt, 2 = idle */
    void     (*host_apdu)(void *user, const uint8_t *apdu, unsigned len);
    uint32_t (*now_ms)(void *user);
    void      *user;
} emu_ops_t;

typedef struct {
    isodep_t   dep;
    emu_ops_t  ops;
    uint8_t    buf[130];
    unsigned   n, got, flags;
    bool       in_frame;
} emu_t;

void emu_init(emu_t *e, const emu_ops_t *ops, uint8_t fwi, uint8_t wtxm);
void emu_reset(emu_t *e);                                         /* field lost / emulation started */
void emu_feed_word(emu_t *e, uint16_t w);
static inline bool emu_host_rapdu(emu_t *e, const uint8_t *r, unsigned n) { return isodep_host_response(&e->dep, r, n); }
static inline void emu_poll(emu_t *e) { isodep_poll(&e->dep); }
#endif
