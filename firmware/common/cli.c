#include "cli.h"

#include "system.h"
#include "usb_cdc.h"

#define FW_VERSION "0.1.0"
#define BOARD_REV "A"

static char line[96];
static int len;
static bool overflow;

static char up(char c) { return (c >= 'a' && c <= 'z') ? (char)(c - 32) : c; }

bool word_is(const char *a, const char *b) {
    while (*a && *b && up(*a) == up(*b)) a++, b++;
    return *a == 0 && *b == 0;
}

void put_str(const char *s) {
    int n = 0;
    while (s[n]) n++;
    usb_write(s, n);
}

void put_int(int32_t v) {
    char b[12];
    int i = 11;
    uint32_t u = v < 0 ? (uint32_t)(-(int64_t)v) : (uint32_t)v;
    b[i] = 0;
    do {
        b[--i] = (char)('0' + u % 10);
        u /= 10;
    } while (u);
    if (v < 0) b[--i] = '-';
    put_str(&b[i]);
}

void put_fixed(int32_t v, int decimals) {
    int32_t scale = 1;
    for (int i = 0; i < decimals; i++) scale *= 10;
    if (v < 0) {
        put_str("-");
        v = -v;
    }
    put_int(v / scale);
    if (decimals) {
        char b[12];
        int32_t f = v % scale;
        for (int i = decimals - 1; i >= 0; i--) {
            b[i] = (char)('0' + f % 10);
            f /= 10;
        }
        b[decimals] = 0;
        put_str(".");
        put_str(b);
    }
}

void reply_ok(void) { put_str("OK"); }
void reply_end(void) { put_str("\r\n"); }

void reply_err(const char *msg) {
    put_str("ERR ");
    put_str(msg);
    reply_end();
}

bool parse_fixed(const char *s, int decimals, int32_t *out) {
    bool neg = false, any = false;
    int64_t v = 0;
    int frac = -1;
    if (*s == '-' || *s == '+') neg = *s++ == '-';
    for (; *s; s++) {
        if (*s == '.' && frac < 0) {
            frac = 0;
            continue;
        }
        if (*s < '0' || *s > '9') return false;
        if (frac >= decimals) continue; /* extra digits are dropped */
        v = v * 10 + (*s - '0');
        any = true;
        if (frac >= 0) frac++;
        if (v > 2000000000LL) return false;
    }
    if (!any) return false;
    for (int f = frac < 0 ? 0 : frac; f < decimals; f++) v *= 10;
    if (v > 2000000000LL) return false;
    *out = (int32_t)(neg ? -v : v);
    return true;
}

bool parse_int(const char *s, int32_t *out) {
    for (const char *p = s; *p; p++)
        if (*p == '.') return false;
    return parse_fixed(s, 0, out);
}

static void run(char *s) {
    char *argv[CLI_MAX_ARGS];
    int argc = 0;
    while (*s && argc < CLI_MAX_ARGS) {
        while (*s == ' ' || *s == '\t') s++;
        if (!*s) break;
        argv[argc++] = s;
        while (*s && *s != ' ' && *s != '\t') s++;
        if (*s) *s++ = 0;
    }
    if (argc == 0) return;
    if (word_is(argv[0], "*IDN?")) {
        reply_ok();
        put_str(" PHASED-ARRAY ");
        put_str(board_name);
        put_str(" REV-" BOARD_REV " FW-" FW_VERSION " SN-");
        put_str(system_serial());
        reply_end();
    } else if (word_is(argv[0], "HELP")) {
        reply_ok();
        put_str(" *IDN? HELP RESET DFU ");
        put_str(board_help);
        reply_end();
    } else if (word_is(argv[0], "RESET")) {
        reply_ok();
        reply_end();
        usb_flush(50);
        system_reset();
    } else if (word_is(argv[0], "DFU")) {
        reply_ok();
        reply_end();
        usb_flush(50);
        system_enter_dfu();
    } else if (!board_command(argc, argv)) {
        reply_err("unknown command (try HELP)");
    }
}

void cli_poll(void) {
    int c;
    while ((c = usb_read()) >= 0) {
        if (c == '\n' || c == '\r') {
            if (overflow) reply_err("line too long");
            else if (len) {
                line[len] = 0;
                run(line);
            }
            len = 0;
            overflow = false;
        } else if (len < (int)sizeof line - 1) {
            line[len++] = (char)c;
        } else {
            overflow = true;
        }
    }
}
