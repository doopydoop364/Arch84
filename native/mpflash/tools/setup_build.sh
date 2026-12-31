#!/usr/bin/env bash
# Everything build_flash.sh needs, on any x86-64 Linux with glibc 2.36 or newer (Ubuntu 24.04, Debian 12, Arch, Fedora 40).
# No root; it all goes to ~/arch84-mpflash (900 MB, 280 MB to download). Safe to run again: only what is missing or outdated is made.
# What is there and not from this script (a checkout or a venv of your own) is used, never changed.
#
#   bash native/mpflash/tools/setup_build.sh
#   KEY_INPUT=1 bash native/mpflash/tools/build_flash.sh --no-emu
#
# Each download has its version and SHA-256 here. With these, commit fe22e47 gives the released 0.0.9, byte for byte.
#   MicroPython 1.13   from its repository, with our patch; mpy-cross and the libm files (lib/libm_dbl) are built from it
#   devkitARM          GCC 16.1.0, as devkitPro publishes it in its image on Docker Hub (devkitpro/devkitarm:20260610: the layer with
#                      /opt/devkitpro; Docker is not needed). Their package server keeps no old versions
#   libgcc for v8-m.main, which devkitARM lacks: from Ubuntu's gcc-arm-none-eabi. The build uses nothing else of that compiler
#   pyelftools         from PyPI
# Not here: unicorn, for build_flash.sh without --no-emu and the test_*.py beside this file (.venv-emu/bin/python3 needs it).
set -euo pipefail

MP_COMMIT=b0932fcf2e2f9a81abf7737ed4b2573bd9ad4a49       # the tag v1.13
MP_SHA=807dd432de0badde6e601d2a664370ecd30b791dd0d34fe1d84c32220f5262fd         # of `git archive`
DK_SHA=3c5026e520aeec9e208399f6d0a62098d5ee4c13d8cca97cdb9adbc6bb56a1c0
GCC_URL=https://archive.ubuntu.com/ubuntu/pool/universe/g/gcc-arm-none-eabi/gcc-arm-none-eabi_13.2.rel1-2_amd64.deb
GCC_SHA=519a5d0e5292a4b4861f69ae96e8918149bfd1646072ca53451ccfb8c5a91948
ELF_URL=https://files.pythonhosted.org/packages/py3/p/pyelftools/pyelftools-0.33-py3-none-any.whl
ELF_SHA=f215ad5f47d3f1373a21496a6c9e0707c622840d0622f23ff7ce08678b020036

ROOT=$HOME/arch84-mpflash
PATCH=$(cd "$(dirname "$0")/.." && pwd)/micropython-1.13-py.patch
die() { echo "STOPPED: $*" >&2; exit 1; }

[ "$(uname -sm)" = "Linux x86_64" ] || die "the pinned compiler is for x86-64 Linux, this is $(uname -sm)"
missing=""
for t in git curl python3 make gcc ar tar gzip zstd sha256sum; do command -v $t >/dev/null || missing="$missing $t"; done
[ -z "$missing" ] || die "install these first:$missing
  Debian, Ubuntu: apt install git curl ca-certificates python3 make gcc libc6-dev zstd
  Arch: pacman -S git curl python make gcc zstd        Fedora: dnf install git curl python3 make gcc zstd"

mkdir -p "$ROOT"
W=$(mktemp -d "$ROOT/setup.XXXXXX"); trap 'rm -rf -- "$W"' EXIT      # (here, so that a finished part only has to be renamed)

get() {     # get FILE SHA256 URL [curl options]
  echo ">> $1"
  local n     # a server can stall for half an hour: below 50 KB/s for 20 s it is asked again, and goes on where it stopped
  for n in 1 2 3 4 5 6; do
    curl -fsSL --retry 3 --speed-limit 50000 --speed-time "${STALL:-20}" -C - -o "$W/$1" "${@:4}" "$3" && break
    case $? in 33|36) rm -f -- "$W/$1";; esac       # (it cannot go on in the middle: from the beginning)
    [ $n -lt 6 ] || die "cannot download $3"
    sleep $n
  done
  echo "$2  $W/$1" | sha256sum -c --quiet - >/dev/null 2>&1 || die "$1 is not the file it should be (SHA-256), nothing of it is used: $3"
}

have() { [ "$(cat "$ROOT/$1/.arch84-setup" 2>/dev/null)" = "$2" ]; }     # made by this script, and from this version

put() {     # put DIR NAME VERSION: a finished DIR becomes ROOT/NAME
  [ ! -e "$ROOT/$2" ] || [ -f "$ROOT/$2/.arch84-setup" ] || die "$ROOT/$2 is there and not from this script: move it away first"
  echo "$3" > "$1/.arch84-setup"
  [ ! -e "$ROOT/$2" ] || mv "$ROOT/$2" "$W/old-$2"
  mv "$1" "$ROOT/$2"
}

# 1. devkitARM
if ! have devkitARM "$DK_SHA"; then
  token=$(curl -fsSL --retry 3 "https://auth.docker.io/token?service=registry.docker.io&scope=repository:devkitpro/devkitarm:pull" |
          python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])') || die "Docker Hub gives no access"
  get devkitARM.tgz $DK_SHA "https://registry-1.docker.io/v2/devkitpro/devkitarm/blobs/sha256:$DK_SHA" -H "Authorization: Bearer $token"
  tar xzf "$W/devkitARM.tgz" -C "$W" --no-same-owner opt/devkitpro/devkitARM
  rm "$W/devkitARM.tgz"
  put "$W/opt/devkitpro/devkitARM" devkitARM $DK_SHA
fi
echo 'int f(void) { return 1; }' > "$W/t.c"
"$ROOT/devkitARM/bin/arm-none-eabi-gcc" -c "$W/t.c" -o "$W/t.o" || die "devkitARM does not run here (it needs glibc 2.36 or newer)"

# 2. libgcc for v8-m.main
if ! have libgcc-v8m "$GCC_SHA"; then
  get gcc-arm-none-eabi.deb $GCC_SHA $GCC_URL
  mkdir "$W/libgcc"
  ar p "$W/gcc-arm-none-eabi.deb" data.tar.zst | zstd -dc |
    tar xOf - ./usr/lib/gcc/arm-none-eabi/13.2.1/thumb/v8-m.main/nofp/libgcc.a > "$W/libgcc/libgcc.a"
  [ -s "$W/libgcc/libgcc.a" ] || die "no libgcc.a in the package"
  put "$W/libgcc" libgcc-v8m $GCC_SHA
fi

# 3. MicroPython 1.13 with our patch, and its compiler (again when the patch has changed: else modules are built with the old one)
want="$MP_COMMIT $(sha256sum < "$PATCH" | cut -c1-64)"
if [ -e "$ROOT/micropython" ] && [ ! -f "$ROOT/micropython/.arch84-setup" ]; then
  (cd "$ROOT/micropython" && git apply -R --check "$PATCH" 2>/dev/null && [ -x mpy-cross/mpy-cross ]) ||
    die "$ROOT/micropython is not from this script, and lacks our patch as it is now or mpy-cross: move it away and run this again"
  echo ">> micropython: your own checkout, left as it is"
elif ! have micropython "$want" || [ ! -x "$ROOT/micropython/mpy-cross/mpy-cross" ]; then
  echo ">> micropython"
  M=$W/micropython
  git init -q "$M"
  git -C "$M" fetch -q --depth 1 https://github.com/micropython/micropython $MP_COMMIT || die "cannot download MicroPython"
  sum=$(git -C "$M" -c core.autocrlf=false -c tar.umask=0002 archive --format=tar $MP_COMMIT | sha256sum | cut -c1-64)
  [ "$sum" = $MP_SHA ] || die "MicroPython is not what it should be (SHA-256), nothing of it is used"
  git -C "$M" -c core.autocrlf=false -c advice.detachedHead=false checkout -q $MP_COMMIT
  (cd "$M" && git apply "$PATCH")
  make -C "$M/mpy-cross" -j"$(nproc)" CWARN="-Wall" CFLAGS_EXTRA="-Wno-error" > "$ROOT/mpy-cross.log" 2>&1 || { tail -n 20 "$ROOT/mpy-cross.log"; die "mpy-cross"; }
  put "$M" micropython "$want"
fi

# 4. a Python of its own with pyelftools (no pip: Debian's python3 comes without)
PY=$ROOT/.venv-emu/bin/python3
[ -x "$PY" ] || python3 -m venv --without-pip "$ROOT/.venv-emu"
if ! "$PY" -c 'import elftools' 2>/dev/null; then
  get pyelftools.whl $ELF_SHA $ELF_URL
  python3 -m zipfile -e "$W/pyelftools.whl" "$("$PY" -c 'import site; print(site.getsitepackages()[0])')"
  "$PY" -c 'import elftools'
fi

echo ">> ready: KEY_INPUT=1 bash native/mpflash/tools/build_flash.sh --no-emu"
