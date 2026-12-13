/* Clock, timing, GPIO and reset helpers shared by both boards. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "stm32f072.h"

#define TICK_HZ 10000u /* SysTick rate; board_tick() runs at this rate */

void system_init(void);             /* 48 MHz from HSI48, SysTick, GPIO clocks */
uint32_t millis(void);
void delay_ms(uint32_t ms);
void spin(uint32_t n);              /* about 83 ns per count at 48 MHz */
void system_reset(void);
void system_enter_dfu(void);        /* reset into the ST USB DFU bootloader */
const char *system_serial(void);    /* 24 hex digits from the factory unique ID */
void board_tick(void);              /* weak; called from SysTick at TICK_HZ */

enum { PULL_NONE = 0, PULL_UP = 1, PULL_DOWN = 2 };
void gpio_output(GPIO_t *port, int pin, int initial);
void gpio_input(GPIO_t *port, int pin, int pull);
void gpio_analog(GPIO_t *port, int pin);
static inline void gpio_write(GPIO_t *port, int pin, int v) { port->BSRR = v ? (1u << pin) : (1u << (pin + 16)); }
static inline int gpio_read(GPIO_t *port, int pin) { return (port->IDR >> pin) & 1u; }

void *memcpy(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);
