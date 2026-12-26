/* Host test for arch84_keymap.c: proves the 2nd/alpha state machine and the
 * _GetCSC-scancode -> ASCII layer selection. Compiled with gcc on the PC (no
 * MicroPython deps). Scancodes are the real standard TI-84 CE _GetCSC codes
 * (confirmed = EVOKER wait_key's code space); the alpha letters follow the real
 * keypad layout (1=y, 2=z, math=a, sin=e, ...).
 *
 *   cc -I ../micropython/ports/minimal test_keymap.c -o /tmp/test_keymap && it
 */
#include <stdio.h>
#include "arch84_keymap.c"   /* include the unit directly for host testing */

static int fails = 0;
static void check(const char *name, int cond) {
    printf("  [%s] %s\n", cond ? "OK " : "FAIL", name);
    if (!cond) fails++;
}

/* feed a sequence of scancodes through one state, collect the produced bytes
 * into out (EOF -> '\x04' marker, NONE -> nothing), return count. */
static int feed(key_state_t *st, const uint16_t *scs, int n, char *out) {
    int k = 0;
    for (int i = 0; i < n; i++) {
        int r = arch84_map_scancode(scs[i], st);
        if (r == KEY_NONE) continue;
        out[k++] = (r == KEY_EOF) ? '\x04' : (char)r;
    }
    out[k] = 0;
    return k;
}

int main(void) {
    char out[64];
    printf(">> arch84 keymap state-machine test\n");

    /* scancode constants: real TI-84 CE _GetCSC codes (1 key=34, 2 key=26, x=12) */
    const uint16_t SC_1=34, SC_2=26, SC_ENTER_=9, SC_DEL_=56,
                   SC_2ND_=54, SC_ALPHA_=48, SC_CLEAR_=15, SC_MUL=12, SC_0=33;

    /* 1. base layer: digits */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_1, SC_2}; feed(&st, s, 2, out);
      check("base: 1,2 -> \"12\"", out[0]=='1' && out[1]=='2' && out[2]==0); }

    /* 2. alpha toggle-lock: ALPHA then 1,2 -> letters y,z; stays locked */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_ALPHA_, SC_1, SC_2}; feed(&st, s, 3, out);
      check("alpha lock: y,z produced; lock persists", out[0]=='y' && out[1]=='z' && st.alpha==1); }

    /* 3. alpha off again */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_ALPHA_, SC_1, SC_ALPHA_, SC_1}; feed(&st, s, 4, out);
      check("alpha then off: \"y1\"", out[0]=='y' && out[1]=='1' && out[2]==0); }

    /* 4. 2nd is one-shot: the 2nd layer is empty, so 2nd,* yields no char but is
     *    consumed; the next * is base '*' */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_2ND_, SC_MUL, SC_MUL}; int k = feed(&st, s, 3, out);
      check("2nd one-shot consumed, then '*'", k==1 && out[0]=='*' && st.pending_2nd==0); }

    /* 5. 2nd pressed twice cancels (no char, not pending) */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_2ND_, SC_2ND_}; int k = feed(&st, s, 2, out);
      check("2nd twice cancels", k==0 && st.pending_2nd==0); }

    /* 6. ENTER -> newline, DEL -> backspace */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_1, SC_DEL_, SC_ENTER_}; feed(&st, s, 3, out);
      check("1,DEL,ENTER -> '1','\\b','\\n'", out[0]=='1' && out[1]=='\b' && out[2]=='\n'); }

    /* 7. CLEAR -> EOF (shell exit) */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_CLEAR_}; feed(&st, s, 1, out);
      check("CLEAR -> EOF", out[0]=='\x04'); }

    /* 8. alpha word with a space (0 key = space in alpha): d,e,space,a */
    { key_state_t st = {0,0};
      uint16_t s[] = {SC_ALPHA_, 46 /*x^-1=d*/, 38 /*sin=e*/, SC_0 /*space*/, 47 /*math=a*/};
      feed(&st, s, 5, out);
      check("alpha word+space: \"de a\"", out[0]=='d' && out[1]=='e' && out[2]==' ' && out[3]=='a'); }

    /* 9. ENTER clears a pending 2nd */
    { key_state_t st = {0,0}; uint16_t s[] = {SC_2ND_, SC_ENTER_}; feed(&st, s, 2, out);
      check("2nd then ENTER: '\\n', pending cleared", out[0]=='\n' && st.pending_2nd==0); }

    printf(">> VERDICT: %s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
