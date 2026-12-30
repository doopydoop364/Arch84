/* setjmp and longjmp for WebAssembly. LLVM turns every setjmp into a `try`, and longjmp throws: these are the three functions it calls
 * for that (as in Emscripten's compiler-rt). In a file of their own: a file with setjmp in it may not define them. */
#include <setjmp.h>
void __wasm_setjmp(void *env, unsigned label, void *id) {
    jmp_buf *j = env;
    (*j)->id = id;
    (*j)->label = label;
}
unsigned __wasm_setjmp_test(void *env, void *id) {
    jmp_buf *j = env;
    return (*j)->id == id ? (*j)->label : 0;
}
void __wasm_longjmp(void *env, int val) {
    jmp_buf *j = env;
    (*j)->arg.env = env;
    (*j)->arg.val = val ? val : 1;
    __builtin_wasm_throw(1, &(*j)->arg);
}
