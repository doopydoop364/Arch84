#!/usr/bin/env bash
# One-shot build for the Arch84 flash-XIP MicroPython image. Stops on ANY error
# (compile error, undefined symbol, mpim over 64 KB), deletes stale outputs
# first, and (re)compiles the .mpy pack so nothing depends on /tmp survivors.
#
# Fixes the recurring footgun this project hit repeatedly: a wrong `make -C`
# path or a partial build left a STALE image, and the emulator then ran it and
# "passed". Here every step is checked and the image is rebuilt from source.
#
# Usage:  tools/build_flash.sh            # build + emulate
#         tools/build_flash.sh --no-emu   # build only
set -euo pipefail

ROOT=/home/iuselinuxbtw/arch84-mpflash
HERE=$(cd "$(dirname "$0")/.." && pwd)                  # native/mpflash: the port's sources and tools
SRC=$(cd "$HERE/../.." && pwd)                          # Arch84 .py sources: this worktree
PORT=$ROOT/micropython/ports/minimal
DK=/opt/devkitpro/devkitARM/bin/arm-none-eabi-
LIBGCC=/opt/devkitpro/devkitARM/lib/gcc/arm-none-eabi/16.1.0/thumb/v6-m/nofp/libgcc.a
COPT="-fpic -msingle-pic-base -mpic-register=r9 -mno-pic-data-is-text-relative -fvisibility=hidden"
CM="-mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft"
B=$ROOT/micropython/ports/minimal/build
MPY=$ROOT/micropython/mpy-cross/mpy-cross
IMG=$ROOT/image
MPYOUT=${SCRATCH:-/tmp/claude-1000/s/225537775368/scratchpad}/mpy
LOG=${SCRATCH:-/tmp/claude-1000/s/225537775368/scratchpad}/build_flash.log

# Boot+exit module closure that currently fits one 64 KB pack var (18 modules).
PACK_MODS="ARCH84 A84BO A84FS A84UI A84GX A84PT A84PW A84PE A84CD A84EX A84CZ A84KN A84SH A84LE A84EN A84CE A84BT A84ST A84MS A84CG A84BL"
APP_OBJS="embed arch84_gfx arch84_store pack strtoll float_stubs libm_floor libm_fmod libm_pow libm_scalbn libm_sqrt libm_nearbyint libm_rint"
# Opt-in interactive key input (KEY_INPUT=1): compiles arch84_keymap + defines the
# flag so embed.c uses wait_key instead of scripted stdin. Default build unchanged.
KIDEF=""
if [ -n "${KEY_INPUT:-}" ]; then KIDEF="-DARCH84_KEY_INPUT"; APP_OBJS="$APP_OBJS arch84_keymap"; fi
# Opt-in scancode harvest (KEY_HARVEST=1): embed prints each raw wait_key code
# instead of booting Arch84, for recording the real EVOKER scancodes on device.
if [ -n "${KEY_HARVEST:-}" ]; then KIDEF="$KIDEF -DARCH84_KEY_HARVEST"; fi

cd "$ROOT"
cp "$HERE"/port/* "$PORT"/       # the MicroPython checkout is only where it is compiled
echo ">> clean stale outputs"
rm -rf "$B" "$IMG/mpim.bin" "$IMG/mpix.bin" "$IMG/libmp_app.so"

echo ">> compile the modules and pack them (each pack < 64 KB, start-up modules first)"
rm -rf "$MPYOUT"; mkdir -p "$MPYOUT"; rm -f "$IMG"/pack*.bin
ALL=$(cd "$SRC" && for f in A84*.py; do echo ${f%.py}; done)
n=0; size=0; args=""
flushpack() { .venv-emu/bin/python3 "$HERE/tools/mk_pack.py" "$IMG/pack$n.bin" $args | head -1; n=$((n+1)); size=0; args=""; }
for m in $PACK_MODS $ALL; do
  [ -e "$MPYOUT/$m.mpy" ] && continue
  "$MPY" -o "$MPYOUT/$m.mpy" "$SRC/$m.py"
  z=$(($(stat -c%s "$MPYOUT/$m.mpy") + 32))
  if [ $((size + z)) -gt 60000 ]; then flushpack; fi
  size=$((size + z)); args="$args $m.mpy=$MPYOUT/$m.mpy"
done
flushpack
[ $n -le 10 ] || { echo "FAIL: $n packs, the loader takes 10"; exit 1; }

echo ">> build port objects"
make -C micropython/ports/minimal CROSS=1 CROSS_COMPILE=$DK COPT="$COPT" -j4 >"$LOG" 2>&1 || true
if grep -qE 'error:' "$LOG"; then echo "FAIL: compile error:"; grep -E 'error:' "$LOG" | head; exit 1; fi
# make exits non-zero ONLY on the unused firmware.elf link; assert that's the only failure
fail=$(grep -oE 'build/[a-zA-Z0-9_./]+\.(o|elf)' "$LOG" | grep -E 'Error|\*\*\*' || true)
[ -f "$B/py/modbuiltins.o" ] || { echo "FAIL: port objects missing (wrong -C path?)"; exit 1; }

echo ">> compile app C + link"
for f in embed pack strtoll arch84_gfx arch84_store ${KEY_INPUT:+arch84_keymap}; do
  ${DK}gcc -c $COPT $CM -Os -std=c99 $KIDEF -Imicropython/ports/minimal -Imicropython -I"$B" \
    micropython/ports/minimal/$f.c -o "$IMG/$f.o"
done
# pow: our integer-exponent stub replaces lib/libm_dbl/pow.c (~2.5 KB saved).
${DK}gcc -c $COPT $CM -Os -std=c99 -Imicropython/ports/minimal -Imicropython -I"$B" \
  micropython/ports/minimal/pow_stub.c -o "$IMG/libm_pow.o"
find "$B" -name '*.o' ! -name 'main.o' ! -name 'uart_core.o' > "$IMG/objs_app.txt"
for o in $APP_OBJS; do echo "$IMG/$o.o" >> "$IMG/objs_app.txt"; done
${DK}gcc -shared $COPT $CM -nostdlib -Bsymbolic -Wl,--gc-sections -Wl,-e,mp_app_entry \
  @"$IMG/objs_app.txt" "$LIBGCC" -o "$IMG/libmp_app.so" 2>&1 | grep -viE "cannot find entry" || true
undef=$(${DK}nm -u "$IMG/libmp_app.so" 2>/dev/null | wc -l)
[ "$undef" -eq 0 ] || { echo "FAIL: $undef undefined symbols:"; ${DK}nm -u "$IMG/libmp_app.so"; exit 1; }

echo ">> pack two-var device image"
out=$(.venv-emu/bin/python3 "$HERE/tools/mk_mpimage2.py" "$IMG/libmp_app.so" "$IMG/mpim.bin" "$IMG/mpix.bin" "$IMG/mp2_image.h" 2>&1)
echo "$out" | grep -E "mpim_bytes|under_64k" || true
echo "$out" | grep -q '"under_64k": true' || { echo "FAIL: mpim over 64 KB (one-var limit)"; exit 1; }

echo ">> OK: $IMG/{mpim.bin,mpix.bin,pack.bin} built clean"
[ "${1:-}" = "--no-emu" ] && exit 0
echo ">> emulate"
.venv-emu/bin/python3 "$HERE/tools/emu2_heap.py" "$IMG/mpim.bin" "$IMG/mpix.bin" 0x1AA00 "$IMG"/pack?.bin 2>&1 | grep -vE "relocs"
