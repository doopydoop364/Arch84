#!/usr/bin/env bash
# Arch84 for a browser (web.c): bash native/web/build.sh OUT -> OUT/arch84.wasm, OUT/packs.bin
# Needs Clang with WebAssembly and wasm-ld, and what native/mpflash/tools/build_flash.sh has just built: the names and the modules are the same.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); PORT=$HERE/../mpflash/port; MP=$HOME/arch84-mpflash/micropython; IMG=$HOME/arch84-mpflash/image
B=$MP/ports/minimal/build; MPY=$HOME/arch84-mpflash/build-tmp/mpy
OUT=$(mkdir -p "$1" && cd "$1" && pwd); O=$OUT/obj; mkdir -p "$O"
[ -f "$B/genhdr/qstrdefs.generated.h" ] || { echo "FAIL: run native/mpflash/tools/build_flash.sh first"; exit 1; }
STACK=$((768 * 1024))
# (the first kind of exceptions, which every browser since 2022 has; -wasm-use-legacy-eh=false gives the new one)
JUMP="-mexception-handling -mllvm -wasm-enable-sjlj "
C="--target=wasm32 -mbulk-memory $JUMP -std=gnu11 -DARCH84_WEB -DARCH84_KEY_INPUT -DNDEBUG -DWEB_STACK=$((STACK - 256 * 1024)) -D__IEEE_LITTLE_ENDIAN -D_LDBL_EQ_DBL -ffunction-sections -fno-builtin -w"
INC="-I$HERE/include -I$PORT -I$MP/ports/minimal -I$MP -I$MP/lib/libm_dbl -I$B -isystem /opt/devkitpro/devkitARM/arm-none-eabi/include"
one() {  # SOURCE OPTIMIZATION
  local o="$O/$(basename "${1%.c}").o"
  clang $C $INC ${2//plain/$PLAIN} -c "$1" -o "$o" || exit 1
}
# plain: see gc_collect in web.c. Variables stay in memory, as with -O0, but -O0 also gives each value in between a local of its own: 2119 in
# mp_execute_bytecode, and Safari's stack was full before the prompt came. MicroPython counts on addresses that wrap around (fastn[-unum]).
PLAIN="-O1 -Xclang -disable-llvm-passes -fwrapv -fwrapv-pointer"
export -f one; export O C INC PLAIN
# What never holds an object of Python can be fast
{ sed -n 's|.*/minimal/build/\(.*\)\.o|\1|p' "$IMG/objs_app.txt" | sed "s|^|$MP/|; s|\$|.c plain|"
  sed -n "s|.*/libm_\(.*\)\.o|$MP/lib/libm_dbl/\1.c -O2|p" "$IMG/objs_app.txt" | grep -vE "/(floor|ceil|trunc|rint|nearbyint|sqrt|copysign|__fpclassify|__signbit).c "
  for f in arch84_front arch84_net arch84_chip8 arch84_cvm arch84_gfx arch84_lz pack strtoll; do echo "$PORT/$f.c plain"; done
  echo "$HERE/web.c plain"; echo "$HERE/jump.c -O2"; echo "$HERE/math.c -O2"; } > "$OUT/list"
rm -f "$O"/*.o
python3 "$HERE/mk_font.py"
xargs -P 4 -L 1 bash -c 'one "$0" "$1"' < "$OUT/list"
echo __c_longjmp > "$OUT/undefined"
wasm-ld --no-entry --allow-undefined-file="$OUT/undefined" --gc-sections -z stack-size=$STACK --stack-first --export=__stack_pointer --max-memory=134217728 "$O"/*.o -o "$OUT/arch84.wasm"
rm -rf "$OUT/p"; mkdir "$OUT/p"
python3 "$HERE/../mpflash/tools/mk_xip.py" "$B/genhdr/qstrdefs.generated.h" "$OUT/p" "$MPY"/*.mpy --first 0
# info.json: which build, and the keys, from the tables of tools/type.py and A84UI.py
(cd "$HERE/../.." && python3 - "$(cat "$IMG/build")" "$(ls "$OUT/p"/pack?.bin | wc -l)" > "$OUT/info.json") <<'P'
import importlib.util, json, sys
sys.path[:0] = ["tools", "."]
import A84UI
spec = importlib.util.spec_from_file_location("typing_", "tools/type.py")       # (type and typing are taken)
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
keys = {c: [t.GK2CSC[k] for k in t.plan("{{" if c == "{" else c)] for c in map(chr, range(32, 127))}
pad = {k: [c] + [d.get(k) or "" for d in (A84UI.NORM, A84UI.ALPHA, A84UI.SEC)] for k, c in t.GK2CSC.items()}
print(json.dumps({"build": sys.argv[1], "packs": int(sys.argv[2]), "keys": keys, "pad": pad}, separators=(",", ":")))
P
[ -z "${DEMO:-}" ] && { echo ">> OK: $OUT"; exit 0; }
# DEMO=1: into the page too. first.json is a calculator that was used a moment: with a date, and a file to look at. (Two days ago: a clock
# that is before the moment when it was set counts as lost, and it is earlier elsewhere)
D=$HERE/../../progress/demo
rm -f "$OUT/lists.json"
EARLIER=172800 node "$HERE/test.mjs" "$OUT" "date -s '$(date -d '2 days ago' '+%Y-%m-%d %H:%M:%S')'" "echo 'Hello! This is a real Arch84: change this file with edit, or write a program with it and run it with python.' > hello.txt" "sync" "clear"
rm -f "$D"/pack*.bin
cp "$OUT/arch84.wasm" "$OUT/info.json" "$OUT/p"/pack?.bin "$D/"
cp "$OUT/lists.json" "$D/first.json"
echo ">> OK: $D"
