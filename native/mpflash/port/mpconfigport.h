#include <stdint.h>

// options to control how MicroPython is built

// You can disable the built-in MicroPython compiler by setting the following
// config option to 0.  If you do this then you won't get a REPL prompt, but you
// will still be able to execute pre-compiled scripts, compiled with mpy-cross.
#define MICROPY_ENABLE_COMPILER     (1)   /* `python`, awk, programs from packages; it lies in mpix (tools/mk_split.py) */

#define MICROPY_QSTR_BYTES_IN_HASH  (1)
#define MICROPY_ARCH84_XIP          (1)   /* modules run where they lie in flash: pack.c, tools/mk_xip.py */
#define MICROPY_ALLOC_PATH_MAX      (256)
#define MICROPY_ALLOC_PARSE_CHUNK_INIT (16)
#define MICROPY_COMP_CONST          (0)
#define MICROPY_COMP_DOUBLE_TUPLE_ASSIGN (0)
#define MICROPY_ENABLE_GC           (1)
#define MICROPY_GC_ALLOC_THRESHOLD  (1)     /* gc.threshold: without it what stays is scattered over the heap (largest free piece 8 of 70 KB) */
#define MICROPY_HELPER_REPL         (0)   /* no REPL without the compiler */
#define MICROPY_ERROR_REPORTING     (MICROPY_ERROR_REPORTING_NORMAL)
#define MICROPY_BUILTIN_METHOD_CHECK_SELF_ARG (0)
#define MICROPY_PY_ASYNC_AWAIT      (0)
#define MICROPY_PY_ASSIGN_EXPR      (0)
#define MICROPY_PY_BUILTINS_BYTEARRAY (1)
#define MICROPY_PY_BUILTINS_DICT_FROMKEYS (1)
#define MICROPY_PY_BUILTINS_ENUMERATE (1)
#define MICROPY_PY_BUILTINS_FILTER  (1)
#define MICROPY_PY_BUILTINS_REVERSED (1)
#define MICROPY_PY_BUILTINS_SET     (1)
#define MICROPY_PY_BUILTINS_MEMORYVIEW (1)
#define MICROPY_PY_BUILTINS_SLICE   (1)
#define MICROPY_PY_BUILTINS_PROPERTY (1)
#define MICROPY_PY_BUILTINS_MIN_MAX (1)
#define MICROPY_PY_BUILTINS_STR_COUNT (1)
#define MICROPY_PY_BUILTINS_STR_PARTITION (1)   /* desktop, chmod, grep; the calculator's own Python has these too */
#define MICROPY_PY_BUILTINS_STR_CENTER (1)
#define MICROPY_PY_BUILTINS_STR_SPLITLINES (1)
#define MICROPY_PY_BUILTINS_FROZENSET (1)
#define MICROPY_PY_BUILTINS_STR_OP_MODULO (1)
#define MICROPY_PY___FILE__         (0)
#define MICROPY_PY_GC               (1)
/* Guard against runaway recursion faulting the EVOKER app stack: raise a Python
 * RuntimeError instead. embed.c sets the limit (peak seen ~3.9 KB; tune to the
 * device OS stack before flashing). */
#define MICROPY_STACK_CHECK         (1)
#define MICROPY_PY_ARRAY            (1)
#define MICROPY_PY_ARRAY_SLICE_ASSIGN (1)      /* b[i:j] = ...: network, swap, big files */
#define MICROPY_PY_ATTRTUPLE        (0)
#define MICROPY_PY_COLLECTIONS      (0)
#define MICROPY_PY_IO               (0)
#define MICROPY_PY_STRUCT           (0)
#define MICROPY_PY_SYS              (1)
/* double float: A84ST/A84AI have float consts parsed at .mpy LOAD time. math
 * modules OFF to avoid acos/etc; soft-double __aeabi_d* come from libgcc. */
#define MICROPY_PY_URANDOM          (1)     /* games, $RANDOM; A84BO gives it a seed */
#define MICROPY_PY_URANDOM_EXTRA_FUNCS (1)
#define MICROPY_PY_BUILTINS_FLOAT   (1)
#define MICROPY_FLOAT_IMPL          (MICROPY_FLOAT_IMPL_DOUBLE)
#define MICROPY_PY_BUILTINS_COMPLEX (0)
#define MICROPY_PY_MATH             (1)
#define MICROPY_PY_CMATH            (0)
#define MICROPY_MODULE_FROZEN_MPY   (0)
#define MICROPY_CPYTHON_COMPAT      (1)
/* Integers of any size, as in Python on the computer: bc and users' programs need them. The code
 * fits because the interpreter is in two parts (tools/mk_split.py). small_int_bits stays 31. */
#define MICROPY_LONGINT_IMPL        (MICROPY_LONGINT_IMPL_MPZ)
#define MICROPY_MODULE_GETATTR      (0)

/* Load Arch84 modules as .mpy from a read-only flash pack (pack.c provides
 * mp_import_stat + mp_reader_new_file). HAS_FILE_READER is forced on without
 * READER_POSIX so reader.c's open()-based path (no libc here) is not compiled;
 * our mp_reader_new_file wraps the flash bytes via mp_reader_new_mem instead.
 * STR_UNICODE must match mpy-cross's output (.mpy feature-flag bit1), else every
 * module is rejected as "incompatible .mpy"; the stock mpy-cross emits it on, and
 * turning it off saved no size (gc-sections already drops unused unicode code). */
#define MICROPY_PERSISTENT_CODE_LOAD    (1)
#define MICROPY_HAS_FILE_READER         (1)
#define MICROPY_PY_BUILTINS_STR_UNICODE (1)

/* input() for the shell prompt (A84UI.PlainTerm.readline -> input()). We supply
 * our own line reader (no VT100 editor) via this macro; embed.c implements it.
 * Forward-declare struct _vstr_t first so this prototype matches the later
 * typedef (vstr_t == struct _vstr_t) without a scoping warning, and so
 * modbuiltins.c sees a real declaration instead of an implicit one. */
#define MICROPY_PY_BUILTINS_INPUT       (1)
struct _vstr_t;
int arch84_readline(struct _vstr_t *line, const char *prompt);
#define mp_hal_readline                 arch84_readline

// type definitions for the specific machine

typedef intptr_t mp_int_t; // must be pointer size
typedef uintptr_t mp_uint_t; // must be pointer size
typedef long mp_off_t;

// extra built in names to add to the global namespace
#define MICROPY_PORT_BUILTINS \
    { MP_ROM_QSTR(MP_QSTR_open), MP_ROM_PTR(&mp_builtin_open_obj) },

/* arch84_gfx.c: colour screen and keys under the names TI's Python uses */
extern const struct _mp_obj_module_t arch84_ti_graphics, arch84_ti_system, arch84_time, mp_module_uarray;
#define MICROPY_PORT_BUILTIN_MODULES \
    { MP_ROM_QSTR(MP_QSTR_ti_graphics), MP_ROM_PTR(&arch84_ti_graphics) }, \
    { MP_ROM_QSTR(MP_QSTR_ti_system), MP_ROM_PTR(&arch84_ti_system) }, \
    { MP_ROM_QSTR(MP_QSTR_time), MP_ROM_PTR(&arch84_time) }, \
    { MP_ROM_QSTR(MP_QSTR_array), MP_ROM_PTR(&mp_module_uarray) },

/* 2ND and CLEAR held for a second leave Arch84, whatever Python is doing (embed.c) */
#define ARCH84_JOBS 4                   /* in the background at the same time (arch84_job.c) */
void arch84_check_keys(const void *ip);
extern unsigned arch84_loops;
#ifdef ARCH84_WEB       /* (there it is also what collects: native/web/web.c) */
#define MICROPY_VM_HOOK_LOOP    if ((++arch84_loops & 511) == 0 || MP_STATE_MEM(gc_alloc_amount) >= MP_STATE_MEM(gc_alloc_table_byte_len)) arch84_check_keys(ip);
#else
#define MICROPY_VM_HOOK_LOOP    if ((++arch84_loops & 511) == 0) arch84_check_keys(ip);
#endif

// We need to provide a declaration/definition of alloca()
#include <alloca.h>

#define MICROPY_HW_BOARD_NAME "minimal"
#define MICROPY_HW_MCU_NAME "unknown-cpu"

#ifdef __linux__
#define MICROPY_MIN_USE_STDOUT (1)
#endif

#ifdef __thumb__
#define MICROPY_MIN_USE_CORTEX_CPU (1)
#define MICROPY_MIN_USE_STM32_MCU (1)
#endif

#define MP_STATE_PORT MP_STATE_VM

#define MICROPY_PORT_ROOT_POINTERS \
    const char *readline_hist[8]; \
    void *arch84_mod_ram[2]; /* the data of the native modules: never a Python object (arch84_mod.c) */ \
    void *arch84_job_stack[ARCH84_JOBS + 2]; /* [0]: told of each switch; the last: time.cards */
