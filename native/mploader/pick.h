/* Which set of parts to start. An update (A84SF) writes the new version beside the one that runs: MPIM, MPIX, MPIP.. and
 * MQIM, MQIX, MQIP... The ?X part is written last and says when it was built and how many packs belong to it. The newest
 * whole set is taken, the other one if something is wrong with that. Test: native/mpflash/tools/test_pick.py */
typedef struct {
    u32 magic, flash_vbase, flash_size, crc;
    u32 ram_vbase, ram_filesz, ram_memsz, got_vaddr;
    u32 entry, nreloc, raminit_off, reloc_off;
    u32 b_vbase, b_size, b_off, b_crc;
    u32 built, npacks, r0, r1;
} mp2_hdr_t;            /* must match tools/mk_mpimage2.py */
#define MP2_MAGIC 0x3458504Du   /* 'MPX4' */
#define MAX_PACKS 10

typedef struct {
    u32 mpim, crc;
    const mp2_hdr_t *h;
    u32 packs[2 + MAX_PACKS];   /* for the interpreter: 'APKL', count, addresses */
    int why;                    /* 0: whole, 1: not there, 2: another format, 3: not aligned, 4: damaged, 5: a pack is missing */
} set_t;

/* the address of a part (all have four letters), 0: none. Letters: 0xE800 + (0 = A) */
static u32 part_at(int set, int letter) {
    unsigned char n[8] = {0x0C, 0xE8, (unsigned char)(0x0F + set), 0xE8, 0x08, 0xE8, (unsigned char)letter, 0xE8};
    u32 info[16];
    int h = ((int (*)(u32, const void *, u32))0x15B42Du)(0x11u, n, 8u);
    if (!h) return 0;
    for (int i = 0; i < 16; i++) info[i] = 0;
    ((int (*)(int, void *))0x103D3Du)(h, info);
    u32 a = info[9] + info[7];
    return a >= 0x00100000u && a < 0x01000000u ? a : 0;
}

/* zlib's CRC32 */
static u32 crc32_ieee(const unsigned char *p, u32 n) {
    u32 c = 0xFFFFFFFFu;
    for (u32 i = 0; i < n; i++) {
        c ^= p[i];
        for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
    }
    return c ^ 0xFFFFFFFFu;
}

static void look(set_t *s, int set) {
    s->mpim = part_at(set, 0x0C);
    s->h = (const mp2_hdr_t *)part_at(set, 0x17);
    s->crc = 0;
    s->packs[0] = 0x4C4B5041u; s->packs[1] = 0;
    if (!s->mpim || !s->h) { s->why = 1; return; }
    if (((u32)s->h & 3u) || s->h->magic != MP2_MAGIC || !s->h->flash_size) { s->why = 2; return; }
    s->why = s->mpim & 3u ? 3 : 0;
}

static void check(set_t *s, int set) {
    const mp2_hdr_t *h = s->h;
    if (s->why) return;
    s->crc = crc32_ieee((const unsigned char *)s->mpim, h->flash_size);
    if (s->crc != h->crc || crc32_ieee((const unsigned char *)h + h->b_off, h->b_size) != h->b_crc) { s->why = 4; return; }
    for (u32 i = 0; i < h->npacks && i < MAX_PACKS; i++) {
        u32 a = part_at(set, 0x0F + i);
        if (!a || (a & 3u) || *(const u32 *)a != 0x314B5041u) { s->why = 5; return; }      /* 'APK1' */
        s->packs[2 + i] = a;
        s->packs[1]++;
    }
}

static void pick(set_t *s) {
    set_t b;
    look(s, 0);
    look(&b, 1);
    int second = !b.why && (s->why || b.h->built > s->h->built);
    if (second) { check(&b, 1); if (!b.why) { *s = b; return; } }
    check(s, 0);
    if (s->why && !b.why && !second) { check(&b, 1); if (!b.why) *s = b; }
}
