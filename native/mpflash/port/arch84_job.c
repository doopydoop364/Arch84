/* arch84_job.c - Python functions that run beside the first one: jobs in the background (A84PJ.py; docs/BIG_PLAN.md, F11).
 *
 * MicroPython's own threads (py/modthread.c) are not in here: they cost more room than there was. One processor needs less.
 * What Python keeps for each thread is mp_state_ctx.thread, a few words. Everything else of a function that waits is on its stack. So
 * turn() keeps those words on the stack, and swap() puts the processor on the stack of the next one, which once called turn() too.
 *
 * When it switches is what makes this safe. Arch84's own modules run in place from the Archive, programs from RAM: arch84_check_keys looks
 * where the code that runs now is. A program can lose its turn at any time, so not even an endless loop stops the prompt. Arch84's own code
 * only where it asks for that (a key, time.sleep, Runner.poll between commands): so no save, no change of the file tree and no drawing is ever cut in two, without any locks.
 *
 * A job's stack is a block of Python's own memory, held by a root pointer: the garbage collection looks through all of it by itself. The
 * main stack is not in there: gc_collect (embed.c) scans it while a job runs. */
#include <string.h>
#include "py/runtime.h"
#include "py/gc.h"

#define JOB_STACK (20 * 1024)           /* or as much as time.job is told */
#define JOB_SPARE (5 * 1024)            /* for the OS routines and interrupts, below what Python may use */
#define JOBS ARCH84_JOBS                /* mpconfigport.h; 0 is the prompt, the jobs are 1 to JOBS */
#define STACK(i) MP_STATE_VM(arch84_job_stack)[i]       /* [0]: the function that is told of each switch */

static uint32_t sizes[JOBS + 1];
static void *ends[JOBS + 1];            /* where the stack of each one that waits ends */
static mp_obj_t fun;                    /* for the job that starts now */
static uint8_t now, dead, kills, leave, waits;
void arch84_way_out(void);
void arch84_front_ended(int);           /* arch84_front.c */
void arch84_rest(void);                 /* arch84_gfx.c: 4 ms in which the processor does nothing */

/* The registers that a function has to keep go on this stack, then the same from the other one. */
__attribute__((naked, noinline)) static void swap(void **from, void *to) {
    __asm__ volatile (
        "push {r3-r11, lr}\n"           /* (r3 only so that the stack stays a multiple of 8) */
        "mov  r3, sp\n"
        "str  r3, [r0]\n"
        "mov  sp, r1\n"
        "pop  {r3-r11, pc}\n");
}

/* the next one that there is, after `now` */
static int next(void) {
    int i = now;
    do i = i == JOBS ? 0 : i + 1; while (i && !STACK(i));
    return i;
}

int arch84_slot(void) { return now; }
bool arch84_slot_used(int i) { return !i || STACK(i); }
bool arch84_job(void) { return now || next(); }

/* where the main stack ends while a job runs, else NULL */
void *arch84_main_sp(void) { return now ? ends[0] : NULL; }

/* This one has the processor again (or for the first time). */
static void arrived(void) {
    if (dead) { STACK(dead) = NULL; dead = 0; }             /* (the one before could not give back the stack it stood on) */
    if (leave && !now) { leave = 0; arch84_way_out(); }
    if (STACK(0)) mp_call_function_1((mp_obj_t)STACK(0), MP_OBJ_NEW_SMALL_INT(now));
    if (kills >> now & 1) {
        kills &= ~(1 << now);
        MP_STATE_VM(mp_pending_exception) = mp_obj_new_exception(&mp_type_KeyboardInterrupt);
    }
}

static void turn(void) {
    int from = now, to = next();
    if (to == from) return;
    volatile mp_state_thread_t t = mp_state_ctx.thread;     /* (volatile: it has to be on the stack, where the collection finds it) */
    now = to;
    swap(&ends[from], ends[to]);
    mp_state_ctx.thread = t;
    arrived();
}

/* from the interpreter, now and then: ip is what it runs */
void arch84_turn(const void *ip) {
    if ((uint32_t)ip < 0x20000000u) return;
    waits = 0;
    turn();
}

/* somebody waits: the others' turn. When all do nothing but that, the processor rests. */
void arch84_wait(bool busy) {
    mp_handle_pending(true);                                /* (it is for this one, not for the next) */
    if (busy) waits = 0;
    else if (waits > 2 * JOBS) arch84_rest();
    else waits++;
    turn();
    mp_handle_pending(true);
}

/* 2ND + CLEAR while a job runs: the way out starts on the main stack. True if we are there. */
bool arch84_leave_job(void) {
    if (!now) return true;
    leave = 1;
    return false;
}

static void job_main(void) {
    mp_obj_t f = fun;
    nlr_buf_t nlr;
    MP_STATE_THREAD(stack_top) = (char *)STACK(now) + sizes[now];
    MP_STATE_THREAD(stack_limit) = sizes[now] - JOB_SPARE;
    MP_STATE_THREAD(nlr_top) = NULL;
    if (nlr_push(&nlr) == 0) {
        arrived();
        mp_call_function_0(f);
        nlr_pop();
    }
    arch84_front_ended(now);
    dead = now;
    kills &= ~(1 << now);
    turn();                                                 /* (never comes back: nobody goes to a stack that is given back) */
    for (;;) {}
}

/* time.job(f): f() runs beside what calls this; returns its number, 1 to 4, or 0 when there are as many as can be.
 * time.job(n): KeyboardInterrupt in that one, when it next has its turn. time.job(f, None): f(number) is called after each switch.
 * time.job(f, n): with a stack of n KB */
mp_obj_t arch84_job_start(size_t n, const mp_obj_t *a) {
    int i = 0;
    if (n > 1 && a[1] == mp_const_none) STACK(0) = MP_OBJ_TO_PTR(a[0]);
    else if (mp_obj_is_small_int(a[0])) kills |= 1 << (MP_OBJ_SMALL_INT_VALUE(a[0]) & 7);
    else {
        for (i = 1; STACK(i); i++) if (i == JOBS) return MP_OBJ_NEW_SMALL_INT(0);
        uint32_t size = n > 1 ? mp_obj_get_int(a[1]) * 1024 : JOB_STACK;
        if (size < JOB_STACK) mp_raise_ValueError(NULL);
        uint32_t *s = m_malloc(size), *p = s + size / 4 - 10;
        memset(s, 0, size);
        sizes[i] = size;
        s[0] = (uint32_t)a[0];                              /* (in the block: so it is not collected) */
        fun = a[0];
        register uint32_t got __asm__ ("r9");
        __asm__ volatile ("" : "=r" (got));
        p[6] = got;                                         /* r3 r4 r5 r6 r7 r8 [r9] r10 r11 pc */
        p[9] = (uint32_t)job_main | 1;
        STACK(i) = s;
        ends[i] = p;
        /* its first turn, now: job_main takes `fun` before the next one can start */
        int from = now;
        volatile mp_state_thread_t t = mp_state_ctx.thread;
        now = i;
        swap(&ends[from], p);
        mp_state_ctx.thread = t;
        arrived();
    }
    return MP_OBJ_NEW_SMALL_INT(i);
}
