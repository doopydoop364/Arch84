/* arch84_front.c: which program has the screen and the keys, when several are open (A84E2: the app switcher).
 *
 * Each open prompt is a job (arch84_job.c), the first one is the main stack. Only the one in front runs; the others stand still in
 * time.front() until it is their turn. 2ND, then MODE opens the cards: that is seen whenever somebody looks at the keys, but done only
 * where a job may lose its turn anyway (it waits for a key, or sleeps). So nothing is ever left in the middle of a save. */
#include <string.h>
#include "py/runtime.h"
#include "py/gc.h"

#define KEY_2ND 21
#define KEY_MODE 22
#define HOOK MP_STATE_VM(arch84_job_stack)[ARCH84_JOBS + 1]
#define W 320
#define ROWS 8                          /* in one piece of a picture */
#define PX (W * ROWS)

void *arch84_api(void);
bool arch84_powered(void);              /* arch84_gfx.c: 2ND + ON was pressed */
int arch84_slot(void);                  /* arch84_job.c */
bool arch84_slot_used(int);
void arch84_wait(bool);
void arch84_check_keys(const void *);
mp_obj_t arch84_lz(mp_obj_t), arch84_unlz(size_t, const mp_obj_t *);

static uint8_t front, want, open, second;
static uint8_t from[ARCH84_JOBS + 1];   /* who was in front before each */
int arch84_front_slot(void) { return front; }

/* a key that somebody read: 0 if it is not for them */
unsigned arch84_front_key(unsigned k) {
    if (!k || open || !HOOK || arch84_slot() != front) return k;
    if (k == KEY_MODE && second) { second = 0; want = 1; return 0; }
    second = k == KEY_2ND && !second;
    return k;
}

static void park(void) {
    while (arch84_slot() != front && !arch84_powered()) {
        arch84_wait(false);
        arch84_check_keys(NULL);
    }
}

/* the one that runs may be left here. -> the key for it: 32 (which nobody uses) after the cards, so that it draws its "2ND" anew */
unsigned arch84_front_turn(bool key) {
    if (key) park();                    /* (never two that wait for keys) */
    if (!want || open || arch84_slot() != front) return 0;
    want = 0;
    open = 1;
    nlr_buf_t nlr;
    if (nlr_push(&nlr) == 0) {
        mp_call_function_0(MP_OBJ_FROM_PTR(HOOK));
        nlr_pop();
        open = 0;
    } else {
        if (arch84_slot() == front) open = 0;       /* (else: ended from the cards that are open now) */
        nlr_jump(nlr.ret_val);
    }
    return 32;
}

/* A job has ended. If it was in front: back to the one it was opened from. (Its number can be somebody else's soon, so nobody may keep it) */
void arch84_front_ended(int slot) {
    int to = from[slot] == slot ? 0 : from[slot];
    from[slot] = 0;
    for (int i = 1; i <= ARCH84_JOBS; i++) if (from[i] == slot) from[i] = to == i ? 0 : to;
    if (slot == front) { front = to; open = 0; }
}

/* time.front(): who is in front. time.front(n): n is now, and this one waits until it is again (or 2ND + ON). time.front(-1): this one is, at once. */
static mp_obj_t f_front(size_t n, const mp_obj_t *a) {
    if (n) {
        int to = mp_obj_get_int(a[0]);
        if (to < 0) to = arch84_slot();
        if (to > ARCH84_JOBS || !arch84_slot_used(to)) mp_raise_ValueError(NULL);
        if (to != front) from[to] = front;
        front = to;
        second = want = open = 0;
        park();
    }
    return MP_OBJ_NEW_SMALL_INT(front);
}
MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(arch84_front_o, 0, 1, f_front);

/* time.cards(f): f() is called for 2ND MODE */
static mp_obj_t f_cards(mp_obj_t f) { HOOK = f == mp_const_none ? NULL : MP_OBJ_TO_PTR(f); return mp_const_none; }
MP_DEFINE_CONST_FUN_OBJ_1(arch84_cards_o, f_cards);

/* time.screen() -> a copy of the screen, 30 pieces: [bits for a pixel | colours - 1 | the colours | pixels] packed (arch84_lz.c);
 * more than 16 colours in a piece: [16 | 0 | pixels]. time.screen(copy) shows it again. */
uint16_t arch84_top(uint16_t c);        /* arch84_gfx.c */
static mp_obj_t f_screen(size_t n, const mp_obj_t *a) {
    uint32_t *api = arch84_api();
    volatile uint16_t *fb = (volatile uint16_t *)api[0];
    size_t len = 0;
    mp_obj_t l = mp_const_none, *it = NULL;
    if (n) {
        mp_obj_get_array(a[0], &len, &it);
        if (len != 240 / ROWS) mp_raise_ValueError(NULL);
    } else l = mp_obj_new_list(0, NULL);
    uint8_t *b = m_new(uint8_t, 2 + PX * 2);
    for (int s = 0; s < 240 / ROWS; s++, fb += PX) {
        uint16_t col[16];
        if (n) {
            mp_buffer_info_t c;
            mp_get_buffer_raise(it[s], &c, MP_BUFFER_READ);
            const uint8_t *in = c.buf;
            uint32_t size = in[0] | in[1] << 8;         /* (unpacked) */
            if (size > 2 + PX * 2) mp_raise_ValueError(NULL);
            mp_obj_t out = mp_obj_new_bytearray_by_ref(2 + PX * 2, b);
            mp_obj_t v[6] = { it[s], MP_OBJ_NEW_SMALL_INT(2), MP_OBJ_NEW_SMALL_INT(c.len), out, MP_OBJ_NEW_SMALL_INT(0), MP_OBJ_NEW_SMALL_INT(size) };
            arch84_unlz(6, v);
            int bits = b[0], k = b[1];
            if (bits == 16) for (int i = 0; i < PX; i++) fb[i] = b[2 + 2 * i] | b[3 + 2 * i] << 8;
            else {
            memcpy(col, b + 2, 2 * (k + 1));
            const uint8_t *p = b + 2 + 2 * (k + 1);
            for (int i = 0; i < PX; i++) fb[i] = col[p[i * bits >> 3] >> (i * bits & 7) & ((1 << bits) - 1)];
            }
            if (s * ROWS < 30) for (int i = 0; i < PX && s * ROWS + i / 320 < 30; i++) fb[i] = arch84_top(fb[i]);      /* (Python can have changed the copy) */
            continue;
        }
        int k = 0;
        for (int i = 0, last = 0; i < PX && k <= 16; i++) {
            uint16_t c = fb[i];
            if (k && col[last] == c) continue;
            for (last = 0; last < k && col[last] != c; last++) { }
            if (last == k) { if (k < 16) col[k] = c; k++; }
        }
        size_t size;
        if (k > 16) {
            b[0] = 16; b[1] = 0;
            for (int i = 0; i < PX; i++) { b[2 + 2 * i] = fb[i]; b[3 + 2 * i] = fb[i] >> 8; }
            size = 2 + PX * 2;
        } else {
            int bits = k > 4 ? 4 : k > 2 ? 2 : 1;
            b[0] = bits; b[1] = k - 1;
            memcpy(b + 2, col, 2 * k);
            uint8_t *p = b + 2 + 2 * k;
            size = 2 + 2 * k + PX * bits / 8;
            memset(p, 0, PX * bits / 8);
            for (int i = 0, last = 0; i < PX; i++) {
                uint16_t c = fb[i];
                if (col[last] != c) for (last = 0; col[last] != c; last++) { }
                p[i * bits >> 3] |= last << (i * bits & 7);
            }
        }
        mp_buffer_info_t z;
        mp_get_buffer_raise(arch84_lz(mp_obj_new_bytearray_by_ref(size, b)), &z, MP_BUFFER_READ);
        vstr_t t;
        vstr_init_len(&t, z.len + 2);
        t.buf[0] = size; t.buf[1] = size >> 8;
        memcpy(t.buf + 2, z.buf, z.len);
        mp_obj_list_append(l, mp_obj_new_str_from_vstr(&mp_type_bytes, &t));
    }
    m_del(uint8_t, b, 2 + PX * 2);
    if (n) ((void (*)(void))api[13])();                 /* present */
    return l;
}
MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(arch84_screen_o, 0, 1, f_screen);
