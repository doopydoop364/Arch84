/* arch84_evapp.c: other programs of EVOKER 2 (.evapp), started from Arch84. As app_loader.c of EVOKER's SDK does it, but the memory is
 * a block of Python's own, and the program gets a copy of EVOKER's table of functions with a few of ours in it. Its code runs in the
 * Archive, where it lies. A program that crashes takes Arch84 along: A84E1 saves first.
 *   time.apps()    -> [(title, description)], None: this EVOKER is too old
 *   time.apps(i)   runs one -> what it returned
 *   time.apps(i, 1) for one that needs more than is free: Python's whole memory, once Arch84 has ended (embed.c calls arch84_lend; the
 *                  loader then starts Arch84 again, if time.restart was called). -1 in place of i: forget that. MemoryError: too large for that too */
#include <string.h>
#include "py/runtime.h"
#include "py/gc.h"

#define ARCHIVE_BASE 0x00D00000u
#define ARCHIVE_END  0x01000000u
#define GUARD 0x5AFE57ACu
#define SCREEN (320 * 240 * 2)

typedef struct { uint32_t magic, status, unused, class, length, inner, name_bytes; uint16_t name[8]; } record_t;
typedef struct {
    uint32_t magic, version, size;
    char title[16], desc[40], more[16];
    uint16_t icon[256];
    struct {
        uint32_t magic;
        uint16_t version, header;
        uint32_t text, data, bss, heap, stack, entry, got, relocs, flags, r[5];
    } h;
    uint32_t body[];
} package_t;

void *arch84_api(void);                 /* arch84_gfx.c */
void arch84_gfx_init(void *);
int arch84_slot(void), arch84_front_slot(void);

static const package_t *next(uint32_t *end) {
    for (;;) {
        const record_t *r = (const record_t *)(*end - sizeof(record_t));
        if ((uint32_t)r < ARCHIVE_BASE || r->magic != 0x23455432u || r->length > ARCHIVE_END) return NULL;
        uint32_t n = (r->length + 3) & ~3u;
        if (n > (uint32_t)r - ARCHIVE_BASE) return NULL;
        *end = (uint32_t)r - n;
        const package_t *p = (const package_t *)(*end + r->inner);
        if (r->status != 0xFF || r->class != 0x11 || r->inner & 3 || r->length <= r->inner + sizeof(package_t)) continue;
        uint32_t room = r->length - r->inner - sizeof(package_t);       /* for text, data and the list of places */
        if (p->magic != 0x50415645u || p->version != 4 || p->h.magic != 0x41585645u || p->h.version != 1 || p->h.header != 64) continue;
        if ((p->h.text | p->h.data | p->h.bss | p->h.heap | p->h.stack | p->h.got) & 3 || p->h.flags & ~1u) continue;
        if (p->h.text > room || p->h.data > room - p->h.text || p->h.relocs > (room - p->h.text - p->h.data) / 4) continue;
        if (p->h.entry >= p->h.text || p->h.entry & 1 || p->h.got > p->h.data || p->h.stack < 0x400) continue;
        if ((p->h.bss | p->h.heap | p->h.stack) >= 0x180000u || !memcmp(p->title, "ARCH84", 7)) continue;      /* (we run already) */
        return p;
    }
}

static size_t len(const char *s, size_t most) { size_t n = 0; while (n < most && s[n]) n++; return n; }

/* Where EVOKER keeps its three words about the screen: the screen, a handle and the address of the buffer that present() copies there.
 * It has none for us (FLAG_DIRECT_SCREEN); with ours in it, its own present() works for the program. present_rows() loads their
 * address with adr.w r3. NULL: this EVOKER looks different, the program draws straight to the screen. */
static uint32_t *screen_words(const uint32_t *api) {
    const uint16_t *c = (const uint16_t *)(api[31] & ~1u);
    for (int i = 0; i < 24; i++, c++) {
        uint32_t sub = (c[0] & 0xFBFF) == 0xF2AF;
        if ((!sub && (c[0] & 0xFBFF) != 0xF20F) || (c[1] & 0x8F00) != 0x0300) continue;
        uint32_t n = (c[0] >> 10 & 1) << 11 | (c[1] >> 12 & 7) << 8 | (c[1] & 255), pc = ((uint32_t)c + 4) & ~3u;
        uint32_t *w = (uint32_t *)(sub ? pc - n : pc + n);
        return !((uint32_t)w & 3) && w[0] == api[0] && !w[1] && !w[2] ? w : NULL;
    }
    return NULL;
}

/* The program calls these two with its own r9: they must not use anything of ours (a static variable, a function through the GOT). */
static int no_app(int i) { (void)i; return 0; }
static void nothing(void) { }

__attribute__((naked, noinline)) static int enter(uint32_t top, const uint32_t *regs) {
    __asm__ volatile (
        "push {r4-r11, lr}\n"
        "mov  r4, sp\n"
        "mov  sp, r0\n"
        "ldrd r12, r9, [r1], #8\n"
        "ldmia r1, {r0-r3}\n"
        "blx  r12\n"
        "mov  sp, r4\n"
        "pop  {r4-r11, pc}\n");
}

static uint32_t wants(const package_t *p) { return p->h.data + p->h.bss + p->h.heap + p->h.stack + 24; }

/* m: its memory, size bytes. back: SCREEN bytes to draw in, or NULL. *ret: what it returned -> false: it wrote over the end of its stack */
static bool run_in(const package_t *p, uint8_t *m, uint32_t size, void *back, uint32_t *words, int *result) {
    uint32_t *api = arch84_api(), table[38];
    uint32_t screen = api[0];
    memset(back ? back : (void *)screen, 0xFF, SCREEN);
    if (back) { words[1] = 1; words[2] = api[0] = (uint32_t)back; }     /* (no handle: only run_app and uninstall look at it, ours below) */
    memcpy(table, api, sizeof(table));
    table[11] = (uint32_t)no_app;                   /* run_app */
    table[12] = 0;                                  /* app_count */
    table[29] = (uint32_t)nothing;                  /* uninstall: that would be all of EVOKER */
    uint32_t ram = ((uint32_t)m + 7) & ~7u, top = ((uint32_t)m + size) & ~7u, text = (uint32_t)p->body, low = ram + p->h.data + p->h.bss;
    const uint32_t *src = p->body + p->h.text / 4, *at = src + p->h.data / 4;
    memcpy((void *)ram, src, p->h.data);
    memset((void *)(ram + p->h.data), 0, p->h.bss);
    int ret = -1;
    bool ok = true;
    for (uint32_t i = 0; i < p->h.relocs && ok; i++) {
        if ((ok = !(at[i] & 3) && at[i] < p->h.data)) {
            uint32_t *w = (uint32_t *)(ram + at[i]);
            if (*w >= 0x20000000u) *w += ram - 0x20000000u;
            else if (*w >= 0x08000000u) *w += text - 0x08000000u;
        }
    }
    volatile uint32_t *guard = (volatile uint32_t *)(top - p->h.stack);
    uint32_t regs[6] = { (text + p->h.entry) | 1, ram + p->h.got, (uint32_t)table, ram, low, (uint32_t)guard };
    *guard = GUARD;
    __asm__ volatile ("dsb\n isb" ::: "memory");
    if (ok) ret = enter(top, regs);
    ok = ok && *guard == GUARD;
    api[0] = screen;
    if (back) words[1] = words[2] = 0;
    int (*down)(uint16_t) = (int (*)(uint16_t))api[32];         /* the key that ended it is not for us */
    for (uint32_t quiet = 0, i = 0; quiet < 3 && i < 200; i++) {
        uint32_t d = 0;
        for (uint16_t k = 1; k <= 64; k++) d |= (uint32_t)down(k);
        quiet = d ? 0 : quiet + 1;
        for (int n = 0; n < 16 && ((uint16_t (*)(void))api[7])(); n++) { }
        ((void (*)(uint32_t))api[15])(10);
    }
    arch84_gfx_init(api);
    *result = ret;
    return ok;
}

static int run(const package_t *p) {
    uint32_t need = wants(p), size = need + 0x10000, *words = p->h.flags & 1 ? NULL : screen_words(arch84_api());
    void *back = words ? m_malloc_maybe(SCREEN) : NULL;         /* the program draws there */
    uint8_t *m = m_malloc_maybe(size);
    if (!m) m = m_malloc_maybe(size = need);
    if (!m) { m_free(back); back = NULL; m = m_malloc(need); }  /* (MemoryError: it does not fit) */
    int ret;
    bool ok = run_in(p, m, size, back, words, &ret);
    m_free(back);
    m_free(m);
    if (!ok) mp_raise_ValueError(MP_ERROR_TEXT("it damaged its memory"));
    return ret;
}

/* The one that gets everything. By its title: saving may move the packages meanwhile. */
static char lent[16];
extern uint32_t arch84_heap[2];         /* embed.c: from, to */
void arch84_lend(void) {
    if (!lent[0]) return;
    uint32_t end = ARCHIVE_END, lo = (arch84_heap[0] + 7) & ~7u, size = (arch84_heap[1] & ~7u) - lo;
    for (const package_t *p; (p = next(&end)) != NULL; ) {
        if (memcmp(p->title, lent, 16)) continue;
        uint32_t need = wants(p), *words = p->h.flags & 1 ? NULL : screen_words(arch84_api());
        void *back = NULL;
        if (words && size >= need + SCREEN) back = (void *)(lo + (size -= SCREEN));
        int ret;
        if (size >= need) run_in(p, (uint8_t *)lo, size, back, words, &ret);
        break;
    }
    lent[0] = 0;
}

/* For ti_system.part (arch84_store.c): what lies in a file of the Archive is something that a package may bring, and so take away */
bool arch84_a_program(const uint8_t *p, uint32_t len) {
    if (len < 0x200) return false;
    if (*(const uint32_t *)p == 0xFFFFFFFFu) return true;                 /* (one that was begun: how it starts is written last) */
    if (*(const uint32_t *)p == 0x50415645u) return memcmp(p + 12, "ARCH84", 7) != 0;     /* (.evapp; ours is the loader) */
    uint8_t s = 0;
    for (int i = 0x134; i < 0x14D; i++) s = s - p[i] - 1;
    return len >= 0x8000 && !(len & (len - 1)) && s == p[0x14D];
}

mp_obj_t arch84_apps(size_t n, const mp_obj_t *a) {
    uint32_t *api = arch84_api(), end = ARCHIVE_END;
    mp_obj_t l = mp_obj_new_list(0, NULL);
    if (api[26] < 6) return mp_const_none;                      /* EVOKER 1 has another format, and we stand where its programs run */
    int want = n ? mp_obj_get_int(a[0]) : -1;
    if (n && arch84_slot() != arch84_front_slot()) mp_raise_ValueError(MP_ERROR_TEXT("not in the background"));      /* (jobs stand still meanwhile) */
    if (n > 1) lent[0] = 0;
    if (n > 1 && want < 0) return mp_const_none;
    for (const package_t *p; (p = next(&end)) != NULL; ) {
        if (n > 1) {
            if (want--) continue;
            if (wants(p) + 8 > arch84_heap[1] - arch84_heap[0]) mp_raise_type(&mp_type_MemoryError);
            memcpy(lent, p->title, 16);
            return mp_const_none;
        }
        if (n) {
            if (!want--) return mp_obj_new_int(run(p));
            continue;
        }
        mp_obj_t t[2] = { mp_obj_new_str(p->title, len(p->title, 16)), mp_obj_new_str(p->desc, len(p->desc, 40)) };
        mp_obj_list_append(l, mp_obj_new_tuple(2, t));
    }
    if (n) mp_raise_ValueError(NULL);
    return l;
}
