/* mploader: stage + relocate + launch the MicroPython-in-flash image (mp.img).
 *
 * Resolves the image stored as archive var "mpim", parses its header, XIPs the
 * flash segment (code/rodata) in place, copies the RAM segment to the app heap,
 * applies the two-bias R_ARM_RELATIVE relocations (validated PC-side by
 * tools/sim_relocate.py), sets r9 = GOT base, and jumps to the interpreter entry
 * passing (api, heap_lo, heap_hi). Starts at once; the check screen comes
 * only when something is wrong, or with DEL held (or pressed right after ENTER).
 *
 * Two versions of EVOKER, one source (EVO_API_VERSION of the SDK decides):
 *   1.x  the loader is copied to RAM, 128 KB of it are there for all        -> mploader.ev2i   (sh native/build.sh)
 *   2.x  it runs from the Archive and gets all the free RAM (EVOKER2 below) -> mploader.evapp  (sh native/build2.sh)
 */
#include "evo_api.h"
#include "evo_lib.h"
#include "clean.h"
#if EVO_API_VERSION >= 6u
#define EVOKER2 1
#else
#define EVOKER2 0
#endif

/* interpreter entry: (api, heap_lo, heap_hi, pack_base) -> status.
 * pack_base is the flash address of the read-only 'APK1' .mpy pack (0 if none);
 * embed.c's mp_app_entry takes it as its 4th arg (r3). Must match that ABI. */
typedef int (*mp_entry_fn)(void *api, void *heap_lo, void *heap_hi, void *pack);

#include "pick.h"

#if !EVOKER2
/* app heap window from app.ld */
extern char __heap_low, __heap_high;
/* end of the loader's own image (code+rodata); section symbol, biased to
 * scratch_base + image_size by the resident. Everything above it in the scratch
 * is free (the loader has bss_size 0 and keeps no live state there after launch),
 * so M3 places the interpreter RAM seg + heap starting here to reclaim the
 * otherwise-unused image region (~62 KB), not at the resident's heap_low. */
extern char __image_end;
#endif

static void hex8(unsigned int v, char *o) {
    static const char d[] = "0123456789ABCDEF";
    for (int i = 0; i < 8; i++) o[i] = d[(v >> ((7 - i) * 4)) & 0xF];
    o[8] = 0;
}

/* set r9 = got, call entry(api, lo, hi, pack); r9 is callee-saved so we restore
 * ours. All six args are held in callee-saved regs (r4-r8, r10) so they survive
 * the blx. r3 (4th arg = pack base) is loaded after the align push. */
static int launch(void *entry, void *got, void *api, void *lo, void *hi, void *pack) {
    register void *e  __asm__("r4") = entry;
    register void *g  __asm__("r5") = got;
    register void *a  __asm__("r6") = api;
    register void *l  __asm__("r7") = lo;
    register void *hh __asm__("r8") = hi;
    register void *pk __asm__("r10") = pack;
    register int   rv __asm__("r0");
    __asm__ volatile(
        "mov   r0, %[a]\n"
        "mov   r1, %[l]\n"
        "mov   r2, %[hh]\n"
        "push  {r3, r9}\n"       /* 2 regs keep SP 8-aligned (AAPCS) */
        "mov   r3, %[pk]\n"       /* 4th arg = flash pack base (0 if none) */
        "mov   r9, %[g]\n"        /* GOT base for single-pic-base code */
        "blx   %[e]\n"
        "pop   {r3, r9}\n"
        : "=r"(rv)
        : [e]"r"(e), [g]"r"(g), [a]"r"(a), [l]"r"(l), [hh]"r"(hh), [pk]"r"(pk)
        : "r1","r2","r3","r12","lr","cc","memory");
    return rv;
}

/* The resident calls app entries with r0=api, r1=scratch_base, r2=heap_low,
 * r3=heap_high, all biased by the scratch base (see run_ev2i in dynamic.S).
 * We MUST use these, not &__heap_low/&__heap_high: __heap_high is an absolute
 * symbol (0x1F000) that evimg does NOT bias, so &__heap_high is wrong at
 * runtime. We take the entry's 4 args explicitly instead of EVO_ENTRY. */
static int start(AppAPI *api, void *ev_scratch, void *ev_heap_lo, void *ev_heap_hi);

__attribute__((section(".text.entry")))
int app_main(AppAPI *api, void *ev_scratch, void *ev_heap_lo, void *ev_heap_hi) {
    while (start(api, ev_scratch, ev_heap_lo, ev_heap_hi)) {}       /* (1: `reboot` after an update) */
    return 0;
}

static int start(AppAPI *api, void *ev_scratch, void *ev_heap_lo, void *ev_heap_hi) {
#if !EVOKER2
    (void)&__heap_low; (void)&__heap_high;
#endif
    (void)ev_scratch;
    unsigned int bad = 0, launched = 0, ret = 0;
    int why = ar_full();
    if (why) {
        api->clear(C_CREAM);
        draw_app_header(api, "ARCH84", C_BLUE);
        int by_itself = ar_power();
        api->draw_text(16, 50, why == 1 ? "The Archive is nearly full." : "Your files are encrypted now, but", C_DARK, 1);
        api->draw_text(16, 66, why == 1 ? by_itself ? "The space of old saves gets free." : "Free the space of old saves?"
                                        : by_itself ? "old readable copies remain: erasing." : "old readable copies remain. Erase?", C_DARK, 1);
        api->draw_text(16, 90, "It can take some minutes. Do not", C_RED, 1);
        api->draw_text(16, 104, "reset it or let the battery run out:", C_RED, 1);
        api->draw_text(16, 118, "all archived files would be lost.", C_RED, 1);
        if (!by_itself) api->draw_text(16, 142, "The battery is low: plug it in first.", C_DARK, 1);
        draw_app_footer(api, by_itself ? "CLEAR NOT NOW" : "ENTER YES   CLEAR NOT NOW");
        api->present();
        unsigned int k = 0;
        if (by_itself) {        /* three seconds to say no: if it ever did not help, one could not get past it otherwise */
            for (u32 t0 = api->ticks(); k != K_ENTER && k != K_CLEAR && api->ticks() - t0 < 3000u; ) k = api->poll_key();
            if (k != K_CLEAR) k = K_ENTER;
        } else do k = api->wait_key(); while (k != K_ENTER && k != K_CLEAR);
        if (k == K_ENTER) {
#if EVOKER2
            /* This code runs from the Archive: collecting would move it. EVOKER does it when an app has ended, if a file did not
             * fit and would fit afterwards. So ask for one that is a bit too large (nothing is written), and end.
             * No file may be larger than 1 MB: with more room than that, files of our own code use it up first. */
            api->draw_text(16, 160, "Working... please wait.", C_BLUE, 1);
            api->present();
            set_t own;
            pick(&own);
            for (int n = 0; !own.why && n < 60 && (api->file_space() >= 0xF0000u || (why == 2 && !n)); n++)
                if (api->file_write("A84ROOM", (void *)own.mpim, own.h->flash_size & ~3u)) break;
            api->file_delete("A84ROOM");
            u32 want = api->file_space() + (why == 1 ? ar_dead() / 2u : 4u);
            if (want > 0xFFFFFu) want = 0xFFFFFu;
            if (want > api->file_space() && api->file_write("A84ROOM", &want, want) == -2) return 0;
#else
            api->draw_text(16, 160, "Working... please wait.", C_BLUE, 1);
            api->present();
            AR_COLLECT();
#endif
        }
    }
    set_t set;                          /* (on this stack, which stays in place while the interpreter runs) */
    pick(&set);
    unsigned int mpim = set.mpim, mpix = (unsigned int)set.h, crc_calc = set.crc;
    const mp2_hdr_t *h = set.h;
    int ok_crc = !set.why, pack_ok = set.packs[1] != 0;
    u32 *packs = set.packs;
    unsigned int pack_base = pack_ok ? (unsigned int)packs : 0;

#if EVOKER2
    /* One block of all the free RAM: [our data, bss][here: free][our stack]. ev_heap_hi is the guard word below the stack. */
    unsigned int heap_hi_v = (unsigned int)ev_heap_hi & ~7u;
    unsigned int ram_base  = ((unsigned int)ev_heap_lo + 7u) & ~7u;
#else
    /* Memory window. heap_hi from the resident arg (base-biased). ram_base just
     * past the loader's own image (M3: reclaim the unused image region). Fall back
     * to the resident heap_low if __image_end lands outside the expected range. */
    unsigned int heap_hi_v = (unsigned int)ev_heap_hi;
    unsigned int img_end   = ((unsigned int)&__image_end + 7u) & ~7u;
    unsigned int ram_base  = img_end;
    if (!(ram_base > (unsigned int)ev_scratch && ram_base < (unsigned int)ev_heap_lo))
        ram_base = (unsigned int)ev_heap_lo;          /* conservative fallback */
#endif
    unsigned int heap_lo_v = ok_crc ? ram_base + ((h->ram_memsz + 7u) & ~7u) : 0;
    unsigned int sp_v; __asm__ volatile("mov %0, sp" : "=r"(sp_v));
    unsigned int win = (heap_hi_v > heap_lo_v) ? (heap_hi_v - heap_lo_v) : 0;
#if EVOKER2
    int safe = ok_crc && (heap_lo_v < heap_hi_v) && (win >= 0x2000u) && (win <= 0x80000u) && (sp_v >= heap_hi_v);
#else
    /* bss_size 0 (loader keeps no live state above __image_end) is what makes the
     * reclaim safe; verify it via the resident's heap_low == scratch + image(0x10000). */
    int bss_zero = ((unsigned int)ev_heap_lo == (unsigned int)ev_scratch + 0x10000u);
    int safe = ok_crc && bss_zero && (heap_lo_v < heap_hi_v)
               && (win >= 0x2000u) && (win <= 0x20000u)
               && (ram_base >= (unsigned int)ev_scratch)
               && (sp_v < ram_base || sp_v >= heap_hi_v);

#endif
    unsigned int lim; __asm__ volatile("mrs %0, psplim" : "=r"(lim));   /* 0: not allowed to know */
    int show = !safe;
#ifdef PROBE
    show = 1;
#endif
    for (u32 t0 = api->ticks(); !show && api->ticks() - t0 < 300u; )
        if (api->key_down(K_DEL) || api->poll_key() == K_DEL) show = 1;

    char hb[9];
    for (;;) {
        if (!launched && show) {
            api->clear(C_CREAM);
            draw_app_header(api, "ARCH84 MicroPython loader", C_BLUE);
            if (set.why == 1)      api->draw_text(16, 70, "Arch84 is not in the Archive", C_RED, 1);
            else if (set.why == 2) api->draw_text(16, 60, "The parts are of another version", C_RED, 1);
            else if (set.why == 5) api->draw_text(16, 60, "A pack is missing", C_RED, 1);
            else if (set.why == 3) { api->draw_text(16, 60, "mpim not 4-aligned:", C_RED, 1);
                                 hex8(mpim, hb); api->draw_text(16, 76, hb, C_RED, 1); }
            else if (set.why)  { api->draw_text(16, 60, "mpim CRC mismatch", C_RED, 1);
                                 hex8(crc_calc, hb); api->draw_text(16, 76, hb, C_RED, 1);
                                 hex8(h->crc, hb);   api->draw_text(120, 76, hb, C_DGRAY, 1); }
            else {
                api->draw_text(16, 40, "mpim @", C_DARK, 1);
                hex8(mpim, hb);          api->draw_text(90, 40, hb, C_BLUE, 1);
                api->draw_text(16, 54, "fl/ram/rel", C_DARK, 1);
                hex8(h->flash_size, hb); api->draw_text(90, 54, hb, C_DGRAY, 1);
                hex8(h->ram_memsz, hb);  api->draw_text(160, 54, hb, C_DGRAY, 1);
                hex8(h->nreloc, hb);     api->draw_text(230, 54, hb, C_DGRAY, 1);
                api->draw_text(16, 68, "rambase", C_DARK, 1);
                hex8(ram_base, hb);      api->draw_text(90, 68, hb, C_DGRAY, 1);
                api->draw_text(16, 82, "heap lo/hi", C_DARK, 1);
                hex8(heap_lo_v, hb);     api->draw_text(90, 82, hb, C_DGRAY, 1);
                hex8(heap_hi_v, hb);     api->draw_text(160, 82, hb, C_DGRAY, 1);
                api->draw_text(16, 96, "sp", C_DARK, 1);
                hex8(sp_v, hb);          api->draw_text(90, 96, hb, C_DGRAY, 1);
                api->draw_text(180, 96, pack_ok ? "pack" : "no pack",
                               pack_ok ? C_BLUE : C_DGRAY, 1);
                if (pack_ok) { hex8(packs[1], hb); api->draw_text(215, 96, hb, C_DGRAY, 1); }
                hex8(lim, hb);           api->draw_text(16, 148, "stack limit", C_DARK, 1);
                                         api->draw_text(90, 148, hb, C_DGRAY, 1);
#ifdef PROBE
                { u32 ctl; __asm__ volatile("mrs %0, control" : "=r"(ctl));
                  hex8(ctl, hb); api->draw_text(160, 148, hb, C_DGRAY, 1);
                  hex8(api->ticks(), hb); api->draw_text(230, 148, hb, C_DGRAY, 1);
                  for (int i = 0; i < 12; i++) {
                      hex8(((volatile u32 *)0x40102000u)[i], hb);
                      api->draw_text(16 + 72 * (i & 3), 166 + 14 * (i >> 2), hb, C_BLUE, 1);
                  } }
#endif
                if (safe) api->draw_text(16, 116, "SAFE  ENTER = launch", C_BLUE, 1);
                else      api->draw_text(16, 116, "UNSAFE  will not launch", C_RED, 1);
                api->draw_text(16, 132, "CLEAR = exit", C_DGRAY, 1);
            }
            draw_app_footer(api, "ENTER LAUNCH   CLEAR EXIT");
            api->present();
        }
        unsigned int k = show || launched ? api->wait_key() : K_ENTER;
        if (k == K_CLEAR) break;
        if (k == K_ENTER && ok_crc && safe && !launched) {
            unsigned int flash_base = mpim;                       /* text XIPs here */
            unsigned char *ram = (unsigned char *)ram_base;       /* RAM seg base (resident heap_lo) */

            /* copy RAM init image (from mpix), zero bss */
            const unsigned char *src = (const unsigned char *)(mpix + h->raminit_off);
            for (u32 i = 0; i < h->ram_filesz; i++) ram[i] = src[i];
            for (u32 i = h->ram_filesz; i < h->ram_memsz; i++) ram[i] = 0;

            /* apply two-bias relocations (reloc offsets table lives in mpix) */
            const unsigned short *rel = (const unsigned short *)(mpix + h->reloc_off);
            for (u32 i = 0; i < h->nreloc; i++) {
                u32 off = rel[i];
                u32 *slot = (u32 *)(ram + off);
                u32 v = *slot;
                if (v >= h->b_vbase && v < h->ram_vbase) {      /* code B */
                    if (v - h->b_vbase >= h->b_size) bad++;
                    *slot = v - h->b_vbase + mpix + h->b_off;
                } else if (v < h->ram_vbase) {        /* flash pointer */
                    u32 nv = v - h->flash_vbase + flash_base;
                    if (nv < flash_base || nv >= flash_base + h->flash_size) bad++;
                    *slot = nv;
                } else {                              /* ram pointer */
                    u32 nv = v - h->ram_vbase + ram_base;
                    if (nv < ram_base || nv >= ram_base + h->ram_memsz) bad++;
                    *slot = nv;
                }
            }

            if (bad) {   /* relocation sanity failed: report, do NOT jump */
                hex8(bad, hb);
                api->draw_text(8, 6, "RELOC BAD", C_RED, 1);
                api->draw_text(110, 6, hb, C_RED, 2);
                api->present();
                launched = 1;   /* stop re-drawing; stay for CLEAR */
                continue;
            }

            void *got = (void *)(ram_base + (h->got_vaddr - h->ram_vbase));
            void *entry = (void *)(flash_base + ((h->entry & ~1u) - h->flash_vbase) + 1);
            ret = (unsigned int)launch(entry, got, api, (void *)heap_lo_v,
                                       (void *)heap_hi_v, (void *)pack_base);

            if (ret == 0x4D50B008u) return 1;
            if (ret == 0x4D50B007u) return 0;     /* a normal end; else its last lines stay on the screen */
            hex8(ret, hb);
            api->draw_text(8, 6, "mp ret", C_DARK, 1);
            api->draw_text(90, 6, hb, C_RED, 2);
            api->present();
            launched = 1;
        }
    }
    return 0;
}
