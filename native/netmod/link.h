/* link.h: packets in frames, between the calculator and the bridge. link.c; the other end is tools/a84link.py; docs/NETWORK_PLAN.md, "The frames" */
#include <stdint.h>
#define LINK_ROOM 2860u         /* the longest frame upwards: what the strip holds with six bits in a dot (A84NS.MAXDENSE) */
#define LINK_AGAIN 1000u        /* ms: a frame that nobody confirms is drawn again (something may have covered it) */
enum { LINK_BAD = -4 };

void link_up(const uint8_t *session);                           /* 8 random bytes */
int link_in(uint8_t *f, uint32_t room);                         /* a frame of the bridge (changed in place): packets taken from it, or LINK_BAD */
int link_out(uint8_t *f, uint32_t room, uint32_t now);          /* the next frame to draw: its length, 0: what is on the screen still holds */

/* net.c has these: */
int link_get(int i, uint8_t *to, uint32_t room);                /* packet i of those that wait: its length; 0: no such; -1: longer than room */
void link_done(int n);                                          /* the first n have arrived */
void link_take(uint8_t *p, uint32_t n);                         /* one has come */
