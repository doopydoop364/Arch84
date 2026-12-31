#!/usr/bin/env bash
# send_build.sh [VAR...]: reboot, send these (default: the whole build), open EVOKER on ARCH84. Takes 2 minutes and 400 KB of the Archive.
# Parts of different builds do not run together. Error DR = the OS began to clean the Archive: this waits until its page is gone (never
# reboot meanwhile, files would be lost), then sends that part again.
set -e -o pipefail
. "$(dirname "$0")/device.sh"; cd "$WT"
shot now || true
! is now defrag || { echo "STOPPED: the calculator is cleaning its Archive, wait"; exit 1; }
fresh_calc_screen
[ $# -gt 0 ] || {
  set -- mpim mpix; I=${IMAGE_DIR:-$HOME/arch84-mpflash/image}
  for p in "$I"/pack[0-9].bin; do n=${p##*/pack}; set -- "$@" "mpi$(printf %s pqrstuvwyz | cut -c $((${n%.bin} + 1)))"; done
  for p in "$I"/opt_?.bin; do [ ! -f "$p" ] || { n=${p%.bin}; set -- "$@" "mpi$(printf %s "${n##*_}" | tr A-Z a-z)"; }; done
  [ ! -f "$I/net.bin" ] || set -- "$@" mpin
  [ ! -f "$I/tls.bin" ] || set -- "$@" mpil
}
for v in "$@"; do
  for try in 1 2 3; do
    out=$(flock "${ARCH84_USB_LOCK:-/tmp/arch84-usb.lock}" timeout 200 python3 native/mpflash/tools/store_mpvars.py --store "$v" 2>&1) && { echo "$out" | grep STORED; continue 2; }
    echo "$out" | grep -q "DR (" || { echo "$out" | tail -3; exit 1; }
    echo "$v: the calculator cleans its Archive, waiting"        # (error DR; the page is gone after about 30 s)
    sleep 8; TRIES=100 wait_for calc
  done
  exit 1
done
shot sent; is sent calc
bash native/mpflash/tools/open_loader.sh; echo READY
