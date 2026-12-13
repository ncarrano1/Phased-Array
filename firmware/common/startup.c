/* Vector table and reset handler for the STM32F072. */
#include "stm32f072.h"

extern uint32_t _estack, _sidata, _sdata, _edata, _sbss, _ebss;
extern int main(void);

/* Survives a reset (not zeroed): system_enter_dfu() sets it, the next reset jumps to the bootloader. */
__attribute__((section(".noinit"))) volatile uint32_t dfu_magic;
#define DFU_MAGIC 0xB007DF00u

void Reset_Handler(void);
void Default_Handler(void) {
    for (;;) {
    }
}
void NMI_Handler(void) __attribute__((weak, alias("Default_Handler")));
void HardFault_Handler(void) __attribute__((weak, alias("Default_Handler")));
void SVC_Handler(void) __attribute__((weak, alias("Default_Handler")));
void PendSV_Handler(void) __attribute__((weak, alias("Default_Handler")));
void SysTick_Handler(void) __attribute__((weak, alias("Default_Handler")));
void USB_IRQHandler(void) __attribute__((weak, alias("Default_Handler")));

typedef void (*vector_t)(void);
__attribute__((section(".isr_vector"), used)) const vector_t vectors[48] = {
    [0] = (vector_t)&_estack,
    [1] = Reset_Handler,
    [2] = NMI_Handler,
    [3] = HardFault_Handler,
    [11] = SVC_Handler,
    [14] = PendSV_Handler,
    [15] = SysTick_Handler,
    [16 ... 46] = Default_Handler,
    [16 + USB_IRQn] = USB_IRQHandler,
};

static void jump_to_bootloader(void) {
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    SYSCFG_CFGR1 = (SYSCFG_CFGR1 & ~3u) | 1u; /* map system memory at address 0 */
    uint32_t sp = *(volatile uint32_t *)SYSMEM_BASE;
    uint32_t pc = *(volatile uint32_t *)(SYSMEM_BASE + 4u);
    __asm volatile("msr msp, %0\n bx %1" ::"r"(sp), "r"(pc));
}

void Reset_Handler(void) {
    if (dfu_magic == DFU_MAGIC) {
        dfu_magic = 0;
        jump_to_bootloader();
    }
    uint32_t *src = &_sidata, *dst = &_sdata;
    while (dst < &_edata) *dst++ = *src++;
    for (dst = &_sbss; dst < &_ebss;) *dst++ = 0;
    main();
    for (;;) {
    }
}
