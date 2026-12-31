#!/usr/bin/env bash
# build.sh OUT PYTHON: the native module -> OUT/net.bin (part N of the Archive) and OUT/mod_sum.h (its length and SHA-256, for arch84_mod.c)
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); DK=/opt/devkitpro/devkitARM/bin/arm-none-eabi-; T=$(mktemp -d); trap 'rm -rf -- "$T"' EXIT
F="-fpic -msingle-pic-base -mpic-register=r9 -mno-pic-data-is-text-relative -fvisibility=hidden -mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft -Os -std=c99 -Wall -Wextra -Werror -ffreestanding -ffunction-sections"
${DK}gcc -c $F "$H/mod.c" -o "$T/mod.o"
${DK}gcc -shared $F -nostdlib -Wl,-Bsymbolic,--no-undefined,--no-warn-rwx-segments -Wl,-T,"$H/mod.ld" "$T/mod.o" -o "$T/mod.elf"
"$2" "$H/mk_mod.py" "$T/mod.elf" "$1/net.bin" "$1/mod_sum.h"
