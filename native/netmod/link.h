/* link.h: packets in signed frames, between the calculator and the bridge. link.c; the other end is tools/a84link.py; docs/NETWORK_PLAN.md, "The frames" */
#include <stdint.h>
#define LINK_ROOM 2860u         /* the longest frame upwards: what the strip holds with six bits in a dot (A84NS.MAXDENSE) */
#define LINK_AGAIN 1000u        /* ms: a frame that nobody confirms is drawn again (something may have covered it) */
enum { LINK_BAD = -4 };
enum { LINK_ALONE, LINK_ASKS, LINK_REFUSED, LINK_UP };          /* never paired; looks for the bridge; this computer is not paired; connected */

int link_up(void);                                              /* 1: done */
int link_in(uint8_t *f, uint32_t room);                         /* a frame of the bridge (changed in place): packets taken from it, or LINK_BAD */
int link_out(uint8_t *f, uint32_t room, uint32_t now);          /* the next frame to draw: its length, 0: what is on the screen still holds */
int link_state(void);
int hmac(const uint8_t *key, const uint8_t *p, uint32_t n, uint8_t *to);        /* of up to 448 bytes; 1: done */
int same(const uint8_t *a, const uint8_t *b, uint32_t n);       /* takes the same time wherever they differ */

int x25519(unsigned char *point, const unsigned char *k);       /* pair.c: point = k * point, 32 bytes each; 0: the result is nothing but zeros */
void wipe(void *p, uint32_t n);                                 /* pair.c */
int pair_begin(void);
int pair_step(void);                                            /* PAIR_.. (mod.h) */
int pair_ask(int (*ask)(const char *number, const char *who));
uint32_t pair_out(uint8_t *to);
void pair_in(const uint8_t *b, uint32_t n);
void pair_closed(void);
void pair_end(void);
void link_again(void);                                          /* the pairs have changed: from the beginning */
void link_say(void);                                            /* something new to draw */

int wall_up(const uint8_t *own, const uint8_t *computer);       /* wall.c: 4 bytes each; 0: not these */
int wall_out(const uint8_t *p, uint32_t n, uint32_t now);       /* may this packet go? p holds 40 bytes of it, or all */
int wall_in(const uint8_t *p, uint32_t n, uint32_t now);
int wall_public(uint32_t address);
int wall_tcp(uint32_t to, uint16_t port);                       /* may a connection go there? */
int talk(int what, uint8_t *arg, uint32_t n);                  /* talk.c: names and TCP */
int talk_hold(int i);                                           /* connection i is ours now, not Python's; 1: done */
int talk_read(int i, uint8_t *to, uint32_t n);                  /* as NET_READ, NET_WRITE */
int talk_write(int i, const uint8_t *b, uint32_t n);
int remote(uint8_t *arg, uint32_t n);                           /* remote.c: ssh */
int remote_forget(const uint8_t *arg, uint32_t n);
int remote_mine(uint8_t *arg, uint32_t n);
void remote_end(int i);                                         /* connection i goes */

/* net.c has these: */
int link_get(int i, uint8_t *to, uint32_t room);                /* packet i of those that wait: its length; 0: no such; -1: longer than room */
void link_done(int n);                                          /* the first n have arrived */
void link_take(uint8_t *p, uint32_t n);                         /* one has come */
int link_random(uint8_t *to, uint32_t n);                       /* 1: done */
int link_sha(const uint8_t *p, uint32_t n, uint8_t *to);        /* of up to 512 bytes; 1: done */
int link_id(uint8_t *to);                                       /* the 8 bytes by which computers know us; 0: never paired */
int link_key(const uint8_t *computer, uint8_t *to);             /* the 32 bytes that we share with the computer of these 8 bytes; 0: none */
