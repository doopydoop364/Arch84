/* A Game Boy (DMG, 1989) without sound. Our own code; no games, no boot ROM. */
#ifndef GB_H
#define GB_H
#include <stdint.h>

typedef union { uint16_t w; struct { uint8_t l, h; } b; } pair;     /* (little endian, as the calculator and the PC) */

typedef struct gb {
    uint8_t f, a;
    pair bc, de, hl;
    uint16_t sp, pc;
    uint8_t ime, ei, halted, bad;       /* ei: interrupts are on after the next instruction */
    uint32_t now, stop;                 /* in machine cycles: 1,048,576 a second, 114 a line, 17,556 a picture */
    const uint8_t *rd[16];              /* where each 4 KB of the addresses begin, minus the address; NULL: by hand */
    uint8_t *wr[16];
    uint32_t line_at, div_at, tima_at;  /* when the line, DIV and TIMA began */
    uint8_t ly, wline, wdone, keys;     /* keys: a bit for each that is down: right left up down A B select start */
    const uint8_t *rom;
    uint32_t rom_size, ram_size;
    uint8_t *ram;                       /* of the cartridge */
    uint8_t mbc, ram_on, mode, bank_hi, dirty;
    uint16_t bank;
    uint8_t vram[0x2000], wram[0x2000], oam[0xA0], io[0x80], hram[0x80];     /* hram[0x7F]: IE */
    uint8_t line[160];                  /* the picture's last line: 0 to 3 */
} gb;

/* 0: ready. ram: as much as gb_ram() says. Not 0: a cartridge of a kind that is not in here */
int gb_start(gb *g, const uint8_t *rom, uint32_t size, uint8_t *ram);
uint32_t gb_ram(const uint8_t *rom);
/* one picture; line() gets each of the 144 lines, or NULL: this one is not drawn */
void gb_frame(gb *g, void (*line)(void *, int y, const uint8_t *dots), void *arg);
#endif
