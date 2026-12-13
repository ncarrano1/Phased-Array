/* PE44820 serial-addressable mode (data sheet DOC-43214-8.01, Figure 2 and Table 6).

   13-bit word, LSB first: D0-D7, OPT, A0-A3. SI is sampled on the rising edge of CLK (period 100 ns
   minimum, high and low 30 ns minimum); after the last rising edge, an LE pulse of at least 30 ns
   latches the word into the device whose address pins match A0-A3. The others ignore it, so all
   shifters share SI, CLK and LE. Bit-banged at roughly 1 us per bit, far inside the limits. */
#include "pe44820.h"

#include "pins.h"

static uint16_t state[PS_CHANNELS];

static void write_word(uint16_t word) {
    for (int i = 0; i < 13; i++) {
        gpio_write(PS_SI_PORT, PS_SI_PIN, (word >> i) & 1u);
        spin(6);
        gpio_write(PS_CLK_PORT, PS_CLK_PIN, 1);
        spin(6);
        gpio_write(PS_CLK_PORT, PS_CLK_PIN, 0);
    }
    spin(6);
    gpio_write(PS_LE_PORT, PS_LE_PIN, 1);
    spin(6);
    gpio_write(PS_LE_PORT, PS_LE_PIN, 0);
}

void ps_set(int ch, uint16_t s) {
    if (ch < 0 || ch >= PS_CHANNELS) return;
    s &= PS_STATES - 1;
    write_word((uint16_t)(s | ((unsigned)ch << 9))); /* channel number = address */
    state[ch] = s;
}

uint16_t ps_get(int ch) { return (ch >= 0 && ch < PS_CHANNELS) ? state[ch] : 0; }

void ps_init(void) {
    gpio_output(PS_LE_PORT, PS_LE_PIN, 0);
    gpio_output(PS_CLK_PORT, PS_CLK_PIN, 0);
    gpio_output(PS_SI_PORT, PS_SI_PIN, 0);
    for (int ch = 0; ch < PS_CHANNELS; ch++) ps_set(ch, 0);
}
