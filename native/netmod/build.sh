#!/usr/bin/env bash
# [DK=.../arm-none-eabi-] build.sh OUT PYTHON: the native module -> OUT/net.bin (part N of the Archive) and OUT/mod_sum.h (its length and SHA-256, for arch84_mod.c)
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); DK=${DK:-/opt/devkitpro/devkitARM/bin/arm-none-eabi-}; T=$(mktemp -d); trap 'rm -rf -- "$T"' EXIT; cd "$H"
F="-fpic -msingle-pic-base -mpic-register=r9 -mno-pic-data-is-text-relative -fvisibility=hidden -mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft -Os -std=c99 -ffreestanding -ffunction-sections -fdata-sections -fno-tree-loop-distribute-patterns -I. -isystem lwip/include"
for f in mod net talk link wall pair ssh sha256 remote lib; do ${DK}gcc -c $F -Wall -Wextra -Werror $f.c -o "$T/$f.o"; done
for f in monocypher/*.c; do ${DK}gcc -c $F -DBLAKE2_NO_UNROLLING -w $f -o "$T/$(basename $f .c).o"; done
for f in $(find lwip/core -name '*.c' | LC_ALL=C sort); do ${DK}gcc -c $F -w "$f" -o "$T/lw_$(basename "$f" .c).o"; done
${DK}gcc -shared $F -nostdlib -Wl,-Bsymbolic,--no-undefined,--no-warn-rwx-segments,--gc-sections -Wl,-T,mod.ld "$T/mod.o" $(ls "$T"/*.o | grep -v '/mod.o$' | LC_ALL=C sort) -o "$T/mod.elf"
"$2" mk_mod.py "$T/mod.elf" "$1/net.bin" "$1/mod_sum.h"
${DK}size "$T/mod.elf" | tail -1
