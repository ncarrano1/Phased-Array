/* PE44820 phase shifters on one serial bus. Channels 0-3 are the array elements (addresses 0-3, set
   by A0/A1 on the board); channel 4 is the coupon, address 4, driven through header J6. */
#pragma once
#include <stdint.h>

#define PS_CHANNELS 5
#define PS_STATES 512   /* 9-bit word: D0-D7 plus OPT (AN45 narrowband operation) */

void ps_init(void);                     /* pins, and every channel to state 0 */
void ps_set(int ch, uint16_t state);    /* ch 0..4, state 0..511 */
uint16_t ps_get(int ch);
