/* arch84_keymap.h - EVOKER scancode -> ASCII for the Arch84 flash shell.
 *
 * Two layers of mapping:
 *   (1) raw EVOKER scancode -> logical key id   -- the scancode numbers are
 *       EVOKER-specific and must be HARVESTED on device (sc_to_logkey[] below);
 *       until then they are PROVISIONAL and only the state-machine logic is final.
 *   (2) logical key + shift mode -> ASCII        -- the standard TI-84 layout,
 *       fully known, implemented and host-tested now.
 *
 * The caller (mp_hal_stdin_rx_chr under ARCH84_KEY_INPUT) loops:
 *     sc = wait_key(); r = arch84_map_scancode(sc, &state);
 *     r == KEY_NONE -> modifier/unmapped, wait for the next key
 *     r == KEY_EOF  -> end of input (shell exit)
 *     else          -> an ASCII byte (incl '\n' and '\b')
 */
#ifndef ARCH84_KEYMAP_H
#define ARCH84_KEYMAP_H
#include <stdint.h>

#define KEY_NONE (-1)   /* modifier consumed, or unmapped scancode: get next key */
#define KEY_EOF  (-2)   /* input ended (CLEAR): mp_hal_stdin_rx_chr returns -1 */

typedef struct {
    uint8_t pending_2nd;   /* one-shot: next data key uses the 2nd layer */
    uint8_t alpha;         /* toggle-lock: data keys produce letters while set */
} key_state_t;

/* Map one raw scancode given the current shift state (mutated in place).
 * Returns an ASCII byte (0..255), or KEY_NONE / KEY_EOF. */
int arch84_map_scancode(uint16_t sc, key_state_t *st);

#endif
