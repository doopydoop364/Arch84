/* ssh.h: the client's side of SSH, without the network: bytes in, bytes out (ssh.c; docs/NETWORK_PLAN.md, "ssh") */
#include <stdint.h>
enum {
    SSH_NONE,
    SSH_HELLO,          /* waits for the server's first line */
    SSH_KEYS,           /* they agree on keys */
    SSH_ASKS,           /* the server has shown that it has the key ssh_print() is of. Is it the right one? ssh_trust() */
    SSH_OPENS,          /* encrypted; the server has not answered yet */
    SSH_READY,          /* now somebody can sign in (after a try: ssh_ways() says how; another one is possible) */
    SSH_SIGNS,          /* it looks at the password or the key */
    SSH_IN,             /* signed in: ssh_run() */
    SSH_STARTS,         /* the command or the shell begins */
    SSH_RUNS,           /* ssh_read, ssh_write */
    SSH_DONE,           /* it has ended: ssh_exit() */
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
    SSH_REFUSED,        /* ssh_trust(0) */
    SSH_CHANGED,        /* remote.c: the server has another key than the last time */
    SSH_CANNOT          /* the server does not start that (no terminal, no command, no channel) */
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
/* these: 1: it is on its way, 0: not now, or too long */
int ssh_password(const char *user, const char *password);       /* neither is kept */
int ssh_key(const char *user, const uint8_t *key);              /* Ed25519: 32 bytes secret, 32 public, as in OpenSSH's files */
int ssh_none(const char *user);                                 /* ask how one can sign in */
int ssh_talk(const char *user);                                 /* the server shall ask: SSH_READY again, and then */
const char *ssh_question(void);                                 /* what it asks (ssh_password() is the answer), or NULL */
int ssh_ways(void);                                             /* how one can sign in: 1 with a key, 2 with a password, 8: it asks itself; 4 is always there after a try; 0: nobody has tried yet */
int ssh_fails(void);                                            /* how often the server said no (also to ssh_none) */
int ssh_run(const char *command, int columns, int rows);        /* NULL: a shell. With columns: in a terminal */
int ssh_read(uint8_t *to, uint32_t n, int *kind);               /* what the program wrote: bytes; kind 0: output, 1: errors */
int ssh_write(const uint8_t *p, uint32_t n);                    /* -> how much of it was taken */
int ssh_eof(void);                                              /* nothing more for the program */
int ssh_exit(void);                                             /* its number; -1: it did not say, or a signal ended it */

typedef struct { uint32_t h[8], n; uint8_t b[64]; } sha256;
void sha256_begin(sha256 *);
void sha256_add(sha256 *, const void *, uint32_t);
void sha256_end(sha256 *, uint8_t *to);
