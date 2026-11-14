/* Unit test of the ISO-DEP engine and the FIFO word glue on the PC:
 *   gcc -Wall -Wextra -o test_isodep test_isodep.c ../emu/isodep.c ../emu/emu.c && ./test_isodep */
#include <stdio.h>
#include <string.h>
#include "../emu/isodep.h"
#include "../emu/emu.h"

static uint8_t sent[16][130]; static unsigned sent_len[16]; static int nsent;
static uint8_t apdu_buf[1100]; static unsigned apdu_len; static int napdu, ndesel;
static uint32_t now;
static void t_send(void *u, const uint8_t *f, unsigned n, bool crc) { (void)u; (void)crc; memcpy(sent[nsent], f, n); sent_len[nsent++] = n; }
static void t_apdu(void *u, const uint8_t *a, unsigned n) { (void)u; memcpy(apdu_buf, a, n); apdu_len = n; napdu++; }
static void t_desel(void *u) { (void)u; ndesel++; }
static uint32_t t_now(void *u) { (void)u; return now; }
static int errors;
static int g_txn, g_apdun; static uint8_t g_tx0[130]; static unsigned g_tx0n;
static void g_tx(void *u, const uint8_t *f, unsigned n, bool c) { (void)u; (void)c; memcpy(g_tx0, f, n); g_tx0n = n; g_txn++; }
static void g_cmd(void *u, uint8_t c) { (void)u; (void)c; }
static void g_host(void *u, const uint8_t *a, unsigned n) { (void)u; (void)a; (void)n; g_apdun++; }
#define CHECK(c, ...) do { if (!(c)) { errors++; printf("FAIL line %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void rxf(isodep_t *d, const uint8_t *f, unsigned n)       /* frame without CRC: append two dummy CRC bytes, flags CRC ok */
{
    uint8_t b[300]; memcpy(b, f, n); b[n] = b[n + 1] = 0; isodep_rx(d, b, n + 2, EMU_F_CRCOK);
}
static int match(int i, const uint8_t *e, unsigned n) { return i < nsent && sent_len[i] == n && !memcmp(sent[i], e, n); }

int main(void)
{
    isodep_ops_t ops = { t_send, t_apdu, t_desel, t_now, 0 };
    isodep_t d; isodep_init(&d, &ops, 8, 10);
    /* RATS with FSDI 5 (64 bytes), CID 0 */
    const uint8_t rats[2] = { 0xE0, 0x50 };
    rxf(&d, rats, 2);
    CHECK(nsent == 1 && sent_len[0] == 5 && sent[0][0] == 5 && sent[0][1] == 0x75 && sent[0][3] == 0x80, "ATS");
    CHECK(d.frame_max == 62, "frame_max %u", d.frame_max);
    /* I-block 0 with a SELECT APDU */
    const uint8_t i0[] = { 0x02, 0x00, 0xA4, 0x04, 0x00 };
    rxf(&d, i0, sizeof i0);
    CHECK(napdu == 1 && apdu_len == 4 && apdu_buf[1] == 0xA4, "apdu 1");
    const uint8_t r1[] = { 0x90, 0x00 };
    CHECK(isodep_host_response(&d, r1, 2), "host response accepted");
    const uint8_t e1[] = { 0x02, 0x90, 0x00 };
    CHECK(match(1, e1, 3), "I(0) answer");
    /* retransmission: same I-block again -> same answer */
    rxf(&d, i0, sizeof i0);
    CHECK(nsent == 3 && match(2, e1, 3) && napdu == 1, "resend");
    /* next I-block (number 1), answer must carry number 1 */
    const uint8_t i1[] = { 0x03, 0x80, 0xCA, 0x00, 0x00 };
    rxf(&d, i1, sizeof i1);
    CHECK(napdu == 2, "apdu 2");
    /* host is slow: S(WTX) after 40 % of FWT (FWI 8: 77 ms -> 31 ms) */
    now = 20; isodep_poll(&d); CHECK(nsent == 3, "no wtx yet");
    now = 40; isodep_poll(&d);
    const uint8_t ewtx[] = { 0xF2, 10 };
    CHECK(nsent == 4 && match(3, ewtx, 2), "S(WTX) request");
    now = 41; const uint8_t wtxr[] = { 0xF2, 10 }; rxf(&d, wtxr, 2);                 /* reader answers */
    now = 41 + 200; isodep_poll(&d); CHECK(nsent == 4, "no second wtx before 40%% of FWT*WTXM (%u ms)", (unsigned)d.wait_ms);
    now = 41 + 330; isodep_poll(&d); CHECK(nsent == 5 && match(4, ewtx, 2), "second S(WTX)");
    CHECK(isodep_host_response(&d, r1, 2), "late response");
    const uint8_t e2[] = { 0x03, 0x90, 0x00 };
    CHECK(match(5, e2, 3), "I(1) answer after WTX");
    CHECK(!isodep_host_response(&d, r1, 2), "no second response accepted");
    /* chained command from the reader: I(0, chain) + I(1) */
    nsent = 0; napdu = 0;
    const uint8_t c0[] = { 0x12, 0x01, 0x02, 0x03 }, c1[] = { 0x03, 0x04, 0x05 };
    rxf(&d, c0, sizeof c0);
    const uint8_t ack0[] = { 0xA2 };
    CHECK(nsent == 1 && match(0, ack0, 1) && napdu == 0, "R(ACK) for chaining");
    rxf(&d, c1, sizeof c1);
    CHECK(napdu == 1 && apdu_len == 5 && apdu_buf[0] == 1 && apdu_buf[4] == 5, "chained APDU assembled (%u bytes)", apdu_len);
    /* long response, 62 byte frames -> 61 byte chunks, chain: 150 bytes = 61 + 61 + 28 */
    uint8_t big[150]; for (unsigned k = 0; k < 150; k++) big[k] = (uint8_t)k;
    nsent = 0;
    CHECK(isodep_host_response(&d, big, 150), "long response");
    CHECK(nsent == 1 && sent_len[0] == 62 && sent[0][0] == 0x13 && sent[0][1] == 0 && sent[0][61] == 60, "first chunk: pcb %02x len %u", sent[0][0], sent_len[0]);
    const uint8_t ra[] = { 0xA2 };            /* the reader acknowledges with the toggled number (PICC number is 1 here, so 0) */
    rxf(&d, ra, 1);
    CHECK(nsent == 2 && sent[1][0] == 0x12 && sent_len[1] == 62, "second chunk: pcb %02x", sent[1][0]);
    const uint8_t rb[] = { 0xA3 };
    rxf(&d, rb, 1);
    CHECK(nsent == 3 && sent[2][0] == 0x03 && sent_len[2] == 1 + 28, "last chunk: pcb %02x len %u", sent[2][0], sent_len[2]);
    /* R(NAK) -> repeat the last frame */
    const uint8_t nk[] = { 0xB2 };
    rxf(&d, nk, 1);
    CHECK(nsent == 4 && sent[3][0] == 0x03, "NAK repeats");
    /* frame without the CRC flag is ignored */
    { uint8_t b[5] = { 0x02, 1, 2, 0, 0 }; int n1 = nsent; isodep_rx(&d, b, 5, 0); CHECK(nsent == n1, "bad CRC ignored"); }
    /* DESELECT */
    const uint8_t ds[] = { 0xC2 };
    int n0 = nsent; rxf(&d, ds, 1);
    CHECK(nsent == n0 + 1 && sent[n0][0] == 0xC2 && ndesel == 1 && !d.active, "deselect");

    /* glue: FIFO words as the gateware testbench produced them for a RATS frame (header e404, bytes e0 50, CRC) give the ATS; a hardware-handled frame is ignored */
    {
        static const uint8_t ok[2] = { 0x90, 0x00 };
        emu_t e; emu_ops_t eo = { g_tx, g_cmd, g_host, t_now, 0 };
        emu_init(&e, &eo, 8, 10);
        emu_feed_word(&e, 0xEC04); emu_feed_word(&e, 0x50E0); emu_feed_word(&e, 0xA5BC);       /* flag bit 3 = handled in hardware: ignored */
        CHECK(g_txn == 0, "hardware frame must be ignored");
        emu_feed_word(&e, 0xE404); emu_feed_word(&e, 0x50E0); emu_feed_word(&e, 0xA5BC);
        CHECK(g_txn == 1 && g_tx0n == 5 && g_tx0[1] == 0x75, "ATS through the glue");
        emu_feed_word(&e, 0xE406); emu_feed_word(&e, 0x0002); emu_feed_word(&e, 0xA400); emu_feed_word(&e, 0x0000);     /* bytes 02 00 a4 00 + crc */
        CHECK(g_apdun == 1, "APDU through the glue");
        emu_host_rapdu(&e, ok, 2);
        CHECK(g_txn == 2 && g_tx0n == 3 && g_tx0[0] == 0x02, "answer through the glue");
    }
    printf("isodep test: %d error(s)\n", errors);
    return errors != 0;
}
