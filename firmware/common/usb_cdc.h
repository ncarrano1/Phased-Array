/* Minimal USB CDC-ACM (virtual COM port) device for the STM32F0 USB peripheral. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Each board defines these. */
extern const char usb_product[];    /* product string the host shows */
extern const uint16_t usb_max_ma;   /* current the board asks the host for */

void usb_init(void);
bool usb_configured(void);
int usb_read(void);                 /* next received byte, or -1 */
void usb_write(const char *s, int n);
void usb_flush(uint32_t timeout_ms);
