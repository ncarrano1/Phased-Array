#include "stepper.h"

#include "pins.h"

#define HOME_ACTIVE_LEVEL 0 /* the sensor pulls HOME low when it sees the flag (open-collector type) */
#define V_START 150u        /* half-steps/s at the start and end of a move */
#define ACCEL 4u            /* added per half-step while ramping */

static const uint8_t seq[8] = {0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9}; /* IN1..IN4 */

static volatile int32_t pos, target, steps_done, seek_left;
static volatile bool moving, seeking, seek_want, found;
static volatile int seek_dir;
static volatile uint32_t countdown;
static volatile int phase;
static uint32_t vmax = 600;
static bool hold;

static void coils(uint8_t pattern) {
    STEP_PORT->BSRR = ((uint32_t)pattern << STEP_PIN0) | ((uint32_t)(~pattern & 0xFu) << (STEP_PIN0 + 16));
}

bool home_active(void) { return gpio_read(HOME_PORT, HOME_PIN) == HOME_ACTIVE_LEVEL; }

void stepper_init(void) {
    for (int i = 0; i < 4; i++) gpio_output(STEP_PORT, STEP_PIN0 + i, 0);
    gpio_input(HOME_PORT, HOME_PIN, PULL_NONE);
}

static void finish(void) {
    moving = seeking = false;
    if (!hold) coils(0); /* no holding current: less heat, less USB current, less motor noise */
}

static void step(int dir) {
    phase = (phase + dir) & 7;
    coils(seq[phase]);
    pos += dir;
    steps_done++;
}

static uint32_t interval(int32_t remaining) {
    uint32_t v = V_START + ACCEL * (uint32_t)steps_done;
    uint32_t vd = V_START + ACCEL * (uint32_t)(remaining > 0 ? remaining : 0);
    if (vd < v) v = vd;
    if (v > vmax) v = vmax;
    return TICK_HZ / v;
}

void stepper_tick(void) {
    if (!moving) return;
    if (countdown > 1) {
        countdown--;
        return;
    }
    if (seeking) {
        if (home_active() == seek_want) {
            found = true;
            finish();
            return;
        }
        if (seek_left-- <= 0) {
            finish();
            return;
        }
        step(seek_dir);
        countdown = TICK_HZ / V_START; /* seek slowly so the stop point repeats */
        return;
    }
    int32_t d = target - pos;
    if (d == 0) {
        finish();
        return;
    }
    step(d > 0 ? 1 : -1);
    countdown = interval((d > 0 ? d : -d) - 1);
}

void stepper_goto(int32_t t) {
    irq_disable();
    target = t;
    steps_done = 0;
    seeking = false;
    countdown = 1;
    coils(seq[phase]); /* energize the current phase before the first step */
    moving = true;
    irq_enable();
}

void stepper_seek(int dir, bool want_active, int32_t max_steps) {
    irq_disable();
    seek_dir = dir > 0 ? 1 : -1;
    seek_want = want_active;
    seek_left = max_steps;
    found = false;
    steps_done = 0;
    countdown = 1;
    coils(seq[phase]);
    seeking = moving = true;
    irq_enable();
}

bool stepper_busy(void) { return moving; }
bool stepper_seek_found(void) { return found; }

void stepper_stop(void) {
    irq_disable();
    finish();
    irq_enable();
}

int32_t stepper_pos(void) { return pos; }

void stepper_set_pos(int32_t p) {
    irq_disable();
    pos = target = p;
    irq_enable();
}

void stepper_set_speed(uint32_t v) { vmax = v < 50 ? 50 : v > 1000 ? 1000 : v; }
uint32_t stepper_speed(void) { return vmax; }

void stepper_set_hold(bool h) {
    hold = h;
    if (!moving) coils(h ? seq[phase] : 0);
}
bool stepper_hold(void) { return hold; }

int32_t mdeg_to_steps(int32_t mdeg) {
    int64_t n = (int64_t)mdeg * HALF_STEPS_PER_REV_X1000;
    return (int32_t)((n + (n >= 0 ? 180000000 : -180000000)) / 360000000);
}

int32_t steps_to_mdeg(int32_t steps) {
    int64_t n = (int64_t)steps * 360000000;
    return (int32_t)((n + (n >= 0 ? HALF_STEPS_PER_REV_X1000 / 2 : -HALF_STEPS_PER_REV_X1000 / 2)) /
                     HALF_STEPS_PER_REV_X1000);
}
