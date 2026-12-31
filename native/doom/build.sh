#!/usr/bin/env bash
# build.sh DOOM1.WAD|--shareware OUTDIR [LEVELS]: EVOKER 2's Doom, small enough to live beside Arch84 (levels: 1,2,3). In OUTDIR: doom.evapp and DOOMA.bin...
# build.sh --engine OUTDIR: only doom.evapp, for the package `doom` (tools/mkevapp.py)
# EVOKER2_SDK: a checkout of EVOKER 2 (it is copied, not changed). No game data comes with Arch84. --shareware downloads the original file from
# Debian and checks it (anybody may pass that on, but only unchanged; so it is made smaller here, on your computer).
set -e -o pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); SDK=${EVOKER2_SDK:-$HOME/ti84evo-emu-src/evoker2}
mkdir -p "$2"; OUT=$(cd "$2" && pwd); T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT
case $1 in
--engine) WAD=;;
--shareware) WAD=$T/DOOM1.WAD; python3 - "$SDK/installer" "$WAD" <<'P'
import sys
sys.path.insert(0, sys.argv[1])
import install, types
data = install.download_wad(types.SimpleNamespace(begin=print, done=print))
open(sys.argv[2], "wb").write(data)
P
;;
*) WAD=$(realpath -e "$1");;
esac
for d in api apps evoker; do cp -r "$SDK/$d" "$T/"; done
patch -s -d "$T" -p1 < "$HERE/doom.patch"
make -s -C "$T/apps/doom" clean > /dev/null 2>&1 || true
make -s -C "$T/apps/doom" | tail -n 1
cp "$T/apps/doom/bin/doom.evapp" "$OUT/"
[ -n "$WAD" ] || exit 0
python3 "$HERE/trimwad.py" "$WAD" "$T/small.wad" --maps "${3:-1,2,3}" --walls "${WALLS:-1000}" --sprites "${SPRITES:-600}" --most "${MOST:-3}" --info "$T/apps/doom/src/info.c"
rm -f "$OUT"/DOOM?.bin
python3 "$T/apps/doom/mkwad.py" "$T/small.wad" "$OUT" | tail -n 1
