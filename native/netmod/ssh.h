/* ssh.h: the client's side of SSH, without the network: bytes in, bytes out (ssh.c; docs/NETWORK_PLAN.md, "ssh") */
#include <stdint.h>
enum {
    SSH_NONE,
    SSH_HELLO,          /* waits for the server's first line */
    SSH_KEYS,           /* they agree on keys */
    SSH_ASKS,           /* the server has shown that it has the key ssh_print() is of. Is it the right one? ssh_trust() */
    SSH_OPENS,          /* encrypted; the server has not answered yet */
    SSH_READY,          /* now somebody can sign in */
    SSH_OVER            /* ssh_why() */
};
enum {
    SSH_FINE,
    SSH_NOT_SSH,        /* the other side speaks something else */
    SSH_OLD,            /* it has none of the ways of encryption that we have */
    SSH_FORGED,         /* a signature or a sum is wrong */
    SSH_ODD,            /* against the rules */
    SSH_LONG,           /* a message that does not fit */
    SSH_LEFT,           /* it has ended the connection */
    SSH_REFUSED         /* ssh_trust(0) */
};
void ssh_begin(void);
void ssh_end(void);                                     /* wipes everything */
uint32_t ssh_in(const uint8_t *p, uint32_t n);          /* what came from the server -> how much of it was taken (the rest: again later) */
uint32_t ssh_out(const uint8_t **p);                    /* what has to go there: its length */
void ssh_sent(uint32_t n);                              /* so much of it is gone */
int ssh_state(void);
int ssh_why(void);
void ssh_print(uint8_t *to);                            /* the SHA-256 of the server's key, 32 bytes: what ssh-keygen -l shows in base64 */
void ssh_trust(int yes);

typedef struct { uint32_t h[8], n; uint8_t b[64]; } sha256;
void sha256_begin(sha256 *);
void sha256_add(sha256 *, const void *, uint32_t);
void sha256_end(sha256 *, uint8_t *to);
