#!/usr/bin/env bash
# evoemu.sh DIR COMMAND...: the calculator of DIR, emulated on the PC (native/evoemu). Several can run at once, each in its own DIR.
#   start [FLASH [STATE]]   start it in the background (FLASH: DIR/flash)      ctl LINE   save F S | load F S | key NAME 1 | info | quit
#   run COMMAND...          run a tool against it (every tool that takes the calculator on the USB: tools/evo, send_build.sh, type.sh)
# New flash: evo-cli provision TI84Evo_Bundle_7.1.0.4421.84b2 --flash-file FLASH (https://github.com/connerglover/ti84evo-emu)
WT=$(cd "$(dirname "$0")/.." && pwd); D=$(realpath -m "$1"); C=$2; shift 2; mkdir -p "$D"
case $C in
  start) F=${1:-$D/flash}; rm -f "$D/log"
    setsid nohup "$WT/native/evoemu/target/release/evoemu" "$F" "$D/tty" "$D/ctl" "${SPEED:-4}" ${2:+"$2"} > "$D/log" 2>&1 < /dev/null &
    for _ in $(seq 50); do grep -q ready "$D/log" 2>/dev/null && exit 0; sleep 0.1; done; cat "$D/log"; exit 1;;
  ctl) python3 - "$D/ctl" "$*" <<'P'
import socket, sys
s = socket.socket(socket.AF_UNIX); s.settimeout(30); s.connect(sys.argv[1]); s.sendall(sys.argv[2].encode() + b"\n")
a = s.makefile().readline().strip(); print(a); sys.exit(a[:2] != "ok")
P
    ;;
  run) EVO_USB_SERIAL="$D/tty" ARCH84_USB_LOCK="$D/lock" SHOTDIR="${SHOTDIR:-$D}" exec "$@";;
  *) sed -n 2,5p "$0"; exit 2;;
esac
