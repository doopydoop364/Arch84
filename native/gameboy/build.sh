#!/usr/bin/env bash
# build.sh OUTDIR: gameboy.evapp, for EVOKER 2, and demo.gb, a game of our own to try it with. EVOKER2_SDK: a checkout of EVOKER 2 (it is copied, not changed).
set -e -o pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); SDK=${EVOKER2_SDK:-$HOME/ti84evo-emu-src/evoker2}
mkdir -p "$1"; OUT=$(cd "$1" && pwd); T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT
for d in api evoker; do cp -r "$SDK/$d" "$T/"; done
mkdir -p "$T/apps/gameboy/src"; cp "$HERE"/*.c "$HERE"/*.h "$T/apps/gameboy/src/"
cat > "$T/apps/gameboy/Makefile" <<'M'
NAME = gameboy
TITLE = GAMEBOY
DESCRIPTION = Game Boy games, no sound
ICON = 3c42425a5a42423c
USE_LIBC = 1
DIRECT_SCREEN = 1
HEAP_MIN = 0xE000
STACK_SIZE = 0x1000
CFLAGS = -Isrc -O2
include ../../api/project.mk
M
make -s -C "$T/apps/gameboy" | tail -n 2
cp "$T/apps/gameboy/bin/gameboy.evapp" "$OUT/"
python3 "$HERE/demo.py" "$OUT/demo.gb"
ls -l "$OUT" | tail -n +2
