/* arch84_job.c - a second Python function that runs beside the first (docs/BIG_PLAN.md, F11).
 *
 * MicroPython's own threads (py/modthread.c) are not in here: they cost more room than the two code parts have left. One processor needs less.
 * What Python keeps for each thread is mp_state_ctx.thread, a few words. Everything else of a function that waits is on its stack. So:
 * every 256 rounds of the interpreter, and while somebody waits for a key or sleeps, turn() keeps those words on the stack, and swap()
 * puts the processor on the other stack, on which the other function once called turn() too.
 *
 * The job's stack is a block of Python's own memory, held by a root pointer: the garbage collection looks through all of it by itself. The
 * main stack is not in there: gc_collect (embed.c) scans it while the job runs. */
#include "py/runtime.h"
#include "py/gc.h"

#define JOB_STACK (16 * 1024)
#define JOB_SPARE (5 * 1024)            /* for the OS routines and interrupts, below what Python may use */

static void *other;                     /* where the stack of the one that waits ends; NULL: there is no job */
static mp_obj_t job_fun;
static char on_job, job_done, leave;
void arch84_way_out(void);

/* The registers that a function has to keep go on this stack, then the same from the other one. */
__attribute__((naked, noinline)) static void swap(void **from, void *to) {
    __asm__ volatile (
        "push {r3-r11, lr}\n"           /* (r3 only so that the stack stays a multiple of 8) */
        "mov  r3, sp\n"
        "str  r3, [r0]\n"
        "mov  sp, r1\n"
        "pop  {r3-r11, pc}\n");
}

bool arch84_job(void) { return other != NULL; }

/* where the main stack ends while the job runs, else NULL */
void *arch84_main_sp(void) { return on_job ? other : NULL; }

void arch84_turn(void) {
    if (!other) return;
    volatile mp_state_thread_t t = mp_state_ctx.thread;     /* (volatile: it has to be on the stack, where the collection finds it) */
    void *to = other;
    on_job ^= 1;
    swap(&other, to);
    mp_state_ctx.thread = t;
    if (job_done) {                                         /* only the main side gets here then */
        job_done = 0;
        other = NULL;
        MP_STATE_VM(arch84_job_stack) = NULL;
    }
    if (leave && !on_job) { leave = 0; arch84_way_out(); }
}

/* 2ND + CLEAR while the job runs: the way out starts on the main stack. True if we are there. */
bool arch84_leave_job(void) {
    if (!on_job) return true;
    leave = 1;
    return false;
}

static void job_main(void) {
    char *top = (char *)MP_STATE_VM(arch84_job_stack) + JOB_STACK;
    nlr_buf_t nlr;
    MP_STATE_THREAD(stack_top) = top;
    MP_STATE_THREAD(stack_limit) = JOB_STACK - JOB_SPARE;
    MP_STATE_THREAD(nlr_top) = NULL;
    if (nlr_push(&nlr) == 0) {
        mp_call_function_0(job_fun);
        nlr_pop();
    }
    job_done = 1;
    for (;;) arch84_turn();
}

/* time.job(f): f() runs beside what calls this; time.job(): whether it still does */
mp_obj_t arch84_job_start(size_t n, const mp_obj_t *a) {
    if (n) {
        if (other) mp_raise_ValueError(NULL);
        uint32_t *s = m_malloc(JOB_STACK), *p = s + JOB_STACK / 4 - 10;
        for (int i = 0; i < JOB_STACK / 4; i++) s[i] = 0x57ACC57A;
        MP_STATE_VM(arch84_job_stack) = s;
        job_fun = a[0]; s[0] = (uint32_t)a[0];              /* (in the block: so it is not collected) */
        register uint32_t got __asm__ ("r9");
        __asm__ volatile ("" : "=r" (got));
        p[6] = got;                                         /* r3 r4 r5 r6 r7 r8 [r9] r10 r11 pc */
        p[9] = (uint32_t)job_main | 1;
        other = p;
    }
    return mp_obj_new_bool(other != NULL);
}

#ifdef ARCH84_JOB_PROBE
/* how much of the job's stack was never used; the registers that say which stack this is */
mp_obj_t arch84_job_probe(void) {
    uint32_t c, l, l2, sp, n = 1, *s = MP_STATE_VM(arch84_job_stack);
    __asm__ volatile ("mrs %0, control\nmrs %1, psplim\nmov %2, sp" : "=r"(c), "=r"(l), "=r"(sp));
    __asm__ volatile ("msr psplim, %1\nmrs %0, psplim\nmsr psplim, %2" : "=&r"(l2) : "r"(l - 64), "r"(l));
    while (s && n < JOB_STACK / 4 && s[n] == 0x57ACC57A) n++;
    mp_obj_t t[6] = {mp_obj_new_int_from_uint(c), mp_obj_new_int_from_uint(l), mp_obj_new_int_from_uint(l2), mp_obj_new_int_from_uint(sp),
        mp_obj_new_int_from_uint((uint32_t)m_malloc(16)), MP_OBJ_NEW_SMALL_INT(s ? n * 4 : 0)};
    return mp_obj_new_tuple(6, t);
}
#endif
