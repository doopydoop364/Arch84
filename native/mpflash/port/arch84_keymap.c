/* arch84_keymap.c - TI-84 Evo _GetCSC scancode -> ASCII + 2nd/alpha state machine.
 * See arch84_keymap.h.
 *
 * Scancodes are the STANDARD TI-84 CE _GetCSC codes that EVOKER's wait_key returns.
 * Confirmed 2026-12-26 from the rEVOluTIon SDK: api_wait_key -> wait_key_ext ->
 * read_key -> fw_board_rawkey, and fw_board_rawkey is a firmware board call (the OS
 * GetCSC routine). read_key treats 54 as 2nd and 15 as CLEAR, i.e. the _GetCSC
 * decimal values. This is the SAME code space as tools/csc.py ("all 49 keys
 * verified on a TI-84 Evo") and as evo_usb.py --key. So NO on-device harvest is
 * needed; this table is authoritative.
 *
 * Alpha layer is LOWERCASE: the keypad is labelled uppercase, but a Unix-like shell
 * wants lowercase commands/paths (ls, cd, echo); an uppercase shift can come later.
 * The state machine (2nd one-shot, alpha lock) is host-tested (tools/test_keymap.c).
 */
#include "arch84_keymap.h"

/* Control scancodes (standard _GetCSC decimal) */
#define SC_ENTER 9
#define SC_CLEAR 15
#define SC_DEL   56
#define SC_2ND   54
#define SC_ALPHA 48

enum { L_BASE = 0, L_ALPHA = 1, L_2ND = 2 };

/* csc_ascii[scancode][layer] -> ASCII, 0 = no char on that layer. Indexed by the
 * _GetCSC scancode (10..47 are the data keys). base = the key's primary symbol;
 * alpha = its green letter, lowercased; 2nd is left empty for now (the TI-84 2nd
 * symbols are mostly menu-driven, not single keys, and the shell's essential
 * characters are all on the base + alpha layers). Function / graph / vars keys that
 * carry no shell-useful character stay 0. Letters map A..Z to the standard CE keys:
 * math=A apps=B prgm=C x^-1=D sin=E cos=F tan=G ^=H x^2=I ,=J (=K )=L /=M log=N
 * 7=O 8=P 9=Q *=R ln=S 4=T 5=U 6=V -=W sto=X 1=Y 2=Z. */
#define SC_MAX 57
static const char csc_ascii[SC_MAX][3] = {
    /* sc            base alpha 2nd */
    [10] = { '+',  '"',  0   },   /* +        */
    [11] = { '-',  'w',  0   },   /* - (sub)  */
    [12] = { '*',  'r',  0   },   /* x (mul)  */
    [13] = { '/',  'm',  0   },   /* / (div)  */
    [14] = { '^',  'h',  0   },   /* ^ (pow)  */
    [17] = { '-',  '?',  0   },   /* (-) chs  */
    [18] = { '3',  0,    0   },   /* 3 (alpha=theta, no ASCII) */
    [19] = { '6',  'v',  0   },   /* 6        */
    [20] = { '9',  'q',  0   },   /* 9        */
    [21] = { ')',  'l',  0   },   /* )        */
    [22] = { 0,    'g',  0   },   /* tan      */
    [25] = { '.',  ':',  0   },   /* .        */
    [26] = { '2',  'z',  0   },   /* 2        */
    [27] = { '5',  'u',  0   },   /* 5        */
    [28] = { '8',  'p',  0   },   /* 8        */
    [29] = { '(',  'k',  0   },   /* (        */
    [30] = { 0,    'f',  0   },   /* cos      */
    [31] = { 0,    'c',  0   },   /* prgm     */
    [33] = { '0',  ' ',  0   },   /* 0 (alpha = space) */
    [34] = { '1',  'y',  0   },   /* 1        */
    [35] = { '4',  't',  0   },   /* 4        */
    [36] = { '7',  'o',  0   },   /* 7        */
    [37] = { ',',  'j',  0   },   /* ,        */
    [38] = { 0,    'e',  0   },   /* sin      */
    [39] = { 0,    'b',  0   },   /* apps     */
    [42] = { 0,    'x',  0   },   /* sto->    */
    [43] = { 0,    's',  0   },   /* ln       */
    [44] = { 0,    'n',  0   },   /* log      */
    [45] = { 0,    'i',  0   },   /* x^2      */
    [46] = { 0,    'd',  0   },   /* x^-1     */
    [47] = { 0,    'a',  0   },   /* math     */
};

int arch84_map_scancode(uint16_t sc, key_state_t *st) {
    /* modifiers: consume, produce no character */
    if (sc == SC_2ND)   { st->pending_2nd ^= 1u; return KEY_NONE; }
    if (sc == SC_ALPHA) { st->alpha ^= 1u; st->pending_2nd = 0; return KEY_NONE; }

    /* control keys */
    if (sc == SC_ENTER) { st->pending_2nd = 0; return '\n'; }
    if (sc == SC_DEL)   { st->pending_2nd = 0; return '\b'; }
    if (sc == SC_CLEAR) { st->pending_2nd = 0; return KEY_EOF; }   /* shell exit */

    /* data keys: pick the active layer, then clear the one-shot 2nd */
    {
        int layer = st->pending_2nd ? L_2ND : (st->alpha ? L_ALPHA : L_BASE);
        st->pending_2nd = 0;
        if (sc >= SC_MAX) return KEY_NONE;        /* out of range */
        char ch = csc_ascii[sc][layer];
        if (ch == '\0') return KEY_NONE;          /* no char on this layer */
        return (unsigned char)ch;
    }
}
