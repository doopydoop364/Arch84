#!/usr/bin/env bash
# evoemu.sh DIR COMMAND...: the calculator of DIR, emulated on the PC (native/evoemu). Several can run at once, each in its own DIR.
#   start [FLASH [STATE]]   start it in the background (FLASH: DIR/flash)      ctl LINE   save F S | load F S | key NAME 1 | info | battery 0..8 | charger 1 | quit
#   run COMMAND...          run a tool against it (every tool that takes the calculator on the USB: tools/evo, send_build.sh, type.sh)
#   install [FLASH]         FLASH as evo-cli wrote it: EVOKER, our loader and the current build on it, up to the prompt (2 minutes);
#                           snapshot DIR/new.flash DIR/new.state for `start`. EVOKER_ONLY=DIR2: DIR2's evoker.flash is used, 45 s
#                           It waits for each screen until it is there, LIMIT seconds at most (180)
#   install2 [FLASH]        the same with EVOKER 2 (native/mpflash/tools/install_evoker2.py). Without FLASH: on the calculator that runs,
#                           over what is there. APPS: arguments for that tool instead of `--apps game2048`
# New flash: evo-cli provision TI84Evo_Bundle_7.1.0.4421.84b2 --flash-file FLASH (https://github.com/connerglover/ti84evo-emu)
WT=$(cd "$(dirname "$0")/.." && pwd); D=$(realpath -m "$1"); C=$2; shift 2; mkdir -p "$D"
case $C in
  start) F=${1:-$D/flash}; rm -f "$D/log"; [ ! -S "$D/ctl" ] || "$0" "$D" ctl quit > /dev/null 2>&1 || true     # (else the one before runs on, a whole core)
    setsid nohup "$WT/native/evoemu/target/release/evoemu" "$F" "$D/tty" "$D/ctl" "${SPEED:-4}" ${2:+"$2"} > "$D/log" 2>&1 < /dev/null &
    for _ in $(seq 50); do grep -q ready "$D/log" 2>/dev/null && exit 0; sleep 0.1; done; cat "$D/log"; exit 1;;
  ctl) python3 - "$D/ctl" "$*" <<'P'
import socket, sys
s = socket.socket(socket.AF_UNIX); s.settimeout(30); s.connect(sys.argv[1]); s.sendall(sys.argv[2].encode() + b"\n")
a = s.makefile().readline().strip(); print(a); sys.exit(a[:2] != "ok")
P
    ;;
  run) EVO_USB_SERIAL="$D/tty" ARCH84_USB_LOCK="$D/lock" ARCH84_BACKUPS="$D/backups" SHOTDIR="${SHOTDIR:-$D}" exec "$@";;       # (of the automatic backups only 10 stay: these must not push out those of a real one)
  install) export SHOTDIR=$D; M=$WT/native/mpflash/tools; E=${EVOKER_ONLY:-$D}; R="$0 $D run"; cd "$WT"; export SPEED=${SPEED:-12} LIMIT=${LIMIT:-180}
    if [ -z "$EVOKER_ONLY" ]; then
      "$0" "$D" start "$1" && $R bash -c ". $M/device.sh; wait_for any && fresh_calc_screen" && $R python3 $M/install_loader.py --install &&
      $R python3 native/evoemu/evoker.py && "$0" "$D" ctl save "$D/evoker.flash" "$D/evoker.state" || exit 1
    else "$0" "$D" start "$E/evoker.flash" "$E/evoker.state" || exit 1; fi
    $R bash -c ". $M/device.sh; wait_for any" && $R bash $M/send_build.sh && $R bash -c ". $M/device.sh; key 9 6; shot w; is w arch84 || key 9 3; wait_for prompt" &&
    "$0" "$D" ctl save "$D/new.flash" "$D/new.state";;
  install2) export SHOTDIR=$D; M=$WT/native/mpflash/tools; R="$0 $D run"; cd "$WT"; export SPEED=${SPEED:-8} LIMIT=${LIMIT:-180}
    I="$R python3 $M/install_evoker2.py --install --loader $D/mploader.evapp --backup $D"; A=${APPS---apps game2048}
    sh native/build2.sh "$D/mploader.evapp" && { [ -z "$1" ] || "$0" "$D" start "$1"; } && $I/before $A && $I/between &&      # (twice: also over itself. The first ENTER in the list can get lost)
    $R bash $M/send_build.sh && $R bash -c ". $M/device.sh; key 9 6; shot w; is w arch84 || key 9 3; wait_for prompt" && "$0" "$D" ctl save "$D/new.flash" "$D/new.state";;
  *) sed -n 2,10p "$0"; exit 2;;
esac
