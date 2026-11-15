/* Passive serial configuration of the AGM AG10KL144, see fpga_config.h. Only syntax-checked against stub headers (Pico SDK not installed). */
#include "fpga_config.h"
#include "pico/stdlib.h"
#include "hardware/spi.h"
#include "hardware/gpio.h"

#define PIN_DCLK      10
#define PIN_DATA0     11
#define PIN_NCONFIG   26
#define PIN_CONF_DONE 27
#define PIN_NSTATUS   28
#define CONFIG_HZ     10000000u      /* well below the DCLK limit of the Cyclone III family (133 MHz for PS); raise after the first successful load */
#define POR_WAIT_US   300000u        /* standard power-on reset of the device: up to about 200 ms */
#define ATTEMPTS      3

static const char *last_error = "";
const char *fpga_config_last_error(void) { return last_error; }

static bool wait_level(unsigned pin, bool level, uint32_t timeout_us)
{
    absolute_time_t t = make_timeout_time_us(timeout_us);
    while (gpio_get(pin) != level) if (absolute_time_diff_us(get_absolute_time(), t) < 0) return false;
    return true;
}

static bool attempt(const uint8_t *rbf, size_t len)
{
    gpio_put(PIN_NCONFIG, 0); gpio_set_dir(PIN_NCONFIG, GPIO_OUT);                   /* start a (new) configuration */
    sleep_us(20);                                                                     /* nCONFIG low for much more than 500 ns */
    if (gpio_get(PIN_NSTATUS)) { last_error = "nSTATUS did not follow nCONFIG low (wiring, power, or device not powered)"; gpio_set_dir(PIN_NCONFIG, GPIO_IN); return false; }
    gpio_set_dir(PIN_NCONFIG, GPIO_IN);                                               /* release: the 10 k pull-up takes nCONFIG high */
    if (!wait_level(PIN_NSTATUS, true, 5000)) { last_error = "nSTATUS stayed low after nCONFIG was released"; return false; }
    sleep_us(10);                                                                     /* a few us before the first DCLK edge */
    spi_init(spi1, CONFIG_HZ);
    spi_set_format(spi1, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);                   /* DCLK idles low, data changes on the falling and is latched on the rising edge */
    gpio_set_function(PIN_DCLK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_DATA0, GPIO_FUNC_SPI);
    spi_write_blocking(spi1, rbf, len);
    if (!gpio_get(PIN_NSTATUS)) { last_error = "nSTATUS went low during the transfer (configuration error: CRC, wrong bit order or wrong file)"; return false; }
    static const uint8_t pad[64] = { 0 };
    for (int i = 0; i < 4; i++) spi_write_blocking(spi1, pad, sizeof pad);            /* 2048 extra clocks: initialisation needs at least 300, sent whether CONF_DONE is high or not */
    if (!wait_level(PIN_CONF_DONE, true, 10000)) { last_error = "CONF_DONE stayed low (incomplete or rejected bitstream)"; return false; }
    return true;
}

bool fpga_configure(const uint8_t *rbf, size_t len)
{
    gpio_init(PIN_NCONFIG);                                                            /* input with the output latch low (gpio_init): high through the board's pull-up, driven low only as an output */
    gpio_init(PIN_CONF_DONE); gpio_set_dir(PIN_CONF_DONE, GPIO_IN);
    gpio_init(PIN_NSTATUS); gpio_set_dir(PIN_NSTATUS, GPIO_IN);
    if (!wait_level(PIN_NSTATUS, true, POR_WAIT_US)) { last_error = "nSTATUS never went high after power-up (device in reset: supplies, nCE, MSEL?)"; return false; }
    bool ok = false;
    for (int i = 0; i < ATTEMPTS && !ok; i++) ok = attempt(rbf, len);
    if (ok) last_error = "";
    /* DCLK and DATA0 are configuration pins of the device: hand them back as inputs so that the RP2040 does not drive them in user mode */
    gpio_init(PIN_DCLK); gpio_set_dir(PIN_DCLK, GPIO_IN);
    gpio_init(PIN_DATA0); gpio_set_dir(PIN_DATA0, GPIO_IN);
    return ok;
}
