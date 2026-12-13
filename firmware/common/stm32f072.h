/* Register definitions for the parts of the STM32F072 this firmware uses (RM0091). */
#pragma once
#include <stdint.h>

#define REG32(a) (*(volatile uint32_t *)(a))
#define REG16(a) (*(volatile uint16_t *)(a))

typedef struct {
    volatile uint32_t MODER, OTYPER, OSPEEDR, PUPDR, IDR, ODR, BSRR, LCKR, AFR[2], BRR;
} GPIO_t;
#define GPIOA ((GPIO_t *)0x48000000u)
#define GPIOB ((GPIO_t *)0x48000400u)

typedef struct {
    volatile uint32_t CR, CFGR, CIR, APB2RSTR, APB1RSTR, AHBENR, APB2ENR, APB1ENR, BDCR, CSR, AHBRSTR, CFGR2,
        CFGR3, CR2;
} RCC_t;
#define RCC ((RCC_t *)0x40021000u)
#define RCC_AHBENR_IOPAEN (1u << 17)
#define RCC_AHBENR_IOPBEN (1u << 18)
#define RCC_APB2ENR_SYSCFGEN (1u << 0)
#define RCC_APB2ENR_ADCEN (1u << 9)
#define RCC_APB1ENR_USBEN (1u << 23)
#define RCC_APB1ENR_CRSEN (1u << 27)
#define RCC_CR2_HSI48ON (1u << 16)
#define RCC_CR2_HSI48RDY (1u << 17)

#define FLASH_ACR REG32(0x40022000u)

typedef struct {
    volatile uint32_t CR, CFGR, ISR, ICR;
} CRS_t;
#define CRS ((CRS_t *)0x40006C00u)
#define CRS_CR_CEN (1u << 5)
#define CRS_CR_AUTOTRIMEN (1u << 6)

typedef struct {
    volatile uint32_t ISR, IER, CR, CFGR1, CFGR2, SMPR, RES0[2], TR, RES1, CHSELR, RES2[5], DR;
} ADC_t;
#define ADC1 ((ADC_t *)0x40012400u)
#define ADC_CCR REG32(0x40012708u)
#define ADC_ISR_ADRDY (1u << 0)
#define ADC_ISR_EOC (1u << 2)
#define ADC_CR_ADEN (1u << 0)
#define ADC_CR_ADSTART (1u << 2)
#define ADC_CR_ADCAL (1u << 31)
#define ADC_CCR_VREFEN (1u << 22)

#define SYSCFG_CFGR1 REG32(0x40010000u)

/* USB full-speed device and its packet memory (16-bit access, linear addressing on the F0) */
#define USB_BASE 0x40005C00u
#define USB_EPR(n) REG32(USB_BASE + 4u * (n))
#define USB_CNTR REG32(USB_BASE + 0x40u)
#define USB_ISTR REG32(USB_BASE + 0x44u)
#define USB_DADDR REG32(USB_BASE + 0x4Cu)
#define USB_BTABLE REG32(USB_BASE + 0x50u)
#define USB_BCDR REG32(USB_BASE + 0x58u)
#define USB_PMA(off) REG16(0x40006000u + (off))

/* Cortex-M0 core */
#define SYST_CSR REG32(0xE000E010u)
#define SYST_RVR REG32(0xE000E014u)
#define SYST_CVR REG32(0xE000E018u)
#define NVIC_ISER REG32(0xE000E100u)
#define NVIC_ICER REG32(0xE000E180u)
#define SCB_AIRCR REG32(0xE000ED0Cu)

/* Factory data */
#define UID_BASE 0x1FFFF7ACu
#define VREFINT_CAL REG16(0x1FFFF7BAu) /* VREFINT reading at VDDA = 3.3 V, 30 C */
#define SYSMEM_BASE 0x1FFFC800u        /* system bootloader (USB DFU) */

#define USB_IRQn 31

static inline void irq_disable(void) { __asm volatile("cpsid i" ::: "memory"); }
static inline void irq_enable(void) { __asm volatile("cpsie i" ::: "memory"); }
