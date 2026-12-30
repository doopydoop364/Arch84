/* web.c: Arch84 in a browser. In place of EVOKER, TI's OS and the chip there are the functions below; what they cannot do themselves they ask of
 * worker.js (the host_ functions). Everything else is the code of the calculator: MicroPython, port/arch84_gfx.c, the packs with the modules.
 *
 * Not here: jobs in the background (they switch stacks, which WebAssembly has no way to do), other EVOKER programs, updates of itself. */
#include <string.h>
#include "py/runtime.h"
#include "py/objlist.h"
#include "py/gc.h"
#include "py/lexer.h"
#include "py/mperrno.h"
#include "py/stackctrl.h"

#define HOST(name) __attribute__((import_module("env"), import_name(#name)))
HOST(host_key) uint32_t host_key(int wait);             /* the next scancode; 0: none */
HOST(host_down) int host_down(uint32_t scancode);
HOST(host_rows) void host_rows(uint32_t from, uint32_t rows);
HOST(host_ms) uint32_t host_ms(void);
HOST(host_clock) uint32_t host_clock(void);           /* seconds, as on the wall */
HOST(host_sleep) void host_sleep(uint32_t ms);
HOST(host_random) void host_random(void *to, uint32_t n);
HOST(host_list) void host_list(const char *name, uint32_t len, const void *data, uint32_t n);     /* keep this list; n 0: forget it */
HOST(host_net) uint32_t host_net(void *to, uint32_t room);              /* the next frame from the network (net.js); 0: none */
HOST(host_log) void host_log(const char *s, uint32_t n);
HOST(host_die) _Noreturn void host_die(void);

/* ---- EVOKER's table of functions, by their places in it (byte offset / 4) */
#define W 320
#define H 240
static uint16_t fb[W * H];
static void rows(uint32_t from, uint32_t n) { host_rows(from, n); }
static void all(void) { host_rows(0, H); }
static void clear(uint16_t c) { for (int i = 0; i < W * H; i++) fb[i] = c; }
static uint16_t wait_key(void) { return host_key(1); }
static uint16_t poll_key(void) { return host_key(0); }
static int down(uint16_t k) { return host_down(k); }
static const void *api[33] = { [0] = fb, [1] = clear, [6] = wait_key, [7] = poll_key, [8] = host_sleep, [13] = all, [14] = host_ms, [15] = host_sleep,
                               [26] = (void *)4, [31] = rows, [32] = down };
__attribute__((export_name("screen"))) void *screen(void) { return fb; }

void arch84_web_random(void *to, uint32_t n) { host_random(to, n); }

/* The calculator's clock begins at 0 with each restart, and time.mark() tells if it did. This one never stops: the mark is a list that is
 * kept like the files, so a date that was set once stays right. */
static double *keep(const char *name, double v);
static double *kept(const char *name);
uint32_t arch84_web_clock(void) { return host_clock(); }
int arch84_web_mark(int v) {
    double *d = v < 0 ? kept("mark") : keep("mark", v);
    return d ? (int)*d : -1;
}

/* ---- SHA-256 (the calculator's chip does it) */
static uint32_t rot(uint32_t x, int n) { return x >> n | x << (32 - n); }
__attribute__((export_name("sha"))) void arch84_web_sha(const void *p, uint32_t n, uint8_t *to) {
    static const uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2 };
    static const uint32_t first[8] = {
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
    uint32_t h[8], w[64];
    uint8_t b[64];
    memcpy(h, first, 32);
    const uint8_t *s = p;
    for (uint32_t at = 0, end = (n + 72) / 64 * 64; at < end; at += 64) {
        for (uint32_t i = 0; i < 64; i++) {
            uint32_t j = at + i;
            b[i] = j < n ? s[j] : j == n ? 0x80 : j >= end - 4 ? n * 8 >> 8 * (end - 1 - j) : 0;
        }
        for (int i = 0; i < 16; i++) w[i] = b[4 * i] << 24 | b[4 * i + 1] << 16 | b[4 * i + 2] << 8 | b[4 * i + 3];
        for (int i = 16; i < 64; i++)
            w[i] = w[i - 16] + w[i - 7] + (rot(w[i - 15], 7) ^ rot(w[i - 15], 18) ^ w[i - 15] >> 3) + (rot(w[i - 2], 17) ^ rot(w[i - 2], 19) ^ w[i - 2] >> 10);
        uint32_t v[8];
        memcpy(v, h, 32);
        for (int i = 0; i < 64; i++) {
            uint32_t t = v[7] + (rot(v[4], 6) ^ rot(v[4], 11) ^ rot(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + k[i] + w[i];
            uint32_t u = (rot(v[0], 2) ^ rot(v[0], 13) ^ rot(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
            memmove(v + 1, v, 28);
            v[4] += t;
            v[0] = t + u;
        }
        for (int i = 0; i < 8; i++) h[i] += v[i];
    }
    for (int i = 0; i < 32; i++) to[i] = h[i >> 2] >> (24 - 8 * (i & 3));
}

/* ---- the saved files: lists of up to 100 numbers, as arch84_store.c keeps them in the Archive. Here a table, and the page keeps a copy */
#define LISTS 4096
#define ROOM (3000 * 1024)              /* as much as the calculator's Archive */
typedef struct { char name[8]; uint32_t n; double v[100]; } list_t;
static list_t *lists[LISTS];
static uint32_t used;

static list_t **slot(const char *name) {
    uint32_t h = 0;
    for (const char *s = name; *s; s++) h = h * 31 + *s;
    for (uint32_t i = h % LISTS, k = 0; k < LISTS; k++, i = (i + 1) % LISTS)
        if (!lists[i] || !strcmp(lists[i]->name, name)) return &lists[i];
    return NULL;
}

static list_t pool[LISTS];              /* (one that is deleted keeps its place, with n = 0) */
static uint32_t pooled;
static list_t *put(const char *name, uint32_t n) {
    list_t **s = slot(name);
    if (!s || (!*s && pooled == LISTS * 3 / 4)) return NULL;
    if (!*s) { *s = &pool[pooled++]; strcpy((*s)->name, name); }
    used += 5 * n + (n ? 60 : 0) - 5 * (*s)->n - ((*s)->n ? 60 : 0);
    (*s)->n = n;
    return *s;
}
static double *keep(const char *name, double v) {
    list_t *l = put(name, 1);
    if (!l) return NULL;
    l->v[0] = v;
    host_list(name, strlen(name), l->v, 1);
    return l->v;
}
static double *kept(const char *name) {
    list_t **p = slot(name);
    return p && *p && (*p)->n ? (*p)->v : NULL;
}
/* from the page, before start(): its copy of a list. The name goes to give(0), then the numbers to what give(n) returns */
static char given[8];
__attribute__((export_name("give"))) void *give(uint32_t n) { return n ? (void *)put(given, n)->v : (void *)given; }

static void name_of(mp_obj_t o, char *to) {
    size_t n;
    const char *s = mp_obj_str_get_data(o, &n);
    if (!n || n > 7) mp_raise_ValueError(NULL);
    memcpy(to, s, n);
    to[n] = 0;
}

mp_obj_t arch84_store_list(mp_obj_t name, mp_obj_t list) {
    char s[8];
    size_t n;
    mp_obj_t *it;
    double v[100];
    name_of(name, s);
    mp_obj_get_array(list, &n, &it);
    if (!n || n > 100) mp_raise_ValueError(NULL);
    for (size_t i = 0; i < n; i++) {
        v[i] = mp_obj_get_float(it[i]);
        if (!(v[i] >= 0 && v[i] < 1099511627776.0) || (double)(uint64_t)v[i] + 0.5 != v[i]) mp_raise_ValueError(NULL);
    }
    list_t *l = used + 5 * n + 60 > ROOM ? NULL : put(s, n);
    if (!l) mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("archive full"));
    memcpy(l->v, v, 8 * n);
    host_list(l->name, strlen(l->name), l->v, n);
    return mp_const_none;
}

mp_obj_t arch84_recall_list(mp_obj_t name) {
    char s[8];
    name_of(name, s);
    list_t **p = slot(s);
    if (!p || !*p || !(*p)->n) mp_raise_ValueError(NULL);
    mp_obj_list_t *l = MP_OBJ_TO_PTR(mp_obj_new_list((*p)->n, NULL));
    for (uint32_t i = 0; i < (*p)->n; i++) l->items[i] = MP_OBJ_NEW_SMALL_INT(0);
    for (uint32_t i = 0; i < (*p)->n; i++) l->items[i] = mp_obj_new_float((*p)->v[i]);
    return MP_OBJ_FROM_PTR(l);
}

mp_obj_t arch84_del_list(mp_obj_t name) {
    char s[8];
    name_of(name, s);
    list_t **p = slot(s);
    if (p && *p && (*p)->n) {
        put(s, 0);
        host_list(s, strlen(s), NULL, 0);
    }
    return mp_const_none;
}

mp_obj_t arch84_archive_free(void) { return mp_obj_new_int_from_uint(ROOM - used); }

/* ---- what a browser does not have */
mp_obj_t arch84_part(size_t n, const mp_obj_t *a) { (void)n; (void)a; return mp_const_none; }
const uint32_t *arch84_beside(const uint32_t *pack, char letter) { (void)pack; (void)letter; return NULL; }
mp_obj_t arch84_usb_frame(mp_obj_t o) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(o, &b, MP_BUFFER_WRITE);
    return MP_OBJ_NEW_SMALL_INT(host_net(b.buf, b.len));
}
bool arch84_usb_new(void) { return false; }
mp_obj_t arch84_apps(size_t n, const mp_obj_t *a) { (void)a; return n ? mp_const_none : mp_obj_new_list(0, NULL); }
int arch84_slot(void) { return 0; }
bool arch84_slot_used(int i) { return !i; }
bool arch84_job(void) { return false; }
void arch84_wait(bool busy) { (void)busy; mp_handle_pending(true); }
mp_obj_t arch84_job_start(size_t n, const mp_obj_t *a) { (void)n; (void)a; return MP_OBJ_NEW_SMALL_INT(0); }     /* "as many as can be" */

/* ---- Python */
void arch84_gfx_init(void *);
bool arch84_set_packs(const uint32_t *);
unsigned arch84_loops;
int arch84_again;
static nlr_buf_t *way_out;

void arch84_console_clear(void) { clear(0); all(); }
void mp_hal_stdout_tx_strn(const char *s, size_t n) { host_log(s, n); }
int arch84_readline(vstr_t *line, const char *prompt) { (void)line; (void)prompt; return 4; }

void arch84_way_out(void) {
    if (!way_out) return;
    MP_STATE_THREAD(nlr_top) = way_out;
    way_out = NULL;
    nlr_jump(MP_OBJ_TO_PTR(mp_const_none));
}
static void collect(void);
static uint32_t stress;
extern unsigned arch84_loops;
__attribute__((export_name("stress"))) void stress_on(void) { stress = 1; }
void arch84_check_keys(const void *ip) {
    if (ip) collect();
    uint32_t t = host_ms();
    while (way_out && host_down(15) && host_down(54)) {
        if (host_ms() - t > 1000) arch84_way_out();
        host_sleep(10);
    }
}

/* WebAssembly keeps local variables where nobody can look, so the collection would miss what is only there. Two things against that:
 * no variable of C is moved out of memory ("plain" in build.sh), then variables with a name are on a stack in memory, which is looked through from here
 * to where start() began. And what has no name, as a() while b() runs in f(a(), b()), is why MicroPython may not collect whenever it needs
 * room: it does so only between two steps of a program, when a lot has come together. There is plenty of memory here.
 * test.mjs --stress does it all the time, and spoils what is free: then it would be seen if something was missed. */
static char *top;
void gc_collect(void) { }               /* (gc.collect() has nothing to do here) */
static __attribute__((noinline)) void collect(void) {
    MP_STATE_MEM(gc_auto_collect_enabled) = 0;
    if (!stress && MP_STATE_MEM(gc_alloc_amount) < MP_STATE_MEM(gc_alloc_table_byte_len)) return;      /* (a quarter of all) */
    void *here = &here;
    gc_collect_start();
    gc_collect_root((void **)&here, (top - (char *)&here) / 4);
    gc_collect_end();
    if (stress) {
        arch84_loops = 512 - 16;        /* (again after 16 loops and jumps) */
        for (uint32_t i = 0; i < MP_STATE_MEM(gc_alloc_table_byte_len) * 4; i++)
            if (!(MP_STATE_MEM(gc_alloc_table_start)[i / 4] >> 2 * (i & 3) & 3)) memset(MP_STATE_MEM(gc_pool_start) + i * MICROPY_BYTES_PER_GC_BLOCK, 0xA5, MICROPY_BYTES_PER_GC_BLOCK);
    }
}

/* the packs: 'APKL', how many, where. The page writes them to pack(n, size) */
static uint32_t packs[12] = { 0x4C4B5041 };
extern uint8_t __heap_base;
static uint8_t *free_at = &__heap_base;
static void *more(uint32_t n) {
    uint8_t *p = free_at;
    free_at += (n + 15) & ~15u;
    while ((uint32_t)free_at > __builtin_wasm_memory_size(0) * 65536u) if (__builtin_wasm_memory_grow(0, 16) == (size_t)-1) host_die();
    return p;
}
__attribute__((export_name("pack"))) void *pack(uint32_t i, uint32_t size) {
    packs[1] = i + 1;
    return (void *)(packs[2 + i] = (uint32_t)more(size));
}

/* -> 0: it has ended; 1: start again (reboot); 2: an exception, 3: wrong packs */
__attribute__((export_name("start"))) int start(uint32_t heap) {
    void *here = &here;
    int status = 0;
    top = (char *)&here + 256;
    arch84_gfx_init(api);
    if (!arch84_set_packs(packs)) return 3;
    uint8_t *h = more(heap);
    gc_init(h, h + heap);
    MP_STATE_MEM(gc_auto_collect_enabled) = 0;
    mp_stack_ctrl_init();
    mp_stack_set_limit(WEB_STACK);
    mp_init();
    mp_obj_list_init(MP_OBJ_TO_PTR(mp_sys_path), 0);
    mp_obj_list_append(mp_sys_path, MP_OBJ_NEW_QSTR(MP_QSTR_));
    mp_obj_list_init(MP_OBJ_TO_PTR(mp_sys_argv), 0);
    nlr_buf_t nlr;
    if (nlr_push(&nlr) == 0) {
        way_out = &nlr;
        mp_import_name(qstr_from_str("ARCH84"), mp_const_none, MP_OBJ_NEW_SMALL_INT(0));
        nlr_pop();
        status = arch84_again;
    } else if (nlr.ret_val != MP_OBJ_TO_PTR(mp_const_none)) {
        mp_obj_print_exception(&mp_plat_print, MP_OBJ_FROM_PTR(nlr.ret_val));
        status = 2;
    }
    way_out = NULL;
    return status;
}

mp_lexer_t *mp_lexer_new_from_file(const char *filename) { (void)filename; mp_raise_OSError(MP_ENOENT); }
mp_obj_t mp_builtin_open(size_t n_args, const mp_obj_t *args, mp_map_t *kwargs) { (void)n_args; (void)args; (void)kwargs; return mp_const_none; }
MP_DEFINE_CONST_FUN_OBJ_KW(mp_builtin_open_obj, 1, mp_builtin_open);
void nlr_jump_fail(void *val) { (void)val; host_die(); }
void NORETURN __fatal_error(const char *msg) { host_log(msg, strlen(msg)); host_die(); }
