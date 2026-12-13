/* Detector board firmware: reads the AD8318 log detector with the STM32's 12-bit ADC and reports it
   over USB serial. Conversion from volts to dBm is left to the PC (it needs the calibration curve).

   Pins (hardware/detector_board, U3):
     PA1  ADC_IN1  DET_ADC   AD8318 VOUT through 1 k / RC filter (about 0.5-2.1 V, falling with power)
     PA2  ADC_IN2  DET_TEMP  AD8318 TEMP output
     PA3           LNA_PD    TRF37D73 power down: high = off (for reading the detector floor)
     PA8           LED_STAT  status LED, active high */
#include "cli.h"
#include "system.h"
#include "usb_cdc.h"

#define CH_DET 1
#define CH_TEMP 2
#define CH_VREF 17
#define MAX_SAMPLES 65535

const char board_name[] = "DETECTOR";
const char usb_product[] = "Phased Array - Detector Board";
const uint16_t usb_max_ma = 200;
const char board_help[] = "READ [n] TEMP? [n] VDDA? LNA ON|OFF LNA? LED ON|OFF|AUTO STATUS?";

static bool lna_on = true;
static enum { LED_AUTO, LED_ON, LED_OFF } led_mode = LED_AUTO;
static uint32_t last_read_ms;

static void adc_init(void) {
    gpio_analog(GPIOA, 1);
    gpio_analog(GPIOA, 2);
    RCC->APB2ENR |= RCC_APB2ENR_ADCEN;
    ADC1->CFGR2 = 2u << 30;          /* ADC clock = PCLK / 4 = 12 MHz (14 MHz maximum) */
    ADC1->CR = ADC_CR_ADCAL;          /* calibrate with the ADC disabled */
    while (ADC1->CR & ADC_CR_ADCAL) {
    }
    ADC1->SMPR = 7u;                  /* 239.5 cycles: about 21 us per conversion, for the high-impedance source */
    ADC_CCR |= ADC_CCR_VREFEN;
    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR = ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY)) {
    }
}

static uint16_t adc_read(int ch) {
    ADC1->CHSELR = 1u << ch;
    ADC1->CR |= ADC_CR_ADSTART;
    while (!(ADC1->ISR & ADC_ISR_EOC)) {
    }
    return (uint16_t)ADC1->DR;
}

/* VDDA in millivolts from the internal reference and its factory calibration (taken at 3.3 V). */
static uint32_t vdda_mv(void) {
    uint32_t sum = 0;
    for (int i = 0; i < 64; i++) sum += adc_read(CH_VREF);
    return (3300u * VREFINT_CAL * 64u + sum / 2) / sum;
}

static uint32_t isqrt64(uint64_t x) {
    uint64_t r = 0, bit = 1ull << 62;
    while (bit > x) bit >>= 2;
    while (bit) {
        if (x >= r + bit) {
            x -= r + bit;
            r = (r >> 1) + bit;
        } else {
            r >>= 1;
        }
        bit >>= 2;
    }
    return (uint32_t)r;
}

/* Average n readings of a channel. Mean and standard deviation in hundredths of a millivolt. */
static void measure(int ch, uint32_t n, int32_t *mean_x100, int32_t *std_x100) {
    uint32_t vdda = vdda_mv();
    uint64_t sum = 0, sq = 0;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t r = adc_read(ch);
        sum += r;
        sq += (uint64_t)r * r;
    }
    uint64_t mean_c100 = (sum * 100u + n / 2) / n;                 /* counts x 100 */
    uint64_t num = sq * n - sum * sum;                             /* n^2 x variance, counts^2 */
    uint64_t nn = (uint64_t)n * n;
    uint64_t var_c2_x1e4 = num < (1ull << 50) ? num * 10000u / nn : num / nn * 10000u; /* avoid overflow */
    *mean_x100 = (int32_t)((mean_c100 * vdda + 2047) / 4095);
    *std_x100 = (int32_t)(((uint64_t)isqrt64(var_c2_x1e4) * vdda + 2047) / 4095);
}

static bool parse_n(int argc, char **argv, uint32_t def, uint32_t *n) {
    int32_t v = (int32_t)def;
    if (argc >= 2 && (!parse_int(argv[1], &v) || v < 1 || v > MAX_SAMPLES)) return false;
    *n = (uint32_t)v;
    return true;
}

static void set_lna(bool on) {
    lna_on = on;
    gpio_write(GPIOA, 3, !on);
    delay_ms(2); /* LNA turn-on and detector settling */
}

bool board_command(int argc, char **argv) {
    const char *c = argv[0];
    uint32_t n;
    int32_t mean, sd;

    if (word_is(c, "READ")) { /* OK <mean mV> <std dev mV> <n> */
        if (!parse_n(argc, argv, 256, &n)) {
            reply_err("READ [n 1..65535]");
            return true;
        }
        measure(CH_DET, n, &mean, &sd);
        last_read_ms = millis();
        reply_ok();
        put_str(" ");
        put_fixed(mean, 2);
        put_str(" ");
        put_fixed(sd, 2);
        put_str(" ");
        put_int((int32_t)n);
        reply_end();
    } else if (word_is(c, "TEMP?")) {
        if (!parse_n(argc, argv, 64, &n)) {
            reply_err("TEMP? [n 1..65535]");
            return true;
        }
        measure(CH_TEMP, n, &mean, &sd);
        reply_ok();
        put_str(" ");
        put_fixed(mean, 2);
        reply_end();
    } else if (word_is(c, "VDDA?")) {
        reply_ok();
        put_str(" ");
        put_int((int32_t)vdda_mv());
        reply_end();
    } else if (word_is(c, "LNA") && argc == 2) {
        if (word_is(argv[1], "ON")) set_lna(true);
        else if (word_is(argv[1], "OFF")) set_lna(false);
        else {
            reply_err("LNA ON|OFF");
            return true;
        }
        reply_ok();
        reply_end();
    } else if (word_is(c, "LNA?")) {
        reply_ok();
        put_str(lna_on ? " 1" : " 0");
        reply_end();
    } else if (word_is(c, "LED") && argc == 2) {
        if (word_is(argv[1], "AUTO")) led_mode = LED_AUTO;
        else if (word_is(argv[1], "ON")) led_mode = LED_ON;
        else if (word_is(argv[1], "OFF")) led_mode = LED_OFF;
        else {
            reply_err("LED ON|OFF|AUTO");
            return true;
        }
        reply_ok();
        reply_end();
    } else if (word_is(c, "STATUS?")) {
        reply_ok();
        put_str(lna_on ? " LNA=1" : " LNA=0");
        put_str(" VDDA=");
        put_int((int32_t)vdda_mv());
        reply_end();
    } else {
        return false;
    }
    return true;
}

/* LED, automatic mode: blinks briefly on each reading, otherwise a short blink every two seconds. */
static void update_led(void) {
    uint32_t t = millis();
    int on;
    if (led_mode != LED_AUTO) on = led_mode == LED_ON;
    else on = (t - last_read_ms < 30) || (t % 2000) < 50;
    gpio_write(GPIOA, 8, on);
}

int main(void) {
    system_init();
    gpio_output(GPIOA, 8, 1);
    gpio_output(GPIOA, 3, 0); /* LNA on */
    adc_init();
    usb_init();
    for (;;) {
        cli_poll();
        update_led();
    }
}
