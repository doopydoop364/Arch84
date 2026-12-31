/* arch84_mod.c: loads Arch84's own native module (the network) and calls it. docs/NETWORK_PLAN.md, "Where the C code goes".
 * Only the very module that was built together with this interpreter: its length and fingerprint (chain, below) are in mod_sum.h. Its data lie in memory that is
 * no Python object. No Python in here: test_mod.py runs this file in an emulated processor. */
#include <string.h>
#include "mod.h"
#include "mod_sum.h"

int arch84_sha(const void *p, uint32_t n, uint8_t *to);     /* 1: done */

/* The chip takes some hundred bytes at once and refuses 19 KB (TI's code around it, 7.1.0.4421). So in a chain: the SHA-256 of the one before
 * (32 zeros at first) and the next 480 bytes. mk_mod.py does the same. 1: done */
static int chain(const uint8_t *p, uint32_t n, uint8_t *h) {
    uint8_t b[32 + 480];
    memset(b, 0, 32);
    for (uint32_t i = 0; i < n; i += 480) {
        uint32_t k = n - i < 480 ? n - i : 480;
        memcpy(b + 32, p + i, k);
        if (!arch84_sha(b, 32 + k, h)) return 0;
        memcpy(b, h, 32);
    }
    return n != 0;
}

static const mod_head *is_ours(const void *file, uint32_t n) {
    static const uint8_t want[32] = MOD_SHA;
    const mod_head *h = file;
    uint8_t got[32];
    if (n != MOD_LEN || (uintptr_t)file & 3 || !chain(file, n, got)) return NULL;
    uint8_t bad = 0;
    for (int i = 0; i < 32; i++) bad |= got[i] ^ want[i];
    return bad || h->magic != MOD_MAGIC || h->api != MOD_API ? NULL : h;
}

/* how much memory it wants; 0: this is not our module */
uint32_t arch84_mod_size(const void *file, uint32_t n) {
    const mod_head *h = is_ours(file, n);
    return h ? h->data + h->zero : 0;
}

/* its data to ram (8-aligned, arch84_mod_size bytes). 1: done. (What was hashed has been checked by mk_mod.py: no second look at each number) */
int arch84_mod_load(const void *file, uint32_t n, void *ram) {
    const mod_head *h = is_ours(file, n);
    if (!h) return 0;
    const uint16_t *fix = (const uint16_t *)(h + 1);
    const uint8_t *code = (const uint8_t *)file + ((sizeof *h + 2 * h->fix + 3) & ~3u);
    memcpy(ram, code + h->code, h->data);
    memset((uint8_t *)ram + h->data, 0, h->zero);
    for (uint32_t i = 0; i < h->fix; i++) {
        uint32_t *w = (uint32_t *)ram + fix[i];
        *w += *w >= MOD_DATA ? (uint32_t)(uintptr_t)ram - MOD_DATA : (uint32_t)(uintptr_t)code - MOD_TEXT;
    }
    return 1;
}

/* r9 is the module's while it runs. (r4 to r11 are its to keep, as for every function) */
__attribute__((naked, noinline)) static int enter(const mod_api *api, int what, void *arg, uint32_t n, mod_entry f, uint32_t got) {
    __asm__ volatile (
        "push {r4, r9, r10, lr}\n"
        "ldr  r12, [sp, #16]\n"
        "ldr  r9, [sp, #20]\n"
        "blx  r12\n"
        "pop  {r4, r9, r10, pc}\n");
}

/* after arch84_mod_load of the same file: calls it */
int arch84_mod_call(const void *file, void *ram, const mod_api *api, int what, void *arg, uint32_t n) {
    const mod_head *h = file;
    uint32_t code = (uint32_t)(uintptr_t)file + ((sizeof *h + 2 * h->fix + 3) & ~3u);
    return enter(api, what, arg, n, (mod_entry)(uintptr_t)((code + h->entry) | 1), (uint32_t)(uintptr_t)ram + h->got);
}

#ifndef MOD_ALONE       /* the rest is for the calculator */
#include "py/runtime.h"
#include "arch84_crypt.h"

const uint32_t *arch84_net_file(void);          /* pack.c: part N of the set that runs, or NULL */
uint32_t arch84_ms(void);
int arch84_keys(int what, mod_pair *p);

bool arch84_job(void);
int arch84_ask(int kind, char *code, const char *who);
/* not beside another job: it would stand still for as long, and it could have drawn something there */
__attribute__((used, noinline)) static int asks(int kind, char *code, const char *who) { return !arch84_job() && arch84_ask(kind, code, who); }

/* The module calls these with its own r9 */
#define HOME(name, real) __attribute__((naked)) static void name(void) { __asm__ volatile ( \
        "push {r3, r9, r10, lr}\n ldr r9, [r0]\n mov r0, r1\n mov r1, r2\n mov r2, r3\n bl " #real "\n pop {r3, r9, r10, pc}\n"); }
HOME(home_ms, arch84_ms)
HOME(home_random, arch84_random)
HOME(home_sha, arch84_sha)
HOME(home_keys, arch84_keys)
HOME(home_ask, asks)

static const void *loaded;                      /* where the module lies that has been checked */

/* Python may write into parts that are not in use (arch84_store.c). After the check nobody may touch this one any more: bytes that are 0xFF can still
 * be written, and the check would be worth nothing */
bool arch84_mod_busy(const void *p) { return p && p == loaded; }

/* time.net(what, bytearray) -> what the module says. time.net(): forget it and its memory */
static void table(mod_api *api) {
    *api = (mod_api){ 0, (uint32_t (*)(const mod_api *))home_ms, (int (*)(const mod_api *, void *, uint32_t))home_random,
                      (int (*)(const mod_api *, const void *, uint32_t, uint8_t *))home_sha, (int (*)(const mod_api *, int, mod_pair *))home_keys,
                      (int (*)(const mod_api *, int, char *, const char *))home_ask };
    __asm__ volatile ("mov %0, r9" : "=r" (api->home));
}

mp_obj_t arch84_net_call(size_t n, const mp_obj_t *a) {
    mod_api api;
    table(&api);
    if (!n) {
        if (MP_STATE_PORT(arch84_net_ram)) {        /* (Python gets this memory next: first the keys go) */
            uint32_t size = ((const mod_head *)loaded)->data + ((const mod_head *)loaded)->zero;
            memset(MP_STATE_PORT(arch84_net_ram), 0, size);
        }
        MP_STATE_PORT(arch84_net_ram) = NULL;
        loaded = NULL;
        return mp_const_none;
    }
    mp_buffer_info_t b;
    mp_get_buffer_raise(a[1], &b, MP_BUFFER_RW);
    if ((uintptr_t)b.buf & 3) mp_raise_ValueError(NULL);
    if (!MP_STATE_PORT(arch84_net_ram)) {
        const void *f = arch84_net_file();
        loaded = f;                             /* (first: no gap between the check and the lock) */
        uint32_t size = f ? arch84_mod_size(f, MOD_LEN) : 0;
        void *ram = size ? m_malloc_maybe(size) : NULL;
        if (!ram || !arch84_mod_load(f, MOD_LEN, ram)) {
            loaded = NULL;
            if (size && !ram) m_malloc_fail(size);
            mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("no network part"));
        }
        MP_STATE_PORT(arch84_net_ram) = ram;
    }
    return mp_obj_new_int(arch84_mod_call(loaded, MP_STATE_PORT(arch84_net_ram), &api, mp_obj_get_int(a[0]), b.buf, b.len));
}
#endif
