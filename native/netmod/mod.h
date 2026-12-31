/* mod.h: the door between Arch84 and its native module (docs/NETWORK_PLAN.md, "Where the C code goes"). Both sides include it. */
#include <stdint.h>
#define MOD_MAGIC 0x4D343841u           /* "A84M" */
#define MOD_API 5u                      /* one more whenever mod_api or the meaning of a number below changes */
#define MOD_TEXT 0x08000000u            /* where mk_mod.py links the code, and the data: the loader corrects the words that point there */
#define MOD_DATA 0x20000000u

/* the file: this, then `fix` places (u16, words from the start of the data), padding to 4, the code, the first contents of the data, its letter (N, or L: native/tlsmod) and 7 zeros */
typedef struct { uint32_t magic, api, code, data, zero, fix, entry, got; } mod_head;

/* everything of Arch84 that the module may call. The first argument is always this table: `home` is Arch84's r9, which each of them needs back */
typedef struct mod_api mod_api;

/* a computer that we are paired with. Behind it the caller keeps 8 bytes more: our own name */
typedef struct { uint8_t who[8], key[32]; char name[16]; } mod_pair;
enum {
    KEYS_ID,            /* our name, if we are paired with anybody */
    KEYS_NEW,           /* our name, a new one if we have none (it is stored with the first pair) */
    KEYS_GET,           /* by who: the rest */
    KEYS_KEEP,          /* store it */
    KEYS_DROP,          /* by who */
    KEYS_NTH,           /* and more: number 0, 1, .. without the key */
    KEYS_OWN = 512,     /* the same for the user's own key (key: the secret half) */
    KEYS_HOSTS = 256    /* + KEYS_GET to KEYS_NTH: the same for the servers that ssh knows (key: theirs, 32 bytes) */
};

enum { ASK_PAIR, ASK_HOST, ASK_SECRET, ASK_FORGET, ASK_KEY, ASK_RENEW };    /* arch84_keys.c */
#define ASK_ROOM 129u                       /* of a password, with its zero */

struct mod_api {
    uint32_t home;
    uint32_t (*ms)(const mod_api *);
    int (*random)(const mod_api *, void *to, uint32_t n);                       /* 1: done */
    int (*sha256)(const mod_api *, const void *p, uint32_t n, uint8_t *to);     /* 1: done */
    int (*keys)(const mod_api *, int what, mod_pair *);                         /* arch84_keys.c; 1: done */
    int (*ask)(const mod_api *, int what, char *code, const char *who);         /* a question on the screen, ASK_..; 1: yes */
};

/* n: bytes at arg (4-aligned). What comes back: 0 or more, or below 0 */
typedef int (*mod_entry)(const mod_api *api, int what, void *arg, uint32_t n);
enum {
    MOD_TEST,           /* mod.c */
    NET_UP,             /* our address, the router's, 4 bytes each */
    NET_IN,             /* a frame of the bridge, changed in place: packets in it */
    NET_OUT,            /* the next frame to draw, into arg: its length, 0: nothing new */
    NET_STATE,          /* 0 never paired, 1 looks for the bridge, 2 this computer is not paired, 3 connected */
    NET_PING,           /* address, 4 bytes, then what to send (at most 64) */
    NET_PONG,           /* the answer: milliseconds, NET_WAIT: not yet */
    NET_PAIR,           /* 0: begin; 1: how far is it (PAIR_..); 2: ask now: the screen shows the number until somebody decides, 1: yes, and it is stored */
    NET_WHO,            /* number of a pair -> 8 bytes that stand for the computer, 16 of its name; NET_BAD: no more */
    NET_FORGET,         /* the 8 bytes: this computer is no longer paired */
    /* talk.c */
    NET_LOOK,           /* a name: ask for its address */
    NET_FOUND,          /* 0: here it is, 4 bytes; NET_WAIT; NET_BAD: it has none */
    NET_OPEN,           /* address, 4 bytes, port, 2: a TCP connection -> its number, for the first byte of the next ones */
    NET_WRITE,          /* number, 3 bytes nothing, what to send -> how much of it was taken; NET_WAIT: not connected yet */
    NET_READ,           /* number -> what came is at arg; 0: that was all; NET_WAIT: nothing now */
    NET_END,            /* number, then 0: we send nothing more; 1: forget it */
    NET_LEFT,           /* how many connections still have something that the other side has not confirmed */
    /* mod.c; the network need not be up */
    NET_SIGNED,         /* an Ed25519 key, 32 bytes, a signature, 64, what was signed: 0: it is right, NET_BAD */
    NET_SSH,            /* first byte: SSH_BEGIN .. (remote.c) */
    NET_SUM,            /* first byte: 0 begin (second byte: 0 SHA-512, 1 SHA-256), 1 what follows is more of it, 2 the end -> its length, the sum is at arg (64 bytes of room).
                           One at a time (mod.c; the network need not be up) */
};
enum {
    SSH_BEGIN,          /* connection, port (2), "host\0user\0": from now on Python cannot read or write that connection */
    SSH_TURN,           /* -> state + 256 * why it is over (ssh.h) */
    SSH_ASK,            /* the question that is next: is this the right server, the user's key if there is one (once; not if arg[1]), or the password. 1: yes, 2: that key signs, 3: it must not, or the server asks itself: once more; NET_SHUT: no way is left */
    SSH_WAYS,           /* ssh_ways() + 16 * ssh_fails() */
    SSH_RUN,            /* columns (0: no terminal), rows, 0, the command and a zero; no command: a shell */
    SSH_READ,           /* what came is at arg; + 65536: errors */
    SSH_WRITE,          /* 3 bytes nothing, what to send -> how much of it was taken */
    SSH_EOF, SSH_EXIT,
    SSH_FORGET,         /* 0, port (2), "host\0": its key, after a question. 0: done, NET_BAD: not known, NET_SHUT: a no. The network need not be up */
    SSH_MINE            /* 36 bytes -> the public half of the user's key at arg + 4; arg[1]: make one first (a question if there is one). 0: done, NET_BAD: there is none, NET_SHUT: a no */
};
/* the module L, native/tlsmod/tmod.c: one TLS connection. The states and reasons are in tls.h */
enum {
    SEC_BEGIN,          /* the time (seconds since 1970, 4 bytes), "host\0" */
    SEC_STATE,          /* -> state | reason << 8 | the server's no << 16 */
    SEC_IN,             /* what came from the server -> how much of it was taken */
    SEC_OUT,            /* -> so much at arg has to go to the server */
    SEC_READ, SEC_WRITE,    /* what is said, in the clear -> how much */
    SEC_CLOSE           /* we say nothing more */
};
enum { PAIR_NONE, PAIR_CALLS, PAIR_CLOSED, PAIR_READY, PAIR_DONE };     /* no answer yet; the bridge does not pair now; the number is there; stored */
enum { NET_WAIT = -2, NET_DOWN = -3, NET_BAD = -4, NET_SHUT = -5 /* the firewall does not let it out */, NET_CUT = -6 /* the connection broke, or never came up */ };
