/* arch84_mod.c: loads Arch84's own native module (the network) and calls it. docs/NETWORK_PLAN.md, "Where the C code goes".
 * Only the very module that was built together with this interpreter: its length and SHA-256 are in mod_sum.h. Its data lie in memory that is
 * no Python object. No Python in here: test_mod.py runs this file in an emulated processor. */
#include <string.h>
#include "mod.h"
#include "mod_sum.h"

int arch84_sha(const void *p, uint32_t n, uint8_t *to);     /* 1: done */

static const mod_head *is_ours(const void *file, uint32_t n) {
    static const uint8_t want[32] = MOD_SHA;
    const mod_head *h = file;
    uint8_t got[32];
    if (n != MOD_LEN || (uintptr_t)file & 3 || !arch84_sha(file, n, got)) return NULL;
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
