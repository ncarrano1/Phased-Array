/* ADF4351 synthesizer: 25 MHz reference, 25 MHz PFD, 1 MHz steps. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define ADF_FREQ_MIN_MHZ 35
#define ADF_FREQ_MAX_MHZ 4400

void adf_init(void);                      /* pins, chip enabled, programmed to 2450 MHz, RF off */
bool adf_set_freq(uint32_t mhz);          /* false if out of range */
void adf_set_power(int code);             /* 0..3 = -4, -1, +2, +5 dBm at the chip output */
void adf_set_rf(bool on);
uint32_t adf_freq(void);
int adf_power(void);
bool adf_rf(void);
bool adf_locked(void);
