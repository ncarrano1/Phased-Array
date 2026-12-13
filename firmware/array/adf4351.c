/* ADF4351 programming (data sheet Rev. A, Figures 24-29).

   Reference 25 MHz, R = 1, no doubler, so fPFD = 25 MHz. The VCO (2.2-4.4 GHz) feeds the N counter
   directly (fundamental feedback) and the output divider (1..64) brings it down to the RF frequency:
       f_VCO = f_RF x divider = (INT + FRAC/MOD) x 25 MHz,  MOD = 25, so 1 MHz VCO steps.
   2450 MHz is INT = 98, FRAC = 0: integer-N, which gets the integer-N settings the data sheet
   recommends (LDF = 1, LDP = 6 ns, antibacklash 3 ns, charge cancellation on). */
#include "adf4351.h"

#include "pins.h"

#define PFD_MHZ 25u
#define MOD 25u
#define CP_CODE 7u    /* 2.50 mA with RSET = 5.1 k; the loop filter was designed for it */
#define BS_DIV 200u   /* band select clock 25 MHz / 200 = 125 kHz, the data sheet maximum */

static uint32_t freq_mhz = 2450;
static int power_code = 3;
static bool rf_on;

static void write_reg(uint32_t v) {
    /* 32 bits, MSB first, clocked on the rising edge; LE rising loads the register */
    for (int i = 31; i >= 0; i--) {
        gpio_write(SYN_DATA_PORT, SYN_DATA_PIN, (v >> i) & 1u);
        spin(2);
        gpio_write(SYN_CLK_PORT, SYN_CLK_PIN, 1);
        spin(2);
        gpio_write(SYN_CLK_PORT, SYN_CLK_PIN, 0);
    }
    spin(2);
    gpio_write(SYN_LE_PORT, SYN_LE_PIN, 1);
    spin(2);
    gpio_write(SYN_LE_PORT, SYN_LE_PIN, 0);
}

static void program(void) {
    uint32_t div_sel = 0;
    while (div_sel < 6 && freq_mhz * (1u << div_sel) < 2200u) div_sel++;
    uint32_t vco = freq_mhz << div_sel;
    uint32_t intv = vco / PFD_MHZ, frac = vco % PFD_MHZ;
    bool int_n = frac == 0;

    uint32_t r0 = (intv << 15) | (frac << 3) | 0u;
    uint32_t r1 = (1u << 27) /* prescaler 8/9 (INT >= 88 here) */ | (1u << 15) /* phase 1 */ | (MOD << 3) | 1u;
    uint32_t r2 = (6u << 26) /* MUXOUT digital lock detect, to TP1 */ | (1u << 14) /* R = 1 */ |
                  (CP_CODE << 9) | (int_n ? (1u << 8) | (1u << 7) : 0u) /* LDF, LDP */ |
                  (1u << 6) /* positive PD polarity */ | 2u;
    uint32_t r3 = (int_n ? (1u << 22) | (1u << 21) : 0u) /* ABP 3 ns, charge cancel */ | (150u << 3) | 3u;
    uint32_t r4 = (1u << 23) /* fundamental feedback */ | (div_sel << 20) | (BS_DIV << 12) |
                  (1u << 10) /* mute till lock detect */ | ((rf_on ? 1u : 0u) << 5) |
                  ((uint32_t)power_code << 3) | 4u;
    uint32_t r5 = (1u << 22) /* LD pin: digital lock detect */ | (3u << 19) /* reserved, must be 11 */ | 5u;

    write_reg(r5);
    write_reg(r4);
    write_reg(r3);
    write_reg(r2);
    write_reg(r1);
    write_reg(r0); /* R0 last: starts the VCO band selection */
}

void adf_init(void) {
    gpio_output(SYN_LE_PORT, SYN_LE_PIN, 0);
    gpio_output(SYN_CLK_PORT, SYN_CLK_PIN, 0);
    gpio_output(SYN_DATA_PORT, SYN_DATA_PIN, 0);
    gpio_output(SYN_PDBRF_PORT, SYN_PDBRF_PIN, 0);
    gpio_output(SYN_CE_PORT, SYN_CE_PIN, 0);
    gpio_input(SYN_LD_PORT, SYN_LD_PIN, PULL_DOWN);
    delay_ms(5);
    gpio_write(SYN_CE_PORT, SYN_CE_PIN, 1);
    delay_ms(5);
    program();
}

bool adf_set_freq(uint32_t mhz) {
    if (mhz < ADF_FREQ_MIN_MHZ || mhz > ADF_FREQ_MAX_MHZ) return false;
    freq_mhz = mhz;
    program();
    return true;
}

void adf_set_power(int code) {
    power_code = code & 3;
    program();
}

void adf_set_rf(bool on) {
    rf_on = on;
    program();
    gpio_write(SYN_PDBRF_PORT, SYN_PDBRF_PIN, on);
}

uint32_t adf_freq(void) { return freq_mhz; }
int adf_power(void) { return power_code; }
bool adf_rf(void) { return rf_on; }
bool adf_locked(void) { return gpio_read(SYN_LD_PORT, SYN_LD_PIN); }
