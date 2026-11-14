/* Sketch, not compiled (needs the Pico SDK). */
#include "fpga_config.h"
#include "pico/stdlib.h"
#include "hardware/spi.h"
#include "hardware/gpio.h"

#define PIN_DCLK     10
#define PIN_DATA0    11
#define PIN_NCONFIG  26
#define PIN_CONF_DONE 27
#define PIN_NSTATUS  28
#define CONFIG_HZ    10000000u      /* well below the DCLK limit of the Cyclone III family (up to 133 MHz for PS); raise after the first successful load */

static bool wait_level(uint pin, bool level, uint32_t timeout_us)
{
    absolute_time_t t = make_timeout_time_us(timeout_us);
    while (gpio_get(pin) != level) if (absolute_time_diff_us(get_absolute_time(), t) < 0) return false;
    return true;
}

bool fpga_configure(const uint8_t *rbf, size_t len)
{
    gpio_init(PIN_NCONFIG); gpio_set_dir(PIN_NCONFIG, GPIO_OUT); gpio_put(PIN_NCONFIG, 0);   /* the 10 k pull-up on the board holds nCONFIG high when it is an input */
    gpio_init(PIN_CONF_DONE); gpio_set_dir(PIN_CONF_DONE, GPIO_IN);
    gpio_init(PIN_NSTATUS); gpio_set_dir(PIN_NSTATUS, GPIO_IN);
    sleep_us(10);                                              /* nCONFIG low for much more than 500 ns */
    gpio_set_dir(PIN_NCONFIG, GPIO_IN);                        /* release */
    if (!wait_level(PIN_NSTATUS, true, 5000)) return false;    /* the device is ready for data */
    spi_init(spi1, CONFIG_HZ);
    spi_set_format(spi1, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(PIN_DCLK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_DATA0, GPIO_FUNC_SPI);
    spi_write_blocking(spi1, rbf, len);                        /* the -reverse file is meant for MSB first shifting (to be verified on the first board) */
    if (!gpio_get(PIN_NSTATUS)) return false;                  /* configuration error */
    static const uint8_t pad[64] = { 0 };
    for (int i = 0; i < 4 && !gpio_get(PIN_CONF_DONE); i++) spi_write_blocking(spi1, pad, sizeof pad);   /* extra clocks for the initialisation */
    return wait_level(PIN_CONF_DONE, true, 10000);
}
