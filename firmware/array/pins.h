/* Array board pin map, from hardware/array_board (U4, STM32F072C8T6). */
#pragma once
#include "system.h"

#define HOME_PORT GPIOA        /* PA0  HOME: sensor input, 10k pull-up and RC filter on the board */
#define HOME_PIN 0
#define SYN_LE_PORT GPIOA      /* PA4  ADF4351 LE */
#define SYN_LE_PIN 4
#define SYN_CLK_PORT GPIOA     /* PA5  ADF4351 CLK */
#define SYN_CLK_PIN 5
#define SYN_DATA_PORT GPIOA    /* PA7  ADF4351 DATA */
#define SYN_DATA_PIN 7
#define SYN_LD_PORT GPIOB      /* PB0  ADF4351 lock detect (LD pin) */
#define SYN_LD_PIN 0
#define SYN_CE_PORT GPIOB      /* PB1  ADF4351 CE; pulled low on the board, so the chip is off until set */
#define SYN_CE_PIN 1
#define SYN_PDBRF_PORT GPIOB   /* PB2  ADF4351 PDBRF: high enables RF out; pulled low on the board */
#define SYN_PDBRF_PIN 2
#define PS_LE_PORT GPIOB       /* PB12 PE44820 LE (shared by all shifters and the coupon header) */
#define PS_LE_PIN 12
#define PS_CLK_PORT GPIOB      /* PB13 PE44820 CLK */
#define PS_CLK_PIN 13
#define PS_SI_PORT GPIOB       /* PB15 PE44820 SI */
#define PS_SI_PIN 15
#define LED_PORT GPIOA         /* PA8  status LED, active high */
#define LED_PIN 8
#define STEP_PORT GPIOB        /* PB3-PB6  ULN2003 IN1-IN4 */
#define STEP_PIN0 3
