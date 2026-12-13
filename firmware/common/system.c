#include "system.h"

extern volatile uint32_t dfu_magic;
#define DFU_MAGIC 0xB007DF00u

static volatile uint32_t ticks;

void system_init(void) {
    /* SYSCLK = HSI48 (48 MHz). One flash wait state above 24 MHz. USB also runs from HSI48,
       trimmed to the host's start-of-frame by the CRS (enabled in usb_init). */
    RCC->CR2 |= RCC_CR2_HSI48ON;
    while (!(RCC->CR2 & RCC_CR2_HSI48RDY)) {
    }
    FLASH_ACR = 1u | (1u << 4); /* LATENCY = 1, prefetch on */
    RCC->CFGR = (RCC->CFGR & ~3u) | 3u;
    while (((RCC->CFGR >> 2) & 3u) != 3u) {
    }
    RCC->AHBENR |= RCC_AHBENR_IOPAEN | RCC_AHBENR_IOPBEN;
    SYST_RVR = 48000000u / TICK_HZ - 1u;
    SYST_CVR = 0;
    SYST_CSR = 7u; /* processor clock, interrupt, enable */
}

__attribute__((weak)) void board_tick(void) {}

void SysTick_Handler(void) {
    ticks++;
    board_tick();
}

uint32_t millis(void) { return ticks / (TICK_HZ / 1000u); }

void delay_ms(uint32_t ms) {
    uint32_t t0 = millis();
    while (millis() - t0 < ms) {
    }
}

void spin(uint32_t n) {
    while (n--) __asm volatile("nop");
}

void system_reset(void) {
    SCB_AIRCR = 0x05FA0004u;
    for (;;) {
    }
}

void system_enter_dfu(void) {
    USB_BCDR &= ~(1u << 15); /* drop the pull-up so the host sees a disconnect */
    delay_ms(50);
    dfu_magic = DFU_MAGIC;
    system_reset();
}

const char *system_serial(void) {
    static char s[25];
    static const char hex[] = "0123456789ABCDEF";
    const volatile uint8_t *uid = (const volatile uint8_t *)UID_BASE;
    for (int i = 0; i < 12; i++) {
        s[2 * i] = hex[uid[11 - i] >> 4];
        s[2 * i + 1] = hex[uid[11 - i] & 15];
    }
    s[24] = 0;
    return s;
}

void gpio_output(GPIO_t *port, int pin, int initial) {
    gpio_write(port, pin, initial);
    port->MODER = (port->MODER & ~(3u << (2 * pin))) | (1u << (2 * pin));
    port->OSPEEDR |= 3u << (2 * pin);
}

void gpio_input(GPIO_t *port, int pin, int pull) {
    port->MODER &= ~(3u << (2 * pin));
    port->PUPDR = (port->PUPDR & ~(3u << (2 * pin))) | ((uint32_t)pull << (2 * pin));
}

void gpio_analog(GPIO_t *port, int pin) {
    port->MODER |= 3u << (2 * pin);
    port->PUPDR &= ~(3u << (2 * pin));
}

void *memcpy(void *d, const void *s, size_t n) {
    uint8_t *dp = d;
    const uint8_t *sp = s;
    while (n--) *dp++ = *sp++;
    return d;
}

void *memset(void *d, int c, size_t n) {
    uint8_t *dp = d;
    while (n--) *dp++ = (uint8_t)c;
    return d;
}
