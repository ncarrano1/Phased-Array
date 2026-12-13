/* 28BYJ-48 through the ULN2003, half-stepped from the SysTick interrupt. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

/* 28BYJ-48: 64 half-steps per motor turn through a 63.684:1 gear train = 4075.77 half-steps per
   output turn. The nominal "64:1" figure would be 4096, which is 0.5% off: 0.9 deg over a 180 deg sweep. */
#define HALF_STEPS_PER_REV_X1000 4075773

void stepper_init(void);
void stepper_tick(void);                       /* call at TICK_HZ */
void stepper_goto(int32_t target);             /* start a move to an absolute step count */
void stepper_seek(int dir, bool want_active, int32_t max_steps); /* move until the home sensor reads want_active */
bool stepper_busy(void);
bool stepper_seek_found(void);                 /* after a seek: did the sensor change? */
void stepper_stop(void);
int32_t stepper_pos(void);
void stepper_set_pos(int32_t pos);
void stepper_set_speed(uint32_t steps_per_s);  /* top speed, clamped to 50..1000 */
uint32_t stepper_speed(void);
void stepper_set_hold(bool hold);              /* keep the coils energized when stopped */
bool stepper_hold(void);
bool home_active(void);

int32_t mdeg_to_steps(int32_t mdeg);
int32_t steps_to_mdeg(int32_t steps);
