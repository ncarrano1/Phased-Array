/* Line-based ASCII command interface over USB serial.

   One command per line (LF or CR ends it), words separated by spaces, case ignored. Every command
   gets exactly one reply line, starting "OK" or "ERR". */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define CLI_MAX_ARGS 8

/* Each board implements this: handle argv[0..argc-1], reply, return false if the command is unknown. */
bool board_command(int argc, char **argv);
extern const char board_name[];     /* "ARRAY" or "DETECTOR", used in *IDN? */
extern const char board_help[];     /* the board's commands, for HELP */

void cli_poll(void);                /* read USB, run complete lines */

/* Reply building: start with ok() or err(), add fields, end with end(). */
void reply_ok(void);
void reply_err(const char *msg);    /* complete line */
void put_str(const char *s);
void put_int(int32_t v);
void put_fixed(int32_t v, int decimals); /* v / 10^decimals, e.g. put_fixed(-12345, 3) -> "-12.345" */
void reply_end(void);

bool word_is(const char *a, const char *b);                 /* case-insensitive compare */
bool parse_int(const char *s, int32_t *out);
bool parse_fixed(const char *s, int decimals, int32_t *out); /* "12.5" with 3 decimals -> 12500 */
