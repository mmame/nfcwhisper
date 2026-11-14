/* Sketch (Pico SDK, not compiled yet). */
#include "fpga_if.h"
#include "hardware/spi.h"
#include "hardware/gpio.h"

#define PIN_MISO 16
#define PIN_CS   17
#define PIN_SCK  18
#define PIN_MOSI 19
#define SPI_HZ   8000000u          /* the FPGA samples SCK with 81.36 MHz (PLL): up to about 13 MHz possible, 8 MHz leaves margin */

static void cs(int level) { gpio_put(PIN_CS, level); }

void fpga_init(void)
{
    spi_init(spi0, SPI_HZ);
    spi_set_format(spi0, 16, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(PIN_MISO, GPIO_FUNC_SPI);
    gpio_set_function(PIN_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_MOSI, GPIO_FUNC_SPI);
    gpio_init(PIN_CS); gpio_set_dir(PIN_CS, GPIO_OUT); cs(1);
}

void fpga_reg_write(uint8_t addr, uint8_t value)
{
    uint16_t cmd = (uint16_t)(0x8000u | ((addr & 0x3Fu) << 8) | value);
    cs(0); spi_write16_blocking(spi0, &cmd, 1); cs(1);
}

uint8_t fpga_reg_read(uint8_t addr)
{
    uint16_t cmd = (uint16_t)(0x4000u | ((addr & 0x3Fu) << 8)), rx = 0, dummy = 0;
    cs(0); spi_write16_blocking(spi0, &cmd, 1); spi_write16_read16_blocking(spi0, &dummy, &rx, 1); cs(1);
    return (uint8_t)rx;
}

unsigned fpga_fifo_level(void)
{
    unsigned lo = fpga_reg_read(REG_LEVEL_LO), hi = fpga_reg_read(REG_LEVEL_HI) & 0x03u;
    return (hi << 8) | lo;
}

unsigned fpga_fifo_read(uint16_t *buf, unsigned max_words)
{
    unsigned n = fpga_fifo_level();
    if (n > max_words) n = max_words;
    if (!n) return 0;
    uint16_t cmd = 0x0000, dummy[1] = { 0 };
    cs(0);
    spi_write16_blocking(spi0, &cmd, 1);
    for (unsigned i = 0; i < n; i++) spi_write16_read16_blocking(spi0, dummy, &buf[i], 1);   /* TODO: DMA for the type A rate */
    cs(1);
    return n;
}

void fpga_emu_config(const uint8_t *uid, unsigned uid_len, uint16_t atqa, uint8_t sak)
{
    for (unsigned i = 0; i < 7; i++) fpga_reg_write((uint8_t)(REG_EM_UID + i), i < uid_len ? uid[i] : 0);
    fpga_reg_write(REG_EM_ATQA0, (uint8_t)atqa); fpga_reg_write(REG_EM_ATQA1, (uint8_t)(atqa >> 8));
    fpga_reg_write(REG_EM_SAK, sak);
    fpga_reg_write(REG_EM_CTRL, (uint8_t)(0x01 | (uid_len == 7 ? 0x02 : 0)));
}

void fpga_emu_tx(const uint8_t *frame, unsigned len, bool append_crc)
{
    uint16_t buf[130]; unsigned k = 0;
    if (len > 125) return;
    buf[k++] = (uint16_t)(0x8000u | (REG_EM_TXCTL << 8) | 0x04u);                       /* clear the buffer */
    for (unsigned i = 0; i < len; i++) buf[k++] = (uint16_t)(0x8000u | (REG_EM_TXDATA << 8) | frame[i]);
    buf[k++] = (uint16_t)(0x8000u | (REG_EM_TXCTL << 8) | (append_crc ? 0x03u : 0x01u)); /* go: starts when the frame delay time is over */
    cs(0); spi_write16_blocking(spi0, buf, k); cs(1);
}
