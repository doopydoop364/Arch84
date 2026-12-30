/* embed.c - custom MicroPython entry for the Arch84 flash-XIP build.
 *
 * Replaces the minimal port's main.c + uart_core.c. No Reset_Handler/startup
 * (the EVOKER loader does stack/relocation setup and calls mp_app_entry with the
 * AppAPI table and a heap window). stdout is rendered to the calculator screen.
 * First milestone: mp_init + run print(2+2), return a boot magic.
 *
 * A minimal local AppAPI struct (matching the SDK ABI offsets up to present@52)
 * is declared here so this compiles with the port's flags (no SDK include path).
 */
#include <stdint.h>
#include <string.h>

#include "py/compile.h"
#include "py/runtime.h"
#include "py/objlist.h"
#include "py/gc.h"
#include "py/mperrno.h"
#include "py/mpprint.h"
#include "py/stackctrl.h"

/* Stack for Python, when the processor does not say where the stack ends (the emulator). On the calculator PSPLIM does:
 * 0x20093000, 30 KB below the loader (2026-12-26); STACK_SPARE of it stay for the OS routines and interrupts. */
#define STACK_SPARE     (6 * 1024)
#define APP_STACK_LIMIT (6 * 1024)

typedef struct AppAPI {
    volatile uint16_t *fb;                                         /* 00 */
    void (*clear)(uint16_t);                                       /* 04 */
    void (*fill_rect)(int,int,int,int,uint16_t);                  /* 08 */
    void (*draw_text)(int,int,const char*,uint16_t,int);          /* 12 */
    void (*draw_text_center)(int,int,const char*,uint16_t,int);   /* 16 */
    void (*draw_icon)(int,int,const unsigned char*,uint16_t,int); /* 20 */
    uint16_t (*wait_key)(void);                                   /* 24 */
    uint16_t (*poll_key)(void);                                   /* 28 */
    void (*delay)(uint32_t);                                      /* 32 */
    void (*get_time)(uint32_t*,uint32_t*);                        /* 36 */
    void (*fill_round)(int,int,int,int,uint16_t);                /* 40 */
    int  (*run_app)(int);                                         /* 44 */
    uint32_t app_count;                                           /* 48 */
    void (*present)(void);                                        /* 52 */
} AppAPI;

#define C_BLACK 0x0000u
#define C_WHITE 0xFFFFu
#define C_BLUE  0x001Fu
#define C_RED   0xF800u

static AppAPI *g_api;
static int g_cx, g_cy;
static char *stack_top;

/* pack.c: the module packs in flash; false if they are not those of this build */
bool arch84_set_packs(const uint32_t *list);

void arch84_gfx_init(void *api);
void arch84_console_clear(void) {
    g_cx = 0; g_cy = 20;
    g_api->clear(C_WHITE);
    g_api->present();
}

/* simple screen console: advance cursor, wrap lines */
void mp_hal_stdout_tx_strn(const char *str, size_t len) {
    if (!g_api) return;
    char buf[48];
    size_t i = 0;
    while (i < len) {
        if (str[i] == '\n') { g_cy += 10; g_cx = 0; i++; continue; }
        if (str[i] == '\r') { g_cx = 0; i++; continue; }   /* CR resets column only */
        size_t j = 0;
        while (i < len && str[i] != '\n' && str[i] != '\r' && j < sizeof(buf)-1)
            buf[j++] = str[i++];
        buf[j] = 0;
        g_api->draw_text(g_cx, g_cy, buf, C_BLACK, 1);
        g_cx += (int)(j * 6);
        if (g_cx > 300) { g_cx = 0; g_cy += 10; }
    }
    g_api->present();
}

#ifdef ARCH84_KEY_INPUT
/* Interactive input: map EVOKER key scancodes (read via the resident's wait_key)
 * to characters through the 2nd/alpha state machine in arch84_keymap.c. */
#include "arch84_keymap.h"
static key_state_t g_key_state;
int mp_hal_stdin_rx_chr(void) {
    for (;;) {
        uint16_t sc = g_api->wait_key();
        int r = arch84_map_scancode(sc, &g_key_state);
        if (r == KEY_NONE) continue;      /* modifier / unmapped: wait for next key */
        if (r == KEY_EOF) return -1;      /* CLEAR -> EOF -> shell exits */
        return r;                          /* ASCII byte (incl '\n', '\b') */
    }
}
#else
/* Scripted stdin for the emulator boot test: feed one command set then EOF, so the
 * shell runs it and then exits (Shell.run turns EOFError into "exit"). The device
 * build (-DARCH84_KEY_INPUT) uses the key path above instead. */
static const char *g_script =
    "pwd\n"
    "ls /\n"
    "mkdir /home/evo/demo\n"
    "ls /home/evo\n"
    "echo hello-from-flash\n"
    "exit\n";
static unsigned g_spos;
int mp_hal_stdin_rx_chr(void) {
    char c = g_script[g_spos];
    if (c == 0) return -1;            /* EOF after the script */
    g_spos++;
    return (unsigned char)c;
}
#endif

#ifdef ARCH84_KEY_INPUT
/* erase the last echoed glyph cell: back the cursor up one column and clear it */
static void key_echo_bs(void) {
    if (!g_api) return;
    if (g_cx >= 6) g_cx -= 6;
    g_api->fill_rect(g_cx, g_cy, 6, 9, C_WHITE);   /* blank the cell (text is transparent) */
    g_api->present();
}
#endif

/* input()'s line reader (installed via mp_hal_readline). Reads chars until a
 * newline; returns CHAR_CTRL_D (4) at EOF so input() raises EOFError. Under
 * ARCH84_KEY_INPUT it echoes typed characters to the screen (and erases on DEL),
 * since keys aren't otherwise visible; the scripted build needs no echo. */
int arch84_readline(vstr_t *line, const char *prompt) {
    (void)prompt;
    for (;;) {
        int c = mp_hal_stdin_rx_chr();
        if (c < 0) return 4;                 /* CHAR_CTRL_D -> EOFError */
        if (c == '\n' || c == '\r') {
#ifdef ARCH84_KEY_INPUT
            { char nl = '\n'; mp_hal_stdout_tx_strn(&nl, 1); }   /* echo the newline */
#endif
            return 0;
        }
#ifdef ARCH84_KEY_INPUT
        if (c == '\b') { if (line->len) { line->len--; key_echo_bs(); } continue; }
        { char ch = (char)c; mp_hal_stdout_tx_strn(&ch, 1); }    /* echo typed char */
#endif
        vstr_add_byte(line, (byte)c);
    }
}

/* The way out when nothing else reacts: held for a second, 2ND and CLEAR go to the end of mp_app_entry, past every `except`
 * and `finally`. Like pulling the plug: what was not saved is gone, a save that was running leaves the last one. */
unsigned arch84_loops;
static nlr_buf_t *way_out;
int arch84_again;
uint32_t arch84_heap[2];
void arch84_end(void);           /* arch84_gfx.c */
void arch84_lend(void);          /* arch84_evapp.c */
bool arch84_leave_job(void);
void arch84_way_out(void) {
    if (!way_out || !arch84_leave_job()) return;
    MP_STATE_THREAD(nlr_top) = way_out;
    way_out = NULL;
    nlr_jump(MP_OBJ_TO_PTR(mp_const_none));
}
void arch84_turn(const void *);  /* arch84_job.c */
void *arch84_main_sp(void);
void arch84_check_keys(const void *ip) {
    #define SLOT(off) (*(void **)((char *)g_api + (off)))
    int (*down)(uint16_t) = (int (*)(uint16_t))SLOT(128);
    uint32_t (*ms)(void) = (uint32_t (*)(void))SLOT(56), t0 = ms();
    arch84_turn(ip);
    if (!way_out) return;
    do {
        if (!down(15) || !down(54)) return;
    } while (ms() - t0 < 1000);
    arch84_way_out();
}

/* entry called by the EVOKER loader: (api, heap_lo, heap_hi, pack_base).
 * pack_base is the flash address of the read-only .mpy pack (0 if none). */
__attribute__((used))
int mp_app_entry(AppAPI *api, void *heap_lo, void *heap_hi, void *pack_base) {
    int stack_dummy, status = 0x4D50B007;         /* 'MP' boot magic */
    stack_top = (char *)&stack_dummy;
    g_api = api;
    g_cx = 0; g_cy = 20;    /* stdout console starts near the top */

    arch84_gfx_init(api);

    if (pack_base && !arch84_set_packs(pack_base)) {
        arch84_console_clear();
        static const char msg[] = "The packs in the Archive are not those\nof this interpreter, or one is missing.\nSend them all again.\n";
        mp_hal_stdout_tx_strn(msg, sizeof(msg) - 1);
        return 0x4D50BAD0;
    }
    arch84_heap[0] = (uint32_t)heap_lo;
    arch84_heap[1] = (uint32_t)heap_hi;
    gc_init(heap_lo, heap_hi);
    /* stack-overflow guard: top is this frame; limit is conservative until the
     * real EVOKER app-stack size is known (peak observed ~3.9 KB). */
    mp_stack_ctrl_init();
    uint32_t end, left;
    __asm__ volatile ("mrs %0, psplim" : "=r"(end));
    left = (uint32_t)stack_top - (uint32_t)heap_hi;
    if (left < 0x10000) end = (uint32_t)heap_hi;    /* EVOKER 2: the app's own stack, right above the heap */
    left = (uint32_t)stack_top - end;
    mp_stack_set_limit(end >= 0x20000000u && left > APP_STACK_LIMIT + STACK_SPARE && left < 0x10000 ? left - STACK_SPARE : APP_STACK_LIMIT);
    mp_init();

    /* make bare "import X" search the packs.
     * 1.13's mp_init does NOT create sys.path/argv -- each port inits them. */
    mp_obj_list_init(MP_OBJ_TO_PTR(mp_sys_path), 0);
    mp_obj_list_append(mp_sys_path, MP_OBJ_NEW_QSTR(MP_QSTR_));  /* "" = pack */
    mp_obj_list_init(MP_OBJ_TO_PTR(mp_sys_argv), 0);

    /* import a module FROM THE FLASH PACK through the real import machinery
     * (mp_import_stat -> mp_reader_new_file -> mp_raw_code_load -> execute).
     * "boot" sets X; we read it back to confirm the module object is usable. */
#ifdef ARCH84_KEY_HARVEST
    /* Scancode harvest diagnostic: print each raw wait_key code so the real
     * EVOKER scancode numbers can be recorded (they are device-specific; fill
     * arch84_keymap.c sc_to_logkey from this). Press every key and read the code
     * printed off each physical key's label; CLEAR (expected 15) ends. */
    (void)pack_base;
    mp_printf(&mp_plat_print, "HARVEST: press each key; CLEAR ends\n");
    for (int hc = 0; hc < 120; hc++) {
        uint16_t sc = g_api->wait_key();
        mp_printf(&mp_plat_print, "sc=%u\n", (unsigned)sc);
        if (sc == 15) break;    /* CLEAR */
    }
#else
    if (pack_base) {
        nlr_buf_t nlr;
        if (nlr_push(&nlr) == 0) {
            way_out = &nlr;
            /* importing ARCH84 runs its main() -> full boot -> shell; our
             * scripted stdin runs one command then EOF -> shell exits -> returns */
            mp_import_name(qstr_from_str("ARCH84"),
                           mp_const_none, MP_OBJ_NEW_SMALL_INT(0));
            mp_printf(&mp_plat_print, "[boot returned]\n");
            status += arch84_again;               /* ...08: start again (mploader) */
            way_out = NULL;
            nlr_pop();
        } else if (nlr.ret_val == MP_OBJ_TO_PTR(mp_const_none)) {
            mp_printf(&mp_plat_print, "[left by 2ND+CLEAR]\n");
        } else {
            way_out = NULL;
            arch84_console_clear();
            mp_printf(&mp_plat_print, "imp FAIL: ");
            mp_obj_print_exception(&mp_plat_print, MP_OBJ_FROM_PTR(nlr.ret_val));
            status = 0x4D50BAD1;                  /* the loader then leaves this on the screen */
        }
    }
#endif

    gc_collect();                             /* exercise the reg-scanning GC */
    mp_printf(&mp_plat_print, "gc ok\n");
    { gc_info_t gi; gc_info(&gi);
      mp_printf(&mp_plat_print, "free=%u of %u KB\n", (unsigned)(gi.free / 1024), (unsigned)(gi.total / 1024)); }
    mp_deinit();
    if (status == 0x4D50B008) arch84_lend();    /* (ended by itself, everything saved: Python's memory is free now) */
    arch84_end();
    return status;
}

void gc_collect(void) {
    gc_collect_start();
    /* Spill callee-saved regs (r4-r11) to a local array so the scan covers any
     * live object held only in a register (no libc setjmp under -nostdlib). The
     * array sits near the current SP, so scanning from it up to stack_top covers
     * both the spilled registers and the live stack. */
    mp_uint_t regs[8];
    __asm__ volatile ("stm %0, {r4-r11}\n" :: "r"(regs) : "memory");
    mp_uint_t sp = (mp_uint_t)regs;
    gc_collect_root((void **)sp, ((mp_uint_t)MP_STATE_THREAD(stack_top) - sp) / sizeof(mp_uint_t));
    void **m = arch84_main_sp();                /* the job runs: the main stack too */
    if (m) gc_collect_root(m, (void **)((mp_uint_t)stack_top & ~3) - m);
    gc_collect_end();
}

mp_lexer_t *mp_lexer_new_from_file(const char *filename) { mp_raise_OSError(MP_ENOENT); }
/* mp_import_stat + mp_reader_new_file are provided by pack.c */
mp_obj_t mp_builtin_open(size_t n_args, const mp_obj_t *args, mp_map_t *kwargs) {
    (void)n_args; (void)args; (void)kwargs; return mp_const_none;
}
MP_DEFINE_CONST_FUN_OBJ_KW(mp_builtin_open_obj, 1, mp_builtin_open);

void nlr_jump_fail(void *val) {
    (void)val;
    if (g_api) { g_api->draw_text(0, 120, "NLR JUMP FAIL", C_RED, 1); g_api->present(); }
    for (;;) {}
}
void NORETURN __fatal_error(const char *msg) { (void)msg; for (;;) {} }
