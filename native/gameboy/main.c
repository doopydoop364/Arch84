/* Game Boy games on the TI-84 Evo: a program for EVOKER 2. Games are files in the Archive (send.py), each in one piece, so they stay
 * where they lie. Saves are files, too: GB and six digits, made of the game's header.
 * Keys: arrows; 2ND is A, ALPHA is B, MODE is START, the X key is SELECT; CLEAR ends and saves; GRAPH shows how fast it runs. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "evo_api.h"
#include "evo_keys.h"
#include "evo_runtime.h"
#include "gb.h"

#define LEFT 40                         /* 240 x 216: three dots for two, three lines for two */
#define TOP 12
#define MOST 20                         /* games in the list */
#define TAG "A84GBSV1"

static const u16 colour[4] = { 0xE7DA, 0x8E0E, 0x334A, 0x08C4 };
static AppAPI *api;
static EvoKeys keys;

/* a file that is a game: its header has a sum */
static int is_game(const u8 *p, u32 n) {
    u8 s = 0;
    if (n < 0x8000 || n & (n - 1)) return 0;
    for (int i = 0x134; i < 0x14D; i++) s = s - p[i] - 1;
    return s == p[0x14D];
}

static void line(void *arg, int y, const uint8_t *d, const uint8_t *shade) {
    u32 *p = (u32 *)arg + (TOP + y * 3 / 2) * 160 + LEFT / 2;
    static u32 c[32];                   /* (the sprites' never change) */
    if (!y) for (int i = 4; i < 32; i++) c[i] = colour[shade[i]];
    for (int i = 0; i < 4; i++) c[i] = colour[shade[i]];
    for (int x = 0; x < 160; x += 4, p += 3) {          /* four dots are six: a b b, c d d */
        u32 k = c[d[x + 1]], m = c[d[x + 3]];
        u32 a = c[d[x]] | k << 16, b = k | c[d[x + 2]] << 16;
        m |= m << 16;
        p[0] = a; p[1] = b; p[2] = m;
        if (y & 1) { p[160] = a; p[161] = b; p[162] = m; }      /* two lines are three */
    }
}

static void say(const char *a, const char *b) {
    api->clear(0);
    api->draw_text_center(160, 90, a, 0xFFFF, 1);
    api->draw_text_center(160, 110, b, 0xFFFF, 1);
    api->draw_text_center(160, 200, "any key", 0x8410, 1);
    api->present();
    evo_keys_settle(api, &keys);
    api->wait_key();
}

/* ---- saves: the tag, the game's header (28 bytes), its RAM */
static void save_name(const u8 *rom, char *name) {
    u32 h = 2166136261u;
    for (int i = 0x134; i < 0x150; i++) h = (h ^ rom[i]) * 16777619u;
    sprintf(name, "GB%06X", (unsigned)(h >> 8));
}

static const u8 *saved(const u8 *rom, u32 n) {
    char name[9];
    u32 size;
    save_name(rom, name);
    const u8 *p = api->file_find(name, &size);
    return p && size == n + 36 && !memcmp(p, TAG, 8) && !memcmp(p + 8, rom + 0x134, 28) ? p + 36 : NULL;
}

static int has_battery(const u8 *rom) {
    switch (rom[0x147]) { case 3: case 6: case 9: case 0x0F: case 0x10: case 0x13: case 0x1B: case 0x1E: return 1; }
    return 0;
}

/* f: 36 bytes and then the RAM -> 0, or what file_write said */
static int save(const u8 *rom, u8 *f, u32 n) {
    char name[9];
    u32 size;
    const u8 *old = saved(rom, n);
    if (old && !memcmp(old, f + 36, n)) return 0;
    save_name(rom, name);
    if (!old && api->file_find(name, &size)) return -1;         /* somebody else's file */
    memcpy(f, TAG, 8);
    memcpy(f + 8, rom + 0x134, 28);
    int r = api->file_write(name, f, n + 36);
    return r ? r : (old = saved(rom, n)) && !memcmp(old, f + 36, n) ? 0 : -1;
}

/* ---- */
static void play(const u8 *rom, u32 size) {
    static const u8 pad[8] = { K_RIGHT, K_LEFT, K_UP, K_DOWN, K_2ND, K_ALPHA, K_XT, K_MODE };
    u32 n = gb_ram(rom);
    gb *g = malloc(sizeof(gb));
    u8 *f = calloc(1, 36 + n);
    if (!g || !f) { say("Not enough memory", "for this game"); free(f); free(g); return; }
    const u8 *old = n && has_battery(rom) ? saved(rom, n) : NULL;
    if (old) memcpy(f + 36, old, n);
    if (gb_start(g, rom, size, f + 36)) { say("This game needs a cartridge", "that is not in here"); free(f); free(g); return; }
    api->clear(0);
    evo_keys_settle(api, &keys);
    u32 t0 = api->ticks(), pictures = 0, left_out = 0;
    u32 since = t0, all = 0, drawn = 0, busy = 0, speed = 0;          /* GRAPH: how fast it runs */
    for (;;) {
        evo_keys_scan(api, &keys);
        if (keys.quit || evo_key_pressed(&keys, K_CLEAR)) break;
        if (evo_key_pressed(&keys, K_F5)) { speed = !speed; api->fill_rect(0, 0, 320, TOP, 0); }
        g->keys = 0;
        for (int i = 0; i < 8; i++) if (evo_key_held(&keys, pad[i])) g->keys |= 1 << i;
        /* 59.73 pictures a second: 16.743 ms each. Late: this one is not drawn, but at least every fifth is */
        u32 began = api->ticks(), now = began - t0, due = pictures * 16743u / 1000;
        int late = (s32)(now - due) > 17 && left_out < 4;
        gb_frame(g, late ? NULL : line, (void *)api->fb);
        if (late) left_out++; else { left_out = 0; api->present(); }
        if (g->bad) { say("The game has stopped:", "an instruction that does not exist"); break; }
        pictures++; all++; drawn += !late;
        now = api->ticks(); busy += now - began;
        if (now - since >= 1000) {
            if (speed) {
                char text[40];
                sprintf(text, "%u/s, drawn %u, busy %u%%", (unsigned)(all * 1000 / (now - since)), (unsigned)(drawn * 1000 / (now - since)), (unsigned)(busy * 100 / (now - since)));
                api->fill_rect(0, 0, 320, TOP, 0);
                api->draw_text(LEFT, 3, text, 0x8410, 1);
            }
            since = now; all = drawn = busy = 0;
        }
        now = api->ticks() - t0; due = pictures * 16743u / 1000;
        if ((s32)(due - now) > 0) api->delay_ms(due - now);
        if (pictures >= 60000 || (s32)(now - due) > 300) { t0 = api->ticks(); pictures = 0; }      /* (far behind: not made up for) */
    }
    int r = n && has_battery(rom) ? save(rom, f, n) : 0;
    if (r) say("NOT SAVED:", r == -2 ? "the Archive is full" : "the Archive did not take it");
    free(f);
    free(g);
}

int main(void) {
    static struct { char name[9]; const u8 *rom; u32 size; } game[MOST];
    api = evo_api();
    int count = 0, at = 0;
    u32 cursor = 0, size;
    char name[9];
    for (const u8 *p; count < MOST && (p = api->file_next(&cursor, name, &size)) != NULL; )
        if (is_game(p, size)) {
            int i = count++;
            for (; i && strcmp(game[i - 1].name, name) > 0; i--) game[i] = game[i - 1];
            strcpy(game[i].name, name); game[i].rom = p; game[i].size = size;
        }
    if (!count) { say("No Game Boy games here", "native/gameboy/send.py sends them"); return 1; }
    if (count == 1) { play(game[0].rom, game[0].size); return 0; }
    for (;;) {
        api->clear(0);
        api->draw_text(16, 8, "GAME BOY", 0xE7DA, 2);
        for (int i = 0; i < count; i++) {
            int x = 16 + i / 10 * 150, y = 40 + i % 10 * 17;
            if (i == at) api->fill_rect(x - 4, y - 3, 140, 16, 0x334A);
            api->draw_text(x, y, game[i].name, 0xFFFF, 1);
        }
        api->draw_text(16, 208, "ENTER plays, CLEAR ends and saves", 0x8410, 1);
        api->draw_text(16, 222, "2ND A, ALPHA B, MODE start, X select", 0x8410, 1);
        api->present();
        evo_keys_settle(api, &keys);
        int k = api->wait_key();
        if (k == K_CLEAR) return 0;
        if (k == K_UP) at = (at + count - 1) % count;
        if (k == K_DOWN) at = (at + 1) % count;
        if (k == K_ENTER) {
            play(game[at].rom, game[at].size);
            if (keys.quit) return 0;
        }
    }
}
