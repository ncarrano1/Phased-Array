/* Array board firmware: ADF4351 synthesizer, four PE44820 phase shifters (plus the coupon), and the
   28BYJ-48 turntable, all driven from line commands over USB serial. See firmware/README.md. */
#include "adf4351.h"
#include "cli.h"
#include "pe44820.h"
#include "pins.h"
#include "stepper.h"
#include "usb_cdc.h"

const char board_name[] = "ARRAY";
const char usb_product[] = "Phased Array - Array Board";
const uint16_t usb_max_ma = 500;
const char board_help[] =
    "FREQ <MHz> FREQ? PWR <0-3> PWR? RF ON|OFF RF? LOCK? PS <ch> <state> PS ALL <s0> <s1> <s2> <s3> PS? "
    "HOME HOMESW? ZERO MOVE <deg> STEP <n> POS? SPEED <halfsteps/s> SPEED? HOLD ON|OFF LIMITS? "
    "LED ON|OFF|AUTO STATUS?";

/* Rotation, in millidegrees from boresight (0 = array facing the detector).
   Travel is capped at +/-95 deg so the cables cannot wind up. The home sensor sits just past the
   negative end of travel: HOME seeks toward negative angles until the sensor trips, then sets the
   position to HOME_MDEG. Change HOME_MDEG to wherever the sensor is mounted. */
#define LIMIT_MDEG 95000
#define HOME_MDEG (-100000)
#define HOME_SEARCH_MDEG 220000
#define BACKOFF_MDEG 20000
#define UNHOMED_STEP_MAX 512   /* STEP before homing: small nudges only */

static bool homed;
static enum { LED_AUTO, LED_ON, LED_OFF } led_mode = LED_AUTO;

void board_tick(void) { stepper_tick(); }

static bool wait_motion(uint32_t timeout_ms) {
    uint32_t t0 = millis();
    while (stepper_busy()) {
        if (millis() - t0 > timeout_ms) {
            stepper_stop();
            return false;
        }
    }
    return true;
}

static uint32_t move_timeout(int32_t steps) {
    if (steps < 0) steps = -steps;
    return (uint32_t)steps * 1000u / 150u + 2000u; /* worst case at the starting speed */
}

static void put_pos(void) {
    put_str(" ");
    put_fixed(steps_to_mdeg(stepper_pos()), 3);
}

static bool on_off(const char *s, bool *out) {
    if (word_is(s, "ON") || word_is(s, "1")) *out = true;
    else if (word_is(s, "OFF") || word_is(s, "0")) *out = false;
    else return false;
    return true;
}

static void cmd_home(void) {
    int32_t search = mdeg_to_steps(HOME_SEARCH_MDEG);
    if (home_active()) { /* already on the sensor: move off it first, toward positive angles */
        stepper_seek(+1, false, mdeg_to_steps(BACKOFF_MDEG));
        wait_motion(move_timeout(mdeg_to_steps(BACKOFF_MDEG)));
        if (!stepper_seek_found()) {
            reply_err("home sensor stuck active");
            return;
        }
    }
    stepper_seek(-1, true, search);
    wait_motion(move_timeout(search));
    if (!stepper_seek_found()) {
        homed = false;
        reply_err("home sensor not found");
        return;
    }
    stepper_set_pos(mdeg_to_steps(HOME_MDEG));
    homed = true;
    reply_ok();
    put_pos();
    reply_end();
}

static void cmd_move_to(int32_t steps) {
    stepper_goto(steps);
    if (!wait_motion(move_timeout(steps - stepper_pos()))) {
        reply_err("move timed out");
        return;
    }
    reply_ok();
    put_pos();
    reply_end();
}

bool board_command(int argc, char **argv) {
    const char *c = argv[0];
    int32_t v;
    bool b;

    if (word_is(c, "FREQ") && argc == 2) {
        if (!parse_int(argv[1], &v) || v < 0 || !adf_set_freq((uint32_t)v)) reply_err("FREQ 35..4400 MHz");
        else {
            reply_ok();
            put_str(" ");
            put_int((int32_t)adf_freq());
            reply_end();
        }
    } else if (word_is(c, "FREQ?")) {
        reply_ok();
        put_str(" ");
        put_int((int32_t)adf_freq());
        reply_end();
    } else if (word_is(c, "PWR") && argc == 2) {
        if (!parse_int(argv[1], &v) || v < 0 || v > 3) reply_err("PWR 0..3 (-4, -1, +2, +5 dBm)");
        else {
            adf_set_power((int)v);
            reply_ok();
            reply_end();
        }
    } else if (word_is(c, "PWR?")) {
        reply_ok();
        put_str(" ");
        put_int(adf_power());
        reply_end();
    } else if (word_is(c, "RF") && argc == 2) {
        if (!on_off(argv[1], &b)) reply_err("RF ON|OFF");
        else {
            adf_set_rf(b);
            reply_ok();
            reply_end();
        }
    } else if (word_is(c, "RF?")) {
        reply_ok();
        put_str(adf_rf() ? " 1" : " 0");
        reply_end();
    } else if (word_is(c, "LOCK?")) {
        reply_ok();
        put_str(adf_locked() ? " 1" : " 0");
        reply_end();
    } else if (word_is(c, "PS") && argc == 6 && word_is(argv[1], "ALL")) {
        int32_t s[4];
        for (int i = 0; i < 4; i++) {
            if (!parse_int(argv[2 + i], &s[i]) || s[i] < 0 || s[i] >= PS_STATES) {
                reply_err("PS ALL <s0> <s1> <s2> <s3>, states 0..511");
                return true;
            }
        }
        for (int i = 0; i < 4; i++) ps_set(i, (uint16_t)s[i]);
        reply_ok();
        reply_end();
    } else if (word_is(c, "PS") && argc == 3) {
        int32_t ch;
        if (!parse_int(argv[1], &ch) || ch < 0 || ch >= PS_CHANNELS || !parse_int(argv[2], &v) || v < 0 ||
            v >= PS_STATES)
            reply_err("PS <ch 0..4> <state 0..511>");
        else {
            ps_set((int)ch, (uint16_t)v);
            reply_ok();
            reply_end();
        }
    } else if (word_is(c, "PS?")) {
        reply_ok();
        for (int i = 0; i < PS_CHANNELS; i++) {
            put_str(" ");
            put_int(ps_get(i));
        }
        reply_end();
    } else if (word_is(c, "HOME")) {
        cmd_home();
    } else if (word_is(c, "HOMESW?")) {
        reply_ok();
        put_str(home_active() ? " 1" : " 0");
        reply_end();
    } else if (word_is(c, "ZERO")) { /* declare the present position boresight, for use without a sensor */
        stepper_set_pos(0);
        homed = true;
        reply_ok();
        put_pos();
        reply_end();
    } else if (word_is(c, "MOVE") && argc == 2) {
        if (!parse_fixed(argv[1], 3, &v)) reply_err("MOVE <deg>");
        else if (!homed) reply_err("not homed (HOME or ZERO first)");
        else if (v < -LIMIT_MDEG || v > LIMIT_MDEG) reply_err("outside travel limits (LIMITS?)");
        else cmd_move_to(mdeg_to_steps(v));
    } else if (word_is(c, "STEP") && argc == 2) {
        if (!parse_int(argv[1], &v)) reply_err("STEP <half-steps>");
        else if (!homed && (v > UNHOMED_STEP_MAX || v < -UNHOMED_STEP_MAX))
            reply_err("not homed: STEP limited to +/-512");
        else {
            int32_t t = stepper_pos() + v;
            if (homed && (t < mdeg_to_steps(-LIMIT_MDEG) || t > mdeg_to_steps(LIMIT_MDEG)))
                reply_err("outside travel limits (LIMITS?)");
            else cmd_move_to(t);
        }
    } else if (word_is(c, "POS?")) {
        reply_ok();
        put_pos();
        put_str(" ");
        put_int(stepper_pos());
        put_str(homed ? " 1" : " 0");
        reply_end();
    } else if (word_is(c, "SPEED") && argc == 2) {
        if (!parse_int(argv[1], &v) || v < 50 || v > 1000) reply_err("SPEED 50..1000 half-steps/s");
        else {
            stepper_set_speed((uint32_t)v);
            reply_ok();
            reply_end();
        }
    } else if (word_is(c, "SPEED?")) {
        reply_ok();
        put_str(" ");
        put_int((int32_t)stepper_speed());
        reply_end();
    } else if (word_is(c, "HOLD") && argc == 2) {
        if (!on_off(argv[1], &b)) reply_err("HOLD ON|OFF");
        else {
            stepper_set_hold(b);
            reply_ok();
            reply_end();
        }
    } else if (word_is(c, "LIMITS?")) {
        reply_ok();
        put_str(" ");
        put_fixed(-LIMIT_MDEG, 3);
        put_str(" ");
        put_fixed(LIMIT_MDEG, 3);
        reply_end();
    } else if (word_is(c, "LED") && argc == 2) {
        if (word_is(argv[1], "AUTO")) led_mode = LED_AUTO;
        else if (word_is(argv[1], "ON")) led_mode = LED_ON;
        else if (word_is(argv[1], "OFF")) led_mode = LED_OFF;
        else {
            reply_err("LED ON|OFF|AUTO");
            return true;
        }
        reply_ok();
        reply_end();
    } else if (word_is(c, "STATUS?")) {
        reply_ok();
        put_str(" FREQ=");
        put_int((int32_t)adf_freq());
        put_str(" PWR=");
        put_int(adf_power());
        put_str(adf_rf() ? " RF=1" : " RF=0");
        put_str(adf_locked() ? " LOCK=1" : " LOCK=0");
        put_str(" POS=");
        put_fixed(steps_to_mdeg(stepper_pos()), 3);
        put_str(homed ? " HOMED=1" : " HOMED=0");
        put_str(" PS=");
        for (int i = 0; i < PS_CHANNELS; i++) {
            if (i) put_str(",");
            put_int(ps_get(i));
        }
        reply_end();
    } else {
        return false;
    }
    return true;
}

/* LED, automatic mode: steady when RF is on and locked, fast blink when RF is on but unlocked,
   a short blink every two seconds when RF is off. */
static void update_led(void) {
    uint32_t t = millis();
    int on;
    if (led_mode != LED_AUTO) on = led_mode == LED_ON;
    else if (adf_rf()) on = adf_locked() ? 1 : (t / 100) & 1;
    else on = (t % 2000) < 50;
    gpio_write(LED_PORT, LED_PIN, on);
}

int main(void) {
    system_init();
    gpio_output(LED_PORT, LED_PIN, 1);
    stepper_init();
    ps_init();
    adf_init(); /* 2450 MHz, RF output off until RF ON */
    usb_init();
    for (;;) {
        cli_poll();
        update_led();
    }
}
