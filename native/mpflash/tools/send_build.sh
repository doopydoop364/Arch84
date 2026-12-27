#!/usr/bin/env bash
# send_build.sh [VAR...]: reboot, send these (default: the whole build), open EVOKER on MPLOADER. Takes 2 minutes and 400 KB of the Archive.
# Parts of different builds do not run together. Error DR = the OS began to clean the Archive: wait until its page is gone (never
# reboot meanwhile, files would be lost), then run this again with the parts that are missing.
set -e -o pipefail
. "$(dirname "$0")/device.sh"; cd "$WT"
shot now || true
! is now defrag || { echo "STOPPED: the calculator is cleaning its Archive, wait"; exit 1; }
fresh_calc_screen
[ $# -gt 0 ] || set -- mpim mpix mpip mpiq mpir mpis mpit mpiu
flock /tmp/arch84-usb.lock timeout 200 python3 native/mpflash/tools/store_mpvars.py --store "$@" | grep STORED
shot sent; is sent calc
bash native/mpflash/tools/open_loader.sh; echo READY
