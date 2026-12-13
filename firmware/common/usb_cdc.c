/* USB CDC-ACM device: control endpoint 0, bulk IN 0x81, bulk OUT 0x02, interrupt IN 0x83 (unused).
   Register semantics follow RM0091 section 30: the STAT and DTOG fields toggle when written with 1,
   the CTR flags clear when written with 0, everything else is written as read. */
#include "usb_cdc.h"

#include "system.h"

#define VID 0x0483u /* ST's VID with its Virtual COM Port PID */
#define PID 0x5740u

/* Endpoint register bits */
#define EP_CTR_RX 0x8000u
#define EP_SETUP 0x0800u
#define EP_CTR_TX 0x0080u
#define EP_STAT_RX 0x3000u
#define EP_STAT_TX 0x0030u
#define EP_RW_MASK 0x8F8Fu /* CTR_RX, SETUP, EP_TYPE, EP_KIND, CTR_TX, EA */
#define EP_TYPE_BULK 0x0000u
#define EP_TYPE_CONTROL 0x0200u
#define EP_TYPE_INTERRUPT 0x0600u
#define RX_VALID 0x3000u
#define RX_NAK 0x2000u
#define TX_VALID 0x0030u
#define TX_NAK 0x0020u
#define TX_STALL 0x0010u

/* CNTR and ISTR bits */
#define CNTR_CTRM (1u << 15)
#define CNTR_RESETM (1u << 10)
#define CNTR_PDWN (1u << 1)
#define CNTR_FRES (1u << 0)
#define ISTR_CTR (1u << 15)
#define ISTR_RESET (1u << 10)
#define BCDR_DPPU (1u << 15)

/* Packet memory: buffer table at 0, then the endpoint buffers */
#define PMA_EP0_RX 0x040u
#define PMA_EP0_TX 0x080u
#define PMA_EP1_TX 0x0C0u
#define PMA_EP2_RX 0x100u
#define PMA_EP3_TX 0x140u
#define BT_ADDR_TX(ep) USB_PMA((ep) * 8u + 0u)
#define BT_COUNT_TX(ep) USB_PMA((ep) * 8u + 2u)
#define BT_ADDR_RX(ep) USB_PMA((ep) * 8u + 4u)
#define BT_COUNT_RX(ep) USB_PMA((ep) * 8u + 6u)
#define RX_COUNT_64 0x8400u /* BL_SIZE = 1, NUM_BLOCK = 1: 64-byte buffer */

static const uint8_t dev_desc[18] = {
    18, 1, 0x00, 0x02, 0x02, 0x00, 0x00, 64,
    VID & 0xFF, VID >> 8, PID & 0xFF, PID >> 8, 0x00, 0x01, 1, 2, 3, 1,
};

static uint8_t cfg_desc[67] = {
    9, 2, 67, 0, 2, 1, 0, 0x80, 50,           /* configuration; bMaxPower set in usb_init */
    9, 4, 0, 0, 1, 0x02, 0x02, 0x01, 0,       /* interface 0: CDC communication, ACM */
    5, 0x24, 0x00, 0x10, 0x01,                /* header functional descriptor */
    5, 0x24, 0x01, 0x00, 0x01,                /* call management */
    4, 0x24, 0x02, 0x02,                      /* ACM: line coding and serial state */
    5, 0x24, 0x06, 0, 1,                      /* union: interface 0 controls interface 1 */
    7, 5, 0x83, 0x03, 16, 0, 16,              /* notification endpoint */
    9, 4, 1, 0, 2, 0x0A, 0, 0, 0,             /* interface 1: CDC data */
    7, 5, 0x02, 0x02, 64, 0, 0,               /* bulk OUT */
    7, 5, 0x81, 0x02, 64, 0, 0,               /* bulk IN */
};

static uint8_t line_coding[7] = {0x00, 0xC2, 0x01, 0x00, 0, 0, 8}; /* 115200 8N1 (ignored) */
static uint8_t ctl_buf[64];
static volatile bool configured;
static volatile uint8_t pending_addr;

/* EP0 transfer state */
static const uint8_t *ep0_ptr;
static uint16_t ep0_left;
static bool ep0_zlp;
static bool ep0_expect_linecoding;

/* Bulk ring buffers */
#define TXN 1024u
#define RXN 256u
static volatile uint8_t txb[TXN], rxb[RXN];
static volatile uint16_t tx_head, tx_tail, rx_head, rx_tail;
static volatile bool tx_busy, rx_held;
static volatile uint16_t tx_last;

static void pma_write(uint16_t off, const volatile uint8_t *src, uint16_t n) {
    for (uint16_t i = 0; i < n; i += 2) {
        uint16_t lo = src[i], hi = (i + 1 < n) ? src[i + 1] : 0;
        USB_PMA(off + i) = (uint16_t)(lo | (hi << 8));
    }
}

static void pma_read(uint16_t off, volatile uint8_t *dst, uint16_t n) {
    for (uint16_t i = 0; i < n; i += 2) {
        uint16_t w = USB_PMA(off + i);
        dst[i] = (uint8_t)w;
        if (i + 1 < n) dst[i + 1] = (uint8_t)(w >> 8);
    }
}

static void ep_set_tx(int ep, uint16_t stat) {
    uint32_t r = USB_EPR(ep);
    USB_EPR(ep) = ((r & (EP_RW_MASK | EP_STAT_TX)) ^ stat) | EP_CTR_RX | EP_CTR_TX;
}

static void ep_set_rx(int ep, uint16_t stat) {
    uint32_t r = USB_EPR(ep);
    USB_EPR(ep) = ((r & (EP_RW_MASK | EP_STAT_RX)) ^ stat) | EP_CTR_RX | EP_CTR_TX;
}

static void ep_clear_ctr_rx(int ep) { USB_EPR(ep) = (USB_EPR(ep) & 0x0F8Fu) | EP_CTR_TX; }
static void ep_clear_ctr_tx(int ep) { USB_EPR(ep) = (USB_EPR(ep) & 0x8F0Fu) | EP_CTR_RX; }

/* Set type, address and both STAT fields, and reset both data toggles to DATA0. */
static void ep_config(int ep, uint16_t type, uint16_t stat_rx, uint16_t stat_tx) {
    uint32_t r = USB_EPR(ep);
    USB_EPR(ep) = type | (uint32_t)ep | EP_CTR_RX | EP_CTR_TX | ((r & 0x7070u) ^ (stat_rx | stat_tx));
}

/* ---------------------------------------------------------------- endpoint 0 */

static void ep0_send_chunk(void) {
    uint16_t n = ep0_left > 64 ? 64 : ep0_left;
    pma_write(PMA_EP0_TX, ep0_ptr, n);
    BT_COUNT_TX(0) = n;
    ep0_ptr += n;
    ep0_left -= n;
    ep_set_tx(0, TX_VALID);
}

static void ep0_send(const uint8_t *data, uint16_t len, uint16_t wlength) {
    if (len > wlength) len = wlength;
    ep0_ptr = data;
    ep0_left = len;
    ep0_zlp = len < wlength && len > 0 && (len % 64) == 0;
    ep0_send_chunk();
}

static void ep0_stall(void) { ep_set_tx(0, TX_STALL); }

static uint16_t string_desc(uint8_t index) {
    static const char manufacturer[] = "Phased-Array project";
    const char *s = index == 1 ? manufacturer : index == 2 ? usb_product : system_serial();
    uint16_t n = 0;
    while (s[n] && n < 31) n++;
    ctl_buf[0] = (uint8_t)(2 + 2 * n);
    ctl_buf[1] = 3;
    for (uint16_t i = 0; i < n; i++) {
        ctl_buf[2 + 2 * i] = (uint8_t)s[i];
        ctl_buf[3 + 2 * i] = 0;
    }
    return ctl_buf[0];
}

static void configure_data_endpoints(void) {
    BT_ADDR_TX(1) = PMA_EP1_TX;
    BT_COUNT_TX(1) = 0;
    ep_config(1, EP_TYPE_BULK, 0, TX_NAK);
    BT_ADDR_RX(2) = PMA_EP2_RX;
    BT_COUNT_RX(2) = RX_COUNT_64;
    ep_config(2, EP_TYPE_BULK, RX_VALID, 0);
    BT_ADDR_TX(3) = PMA_EP3_TX;
    BT_COUNT_TX(3) = 0;
    ep_config(3, EP_TYPE_INTERRUPT, 0, TX_NAK);
    tx_head = tx_tail = rx_head = rx_tail = 0;
    tx_busy = rx_held = false;
    configured = true;
}

static void handle_setup(const uint8_t *s) {
    uint8_t type = s[0], req = s[1];
    uint16_t value = (uint16_t)(s[2] | (s[3] << 8));
    uint16_t length = (uint16_t)(s[6] | (s[7] << 8));
    static const uint8_t zero2[2] = {0, 0};
    static uint8_t cfg_value;

    if (type == 0x80 && req == 6) { /* GET_DESCRIPTOR */
        uint8_t dt = value >> 8, di = value & 0xFF;
        if (dt == 1) ep0_send(dev_desc, sizeof dev_desc, length);
        else if (dt == 2) ep0_send(cfg_desc, sizeof cfg_desc, length);
        else if (dt == 3 && di == 0) {
            static const uint8_t langid[4] = {4, 3, 0x09, 0x04};
            ep0_send(langid, 4, length);
        } else if (dt == 3 && di <= 3) ep0_send(ctl_buf, string_desc(di), length);
        else ep0_stall(); /* device qualifier, BOS: full-speed only */
    } else if (type == 0x00 && req == 5) { /* SET_ADDRESS: applied after the status stage */
        pending_addr = value & 0x7F;
        ep0_send(0, 0, 0);
    } else if (type == 0x00 && req == 9) { /* SET_CONFIGURATION */
        cfg_value = value & 0xFF;
        if (cfg_value) configure_data_endpoints();
        else configured = false;
        ep0_send(0, 0, 0);
    } else if (type == 0x80 && req == 8) { /* GET_CONFIGURATION */
        ep0_send(&cfg_value, 1, length);
    } else if ((type & 0x80) && req == 0) { /* GET_STATUS */
        ep0_send(zero2, 2, length);
    } else if ((type & 0x7F) <= 2 && (req == 1 || req == 3 || req == 11)) { /* features, SET_INTERFACE */
        ep0_send(0, 0, 0);
    } else if (type == 0x81 && req == 10) { /* GET_INTERFACE */
        ep0_send(zero2, 1, length);
    } else if (type == 0x21 && req == 0x20) { /* SET_LINE_CODING: data stage follows */
        ep0_expect_linecoding = true;
    } else if (type == 0xA1 && req == 0x21) { /* GET_LINE_CODING */
        ep0_send(line_coding, 7, length);
    } else if (type == 0x21 && (req == 0x22 || req == 0x23)) { /* control line state, break */
        ep0_send(0, 0, 0);
    } else {
        ep0_stall();
    }
}

/* ---------------------------------------------------------------- bulk endpoints */

static void tx_start(void) { /* call with the USB interrupt masked */
    uint16_t n = (uint16_t)((tx_head - tx_tail) & (TXN - 1));
    if (n > 64) n = 64;
    uint8_t pkt[64];
    for (uint16_t i = 0; i < n; i++) pkt[i] = txb[(tx_tail + i) & (TXN - 1)];
    tx_tail = (uint16_t)((tx_tail + n) & (TXN - 1));
    pma_write(PMA_EP1_TX, pkt, n);
    BT_COUNT_TX(1) = n;
    tx_last = n;
    tx_busy = true;
    ep_set_tx(1, TX_VALID);
}

static void tx_done(void) {
    if (tx_head != tx_tail || tx_last == 64) tx_start(); /* more data, or a ZLP to end a full packet */
    else tx_busy = false;
}

static bool rx_take(void) { /* copy the packet waiting in EP2's buffer if it fits */
    uint16_t n = BT_COUNT_RX(2) & 0x3FFu;
    uint16_t free = (uint16_t)(RXN - 1 - ((rx_head - rx_tail) & (RXN - 1)));
    if (n > free) return false;
    uint8_t pkt[64];
    pma_read(PMA_EP2_RX, pkt, n);
    for (uint16_t i = 0; i < n; i++) {
        rxb[rx_head] = pkt[i];
        rx_head = (uint16_t)((rx_head + 1) & (RXN - 1));
    }
    ep_set_rx(2, RX_VALID);
    return true;
}

/* ---------------------------------------------------------------- interrupt */

static void usb_bus_reset(void) {
    USB_BTABLE = 0;
    BT_ADDR_TX(0) = PMA_EP0_TX;
    BT_COUNT_TX(0) = 0;
    BT_ADDR_RX(0) = PMA_EP0_RX;
    BT_COUNT_RX(0) = RX_COUNT_64;
    ep_config(0, EP_TYPE_CONTROL, RX_VALID, TX_NAK);
    USB_DADDR = 0x80u;
    configured = false;
    pending_addr = 0;
    ep0_expect_linecoding = false;
}

void USB_IRQHandler(void) {
    uint32_t istr = USB_ISTR;
    if (istr & ISTR_RESET) {
        USB_ISTR = (uint16_t)~ISTR_RESET;
        usb_bus_reset();
        return;
    }
    while ((istr = USB_ISTR) & ISTR_CTR) {
        int ep = istr & 0xF;
        uint32_t r = USB_EPR(ep);
        if (ep == 0) {
            if (r & EP_CTR_TX) {
                ep_clear_ctr_tx(0);
                if (pending_addr) {
                    USB_DADDR = 0x80u | pending_addr;
                    pending_addr = 0;
                }
                if (ep0_left) ep0_send_chunk();
                else if (ep0_zlp) {
                    ep0_zlp = false;
                    ep0_send_chunk();
                }
            }
            if (r & EP_CTR_RX) {
                uint8_t pkt[64];
                uint16_t n = BT_COUNT_RX(0) & 0x3FFu;
                if (n > 64) n = 64;
                pma_read(PMA_EP0_RX, pkt, n);
                ep_clear_ctr_rx(0);
                if (r & EP_SETUP) {
                    ep0_expect_linecoding = false;
                    if (n >= 8) handle_setup(pkt);
                } else if (ep0_expect_linecoding) {
                    ep0_expect_linecoding = false;
                    memcpy(line_coding, pkt, n < 7 ? n : 7);
                    ep0_send(0, 0, 0);
                }
                ep_set_rx(0, RX_VALID);
            }
        } else if (ep == 1) {
            ep_clear_ctr_tx(1);
            tx_done();
        } else if (ep == 2) {
            ep_clear_ctr_rx(2);
            if (!rx_take()) rx_held = true; /* left at NAK until usb_read makes room */
        } else {
            if (r & EP_CTR_TX) ep_clear_ctr_tx(ep);
            if (r & EP_CTR_RX) ep_clear_ctr_rx(ep);
        }
    }
}

/* ---------------------------------------------------------------- API */

void usb_init(void) {
    uint16_t units = usb_max_ma / 2u;
    cfg_desc[8] = (uint8_t)(units > 250 ? 250 : units);
    RCC->APB1ENR |= RCC_APB1ENR_USBEN | RCC_APB1ENR_CRSEN;
    CRS->CR |= CRS_CR_AUTOTRIMEN | CRS_CR_CEN; /* trim HSI48 to the host's start-of-frame */
    USB_CNTR = CNTR_FRES;                      /* power up, held in reset */
    spin(200);
    USB_CNTR = 0;
    USB_ISTR = 0;
    USB_CNTR = CNTR_CTRM | CNTR_RESETM;
    NVIC_ISER = 1u << USB_IRQn;
    USB_BCDR |= BCDR_DPPU; /* connect: internal pull-up on D+ */
}

bool usb_configured(void) { return configured; }

int usb_read(void) {
    int c = -1;
    NVIC_ICER = 1u << USB_IRQn;
    if (rx_head != rx_tail) {
        c = rxb[rx_tail];
        rx_tail = (uint16_t)((rx_tail + 1) & (RXN - 1));
    }
    if (rx_held && rx_take()) rx_held = false;
    NVIC_ISER = 1u << USB_IRQn;
    return c;
}

void usb_write(const char *s, int n) {
    for (int i = 0; i < n; i++) {
        uint32_t t0 = millis();
        while (((tx_head + 1) & (TXN - 1)) == tx_tail) { /* full: wait for the host, then give up */
            if (!configured || millis() - t0 > 100) return;
        }
        if (!configured) return;
        txb[tx_head] = (uint8_t)s[i];
        tx_head = (uint16_t)((tx_head + 1) & (TXN - 1));
        if (!tx_busy) {
            NVIC_ICER = 1u << USB_IRQn;
            if (!tx_busy) tx_start();
            NVIC_ISER = 1u << USB_IRQn;
        }
    }
}

void usb_flush(uint32_t timeout_ms) {
    uint32_t t0 = millis();
    while (configured && (tx_busy || tx_head != tx_tail) && millis() - t0 < timeout_ms) {
    }
}
