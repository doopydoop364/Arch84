/* Free the space of old records in the Archive, when it is getting full. Only from the loader: this moves mpim and the
 * packs, so nothing may run from them, and their addresses must be looked up afterwards. The work is the OS's own
 * collection (it does the same when a file is sent and there is no room). OS 7.1.0.4421; does nothing on any other.
 * If the power goes meanwhile, nearly everything in the Archive is lost, so it asks. Test: native/mpflash/tools/test_clean.py */
#define AR_U32(a) (*(volatile u32 *)(a))
#define AR_FREE    ((u32 (*)(void))0x103BB1u)
#define AR_COLLECT ((void (*)(void))0x103A1Du)

/* Records lie from the end downwards: 44 bytes of header, below them name and contents. Second word 0xFF: in use. */
static u32 ar_dead(void) {
    u32 lo = AR_U32(0x20014898u), p = lo + AR_U32(0x200136E0u) - 44, dead = 0;
    while (p >= lo && !(p & 3) && AR_U32(p) == 0x23455432u) {
        u32 n = (AR_U32(p + 16) + 47) & ~3u;
        if (AR_U32(p + 4) != 0xFFu) dead += n;
        if (n > p - lo) break;
        p -= n;
    }
    return dead;
}

/* Files were encrypted (cryptsetup; arch84_store.c: such a record begins with "A9"), and readable copies from before are still there,
 * deleted but not erased? Once the space was freed there are none, so this needs no mark that somebody has to take away again. */
static int ar_readable(void) {
    u32 lo = AR_U32(0x20014898u), p = lo + AR_U32(0x200136E0u) - 44, dead = 0, live = 0;
    while (p >= lo && !(p & 3) && AR_U32(p) == 0x23455432u) {
        u32 len = AR_U32(p + 16), n = (len + 47) & ~3u;
        if (n > p - lo) break;
        if (len >= 16) {
            u32 what = AR_U32(p - ((len + 3) & ~3u) + 8) & 0xFFFFu;
            if (AR_U32(p + 4) != 0xFFu) dead |= what == 0x3841u;
            else live |= what == 0x3941u;
        }
        p -= n;
    }
    return dead && live;
}

/* Enough in the battery to clean without asking? The OS's own numbers (arch84_gfx.c, t_bar): 0 full, 2 about 60 %, 4 about 20 %, 7 empty; and
 * whether the cable gives power, which somebody can pull. */
static int ar_power(void) { return (AR_U32(0x20013600u) & 7u) <= (AR_U32(0x20014858u) & 1u ? 4u : 2u); }

/* Little is left, and it is worth it: erasing wears flash out, so not at every start. */
#ifndef CLEAN_BELOW
#define CLEAN_BELOW 0xC0000u      /* room for an update, which took 660 KB in December 2026 (A84SF.room) */
#endif
static int ar_full(void) {              /* 2: not full, but ar_readable */
    if (AR_U32(0x380000u) != 0x96F3B83Du || AR_U32(0x380014u) != 0x107u || AR_U32(0x380018u) != 0x1145u ||
        !AR_U32(0x20014898u)) return 0;
    u32 left = AR_FREE();
    return left < CLEAN_BELOW && ar_dead() > left / 4 + 4096 ? 1 : ar_readable() * 2;
}
