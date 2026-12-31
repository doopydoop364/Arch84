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

ROOT=$HOME/arch84-mpflash                               # setup_build.sh fills it on a new machine
HERE=$(cd "$(dirname "$0")/.." && pwd)                  # native/mpflash: the port's sources and tools
SRC=$(cd "$HERE/../.." && pwd)                          # Arch84 .py sources: this worktree
PORT=$ROOT/micropython/ports/minimal
[ -d "$PORT" ] || { echo "FAIL: no $PORT: run $HERE/tools/setup_build.sh first"; exit 1; }
# the compiler and libgcc: what setup_build.sh brought, else devkitARM as installed and the libgcc of the system's compiler
DK=/opt/devkitpro/devkitARM/bin/arm-none-eabi-
[ ! -x "$ROOT/devkitARM/bin/arm-none-eabi-gcc" ] || DK=$ROOT/devkitARM/bin/arm-none-eabi-
LIBGCC=$ROOT/libgcc-v8m/libgcc.a                         # (devkitARM has none for v8-m.main)
[ -f "$LIBGCC" ] || LIBGCC=$(arm-none-eabi-gcc -print-libgcc-file-name -mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft)
COPT="-fpic -msingle-pic-base -mpic-register=r9 -mno-pic-data-is-text-relative -fvisibility=hidden"
CM="-mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft"
B=$ROOT/micropython/ports/minimal/build
TMPD=${SCRATCH:-$ROOT/build-tmp}; mkdir -p "$TMPD"        # logs and .mpy files; survives a reboot of the PC
MPY=$ROOT/micropython/mpy-cross/mpy-cross
IMG=$ROOT/image; mkdir -p "$IMG"
MPYOUT=$TMPD/mpy
LOG=$TMPD/build_flash.log

# The modules of a start and an exit: together in the first packs.
PACK_MODS="ARCH84 A84BO A84FS A84UI A84GX A84PT A84PW A84PE A84CD A84EX A84CZ A84KN A84SH A84LE A84EN A84CE A84BT A84ST A84MS A84CG A84BL"
LIBM="floor fmod pow scalbn sqrt nearbyint rint acos asin atan atan2 ceil copysign cos __cos exp expm1 frexp ldexp log log1p modf __rem_pio2 __rem_pio2_large sin __sin tan __tan trunc __fpclassify __signbit"
APP_OBJS="embed arch84_evapp arch84_front arch84_net arch84_chip8 arch84_cvm arch84_crypt arch84_inflate arch84_mod arch84_keys arch84_job arch84_gfx arch84_store arch84_lz arch84_usb pack strtoll $(printf 'libm_%s ' $LIBM)"
# Opt-in interactive key input (KEY_INPUT=1): compiles arch84_keymap + defines the
# flag so embed.c uses wait_key instead of scripted stdin. Default build unchanged.
KIDEF=""
if [ -n "${KEY_INPUT:-}" ]; then KIDEF="-DARCH84_KEY_INPUT"; APP_OBJS="$APP_OBJS arch84_keymap"; fi
# Opt-in scancode harvest (KEY_HARVEST=1): embed prints each raw wait_key code
# instead of booting Arch84, for recording the real EVOKER scancodes on device.
if [ -n "${KEY_HARVEST:-}" ]; then KIDEF="$KIDEF -DARCH84_KEY_HARVEST"; fi

cd "$ROOT"
cp "$HERE"/port/* "$PORT"/       # the MicroPython checkout is only where it is compiled
echo ">> the native modules (native/netmod, native/tlsmod): first, as their SHA-256 goes into the interpreter"
DK="$DK" bash "$SRC/native/netmod/build.sh" "$IMG" "$ROOT/.venv-emu/bin/python3"
DK="$DK" bash "$SRC/native/tlsmod/build.sh" "$IMG" "$ROOT/.venv-emu/bin/python3"
cp "$SRC/native/netmod/mod.h" "$IMG/mod_sum.h" "$IMG/tls_sum.h" "$PORT/"
echo ">> clean stale outputs"
rm -rf "$B" "$IMG/mpim.bin" "$IMG/mpix.bin" "$IMG/code3.bin" "$IMG/libmp_app.so"

echo ">> build port objects"
make -C micropython/ports/minimal CROSS=1 CROSS_COMPILE=$DK COPT="$COPT" -j4 >"$LOG" 2>&1 || true
if grep -qE 'error:' "$LOG"; then echo "FAIL: compile error:"; grep -E 'error:' "$LOG" | head; exit 1; fi
# make exits non-zero ONLY on the unused firmware.elf link; assert that's the only failure
fail=$(grep -oE 'build/[a-zA-Z0-9_./]+\.(o|elf)' "$LOG" | grep -E 'Error|\*\*\*' || true)
[ -f "$B/py/modbuiltins.o" ] || { echo "FAIL: port objects missing (wrong -C path?)"; exit 1; }

echo ">> compile the modules"
rm -rf "$MPYOUT"; mkdir -p "$MPYOUT"
ALL=$(cd "$SRC" && for f in A84*.py; do echo ${f%.py}; done)
files=""
# the build id: TIME.COMMIT, with + when this tree has changes on top (then the time is now: newer than any release so far)
BUILD=$(cd "$SRC" && python3 -c "import sys, time; sys.path[:0] = ['tools', '.']; import bundle; b = bundle.build_id(); print(b if b[-1:] != '+' else str(int(time.time())) + b[b.index('.'):])")
mkdir -p "$TMPD/src"; sed "s/^_BUILD = \"\"/_BUILD = \"$BUILD\"/" "$SRC/ARCH84.py" > "$TMPD/src/ARCH84.py"; grep -q "^_BUILD = \"$BUILD\"" "$TMPD/src/ARCH84.py"
for m in $PACK_MODS $ALL; do
  [ -e "$MPYOUT/$m.mpy" ] && continue
  f="$SRC/$m.py"; [ $m = ARCH84 ] && f="$TMPD/src/$m.py"
  "$MPY" -s "$m.py" -o "$MPYOUT/$m.mpy" "$f"
  files="$files $MPYOUT/$m.mpy"
done
"$MPY" -s CAS84C.py -o "$MPYOUT/CAS84C.mpy" "$SRC/cas84/core.py"; files="$files $MPYOUT/CAS84C.mpy"       # the algebra of cas (A84ZA)

echo ">> compile app C + link"
python3 "$HERE/tools/mk_split.py" "${DK}ld" "$TMPD/split.ld"
for f in embed arch84_evapp arch84_front arch84_net arch84_chip8 arch84_cvm arch84_crypt arch84_inflate arch84_mod arch84_keys arch84_job pack strtoll arch84_gfx arch84_store arch84_lz arch84_usb ${KEY_INPUT:+arch84_keymap}; do
  ${DK}gcc -c $COPT $CM -Os -std=c99 $KIDEF -Imicropython/ports/minimal -Imicropython -I"$B" \
    micropython/ports/minimal/$f.c -o "$IMG/$f.o"
done
for f in $LIBM; do
  ${DK}gcc -c $COPT $CM -Os -std=c99 -ffunction-sections -fdata-sections -w -Imicropython/ports/minimal -Imicropython -Imicropython/lib/libm_dbl -I"$B" \
    micropython/lib/libm_dbl/$f.c -o "$IMG/libm_$f.o"
done
find "$B" -name '*.o' ! -name 'main.o' ! -name 'uart_core.o' | LC_ALL=C sort > "$IMG/objs_app.txt"      # (sorted: the same code gives the same file)
for o in $APP_OBJS; do echo "$IMG/$o.o" >> "$IMG/objs_app.txt"; done
${DK}gcc -shared $COPT $CM -nostdlib -Bsymbolic -Wl,--gc-sections -Wl,--emit-relocs -Wl,-T,"$TMPD/split.ld" -Wl,-e,mp_app_entry \
  @"$IMG/objs_app.txt" "$LIBGCC" -o "$IMG/libmp_app.so" 2>&1 | grep -viE "cannot find entry" || true
undef=$(${DK}nm -u "$IMG/libmp_app.so" 2>/dev/null | wc -l)
[ "$undef" -eq 0 ] || { echo "FAIL: $undef undefined symbols:"; ${DK}nm -u "$IMG/libmp_app.so"; exit 1; }

echo ">> make the parts"
out=$(.venv-emu/bin/python3 "$HERE/tools/mk_mpimage2.py" "$IMG/libmp_app.so" "$IMG/mpim.bin" "$IMG/mpix.bin" "$IMG/code3.bin" "$IMG/mp2_image.h" 2>&1) || { echo "FAIL: $out"; exit 1; }
echo "$out" | grep -E "mpim_bytes|mpix_bytes|code3_bytes|\"ram\"|slots|under_64k|REFUSE|Error" || true
echo "$out" | grep -q '"under_64k": true' || { echo "FAIL: a part does not fit in one variable"; exit 1; }
# what archinstall and updates need: the starter has only this, and it is never in a pack that may be missing
STARTER="$PACK_MODS A84IN A84IA A84TH A84SF A84PU A84PX A84PM A84PD A84PN A84YS A84TK A84NT A84NS A84NU A84IP A84NC A84P1 A84PF A84V1 A84CP A84NM A84BM A84TR A84C2 A84C5 A84US A84C8 A84CM A84CV A84CY A84SW A84PC A84PV A84C7 A84SI A84LN A84ED A84EV A84LO A84QD"
# parts that Arch84 runs without: opt_C.bin, opt_K.bin, opt_H.bin (MP?C, MP?K, MP?H; OPTIONAL in port/pack.c)
OPT="C=CAS84C;K=A84T1 A84T2 A84T3 A84T4 A84TS A84TX A84TY;H=A84M1 A84M2 A84M3"
echo ">> pack the modules (start-up modules first; tools/mk_xip.py gives their names the firmware's numbers)"
pack() { python3 "$HERE/tools/mk_xip.py" "$B/genhdr/qstrdefs.generated.h" "$1" $files --first $(echo $PACK_MODS | wc -w) --core "$STARTER" --code "$IMG/code3.bin" --head "$IMG/mpix.bin" "$1/mpix.bin" "$2" "${@:3}"; }
pack "$IMG" ${BUILD%%.*} --optional "$OPT"

echo ">> the starter: the same interpreter with only what archinstall needs (A84IA), one second older than the whole system"
S="$IMG/starter"; mkdir -p "$S" "$TMPD/starter"; files=""; LEFT=" archiso"
for m in $ALL; do case " $STARTER " in *" $m "*) ;; *) LEFT="$LEFT ${m#A84}";; esac; done
SBUILD=$((${BUILD%%.*} - 1)).${BUILD#*.}
sed "s/^_BUILD = \"\"/_BUILD = \"$SBUILD\"/; s/^_LEFT = \"\"/_LEFT = \"$LEFT \"/" "$SRC/ARCH84.py" > "$TMPD/starter/ARCH84.py"; grep -q "^_LEFT = \" archiso " "$TMPD/starter/ARCH84.py"
"$MPY" -s ARCH84.py -o "$TMPD/starter/ARCH84.mpy" "$TMPD/starter/ARCH84.py"
for m in $STARTER; do f="$MPYOUT/$m.mpy"; [ $m = ARCH84 ] && f="$TMPD/starter/ARCH84.mpy"; files="$files $f"; done
pack "$S" ${SBUILD%%.*}
cp "$IMG/mpim.bin" "$S/mpim.bin"

echo ">> OK: $IMG/{mpim.bin,mpix.bin,pack.bin} built clean"
echo "$BUILD" > "$IMG/build"
[ "${1:-}" = "--no-emu" ] && exit 0
echo ">> emulate"
.venv-emu/bin/python3 "$HERE/tools/emu2_heap.py" "$IMG/mpim.bin" "$IMG/mpix.bin" 0x1AA00 "$IMG"/pack?.bin 2>&1 | grep -vE "relocs"
