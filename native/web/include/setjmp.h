/* for WebAssembly: what LLVM's -wasm-enable-sjlj wants. The functions behind it are in jump.c */
#ifndef WEB_SETJMP_H
#define WEB_SETJMP_H
typedef struct { void *id; unsigned label; struct { void *env; int val; } arg; } jmp_buf[1];
int setjmp(jmp_buf) __attribute__((returns_twice));
_Noreturn void longjmp(jmp_buf, int);
#endif
