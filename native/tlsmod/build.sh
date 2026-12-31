#!/usr/bin/env bash
# [DK=.../arm-none-eabi-] [TEST_ROOTS=FILE.h] build.sh OUT PYTHON: the module for TLS -> OUT/tls.bin (part L of the Archive) and OUT/tls_sum.h. As native/netmod/build.sh does it, whose loader and helpers it uses
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); DK=${DK:-/opt/devkitpro/devkitARM/bin/arm-none-eabi-}; T=$(mktemp -d); trap 'rm -rf -- "$T"' EXIT; cd "$H"
F="-fpic -msingle-pic-base -mpic-register=r9 -mno-pic-data-is-text-relative -fvisibility=hidden -mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft -Os -std=c99 -ffreestanding -ffunction-sections -fdata-sections -fno-tree-loop-distribute-patterns -DBR_USE_UNIX_TIME=0"
R=(); [ -z "${TEST_ROOTS:-}" ] || R=(-DROOTS_H="\"$TEST_ROOTS\"")       # (only test_tlsmod.py)
for f in tmod tls cert; do ${DK}gcc -c $F "${R[@]}" -Wall -Wextra -Werror -isystem bearssl/inc $f.c -o "$T/$f.o"; done
for f in sha256 lib; do ${DK}gcc -c $F -Wall -Wextra -Werror ../netmod/$f.c -o "$T/$f.o"; done
for f in bearssl/*.c; do ${DK}gcc -c $F -Ibearssl/inc -w $f -o "$T/b_$(basename $f .c).o"; done
${DK}gcc -c $F -DBLAKE2_NO_UNROLLING -w ../netmod/monocypher/monocypher.c -o "$T/monocypher.o"
${DK}gcc -shared $F -nostdlib -Wl,-Bsymbolic,--no-undefined,--no-warn-rwx-segments,--gc-sections -Wl,-T,../netmod/mod.ld "$T/tmod.o" $(ls "$T"/*.o | grep -v '/tmod.o$' | LC_ALL=C sort) -o "$T/mod.elf"
"$2" ../netmod/mk_mod.py "$T/mod.elf" "$1/tls.bin" "$1/tls_sum.h" L TLS
${DK}size "$T/mod.elf" | tail -1
