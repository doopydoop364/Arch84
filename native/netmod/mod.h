/* mod.h: the door between Arch84 and its native module (docs/NETWORK_PLAN.md, "Where the C code goes"). Both sides include it. */
#include <stdint.h>
#define MOD_MAGIC 0x4D343841u           /* "A84M" */
#define MOD_API 1u                      /* one more whenever mod_api or the meaning of a number below changes */
#define MOD_TEXT 0x08000000u            /* where mk_mod.py links the code, and the data: the loader corrects the words that point there */
#define MOD_DATA 0x20000000u

/* the file: this, then `fix` places (u16, words from the start of the data), padding to 4, the code, the first contents of the data */
typedef struct { uint32_t magic, api, code, data, zero, fix, entry, got; } mod_head;

/* everything of Arch84 that the module may call. The first argument is always this table: `home` is Arch84's r9, which each of them needs back */
typedef struct mod_api mod_api;
struct mod_api {
    uint32_t home;
    uint32_t (*ms)(const mod_api *);
    int (*random)(const mod_api *, void *to, uint32_t n);                       /* 1: done */
    int (*sha256)(const mod_api *, const void *p, uint32_t n, uint8_t *to);     /* 1: done */
};

typedef int (*mod_entry)(const mod_api *api, int what, void *arg, uint32_t n);
enum { MOD_TEST = 0 };
