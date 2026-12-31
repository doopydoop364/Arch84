/* arch84_ar.h: the Archive of the OS, as arch84_store.c and arch84_keys.c use it (read the two rules at the top of arch84_store.c first) */
#include <stdint.h>
#ifndef AR_TEST
#define U32(a) (*(volatile uint32_t *)(a))
#endif
#define CLS 0x11u               /* the class of mpim, mpix and the packs */
#define SPARE 4096u             /* leave this much of the Archive alone */

#ifdef AR_TEST                  /* test_keys.py has an Archive of its own */
#include AR_TEST
#else
/* OS 7.1.0.4421 (rEVOluTIon evoker/tools/profiles.py; both languages have the same addresses) */
#define FW(a) ((a) | 1u)
#define ar_lookup ((uint32_t (*)(uint32_t, const void *, uint32_t))FW(0x15B42Cu))
#define ar_describe ((void (*)(uint32_t, uint32_t *))FW(0x103D3Cu))
#define ar_retire ((int (*)(uint32_t, const void *, uint32_t, int collect))FW(0x103F98u))
#define ar_create ((int (*)(uint32_t, const void *, uint32_t, uint32_t len, uint32_t inner, int collect, void *))FW(0x1039B0u))
#define ar_write ((int (*)(uint32_t, const void *, uint32_t, uint32_t off, const void *, uint32_t))FW(0x10405Cu))
#define ar_free ((uint32_t (*)(void))FW(0x103BB0u))        /* bytes left without collecting */
#define ar_base U32(0x20014898u)
#define ar_size U32(0x200136E0u)
#endif
