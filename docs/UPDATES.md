# Packages and updates: the design

Decided 2026-12-22. Two kinds of things are updated, and they take different ways.

## Apps: ordinary packages (`.ar84`)
A program is a Python file in `/usr/bin` that starts with `#!/usr/bin/python`; `python` runs it with `exec`. It lives in the
Arch84 filesystem, so pacman installs, upgrades and removes it without USB transfers, and it is no extra program on the
calculator (each of those seems to slow every load). The PC bridge only downloads the file.

`.ar84` stays version 1. Settings files need no header line: edited files under /etc and /home are kept already (`.pacnew`,
`.pacsave`). New header lines (pacman before 2026-12-23 refuses them; from then on unknown ones are ignored):
* `needs 30000` - free bytes the program needs to run (in the index, for lists of packages)
* `groups games` - so `pacman -S games` installs them all
* `depends arch84>=0.0.8` - the running system counts as an installed package. Apps use its insides (`sh.term.td`), and packages
  are upgraded before the system, which may then be declined.
* `provides` / `conflicts` - left out until something needs them

The index gets its final layout at the same time: `ARCH84-REPO 2`, tab separated: name, version, file, size, sum, depends, groups,
needs, commands (what is in /usr/bin, for `pacman -F`), desc, SHA-256 of the file (since 2026-12-30: the bridge refuses a package that is not the one named there). Rows may get more fields at the end; readers ignore those. The old
index (`ARCH84-REPO 1`, 7 fields) stays published beside it for systems that do not know the new one.

## The system: `pacman -Syu` with the PC
Python on the calculator cannot write programs, and a USB transfer closes Arch84. So the PC does it (`A84PU.py` on the
calculator, `OP_UPDATE` in `tools/a84bridge.py`, `tools/a84update.py`):
1. The package index has a line for the system in each channel: `arch84`, version, build, size, channel. No extra download. The
   build is `TIME.COMMIT` of the commit; the launcher carries it (`uname -v`).
2. `-Su` upgrades the packages; when some would have to be downloaded and a newer build is offered, they wait for it (it brings
   them, `pacman -Su` afterwards). When pacman has left the memory, a newer build is offered: `save, close and update? [Y/n]`.
3. It saves. If saving fails, it stops there. Nothing else has changed.
4. It sends UPDATE + channel + build to the bridge. The PC downloads the release and checks its signature BEFORE it answers ok. On
   any error Arch84 stays open and says why.
5. Arch84 closes. The PC recognises the screen before every key, goes to the home screen, sends only programs that differ, the
   launcher last, and starts Arch84 again.

## Parts of the system: `pacman -S gawk`, `pacman -R gawk`
Arch84 itself is made of packages (`A84YS.py`, `pacman -Q`). The manifest of a release says which programs belong to which part. When a
part is added or taken away, the calculator asks for the same build again with the names of all parts it does not want
(`CHANNEL BUILD bc,gawk`), and so does every later `pacman -Syu`. The computer then sends only what is missing and writes the choice into
the launcher (`_LEFT`), which goes last. Programs of a removed part stay in the
Archive until they are deleted there; Arch84 no longer looks at them. `a84update.py --file`, `--back` and `deploy.py` install all parts.

## Arch84 in flash (the native build)
`sudo pacman -Syu` downloads the new version while Arch84 goes on running, `reboot` starts it. Only Arch84 starts again, not the calculator.
- Arch84 is 10 parts (`MPIM`, `MPIX`, `MPIP`...) of up to 65,000 bytes in the Archive: two of code, one with only code in the last pack, the modules. About 1.5 KB are left in
  the 8 packs (2026-12-30, 64,800 bytes each).
- **Packs 9 and 10** are `MPIY` and `MPIZ`. The loader does not know them (X, the ninth letter, is the header), so the interpreter finds them itself (`port/pack.c`), and starts
  without them if they are missing: then only their commands are. What starting and updating need is never in them (`mk_xip.py --core`).
  **An Arch84 from before 2026-12-30 refuses a list with Y or Z** and stays as it is. So first a release with 8 packs has to be stable and installed, which brings the new updater;
  until then `a84nrelease.py` refuses more than 8 (`--many-packs`). Every pack is 64 KB of the Archive, twice during an update.
- **Optional parts** (`cas`, `man-db`, `selftest`): packs of their own, `MPIC`, `MPIH`, `MPIK`, whose code also runs where it lies. `pacman -S` and `-R` change them in the
  running system, at the next prompt; no restart. Arch84 starts without them, and leaves out one that is damaged or of another version (`arch84_optional` in `port/pack.c`).
  They are listed in `sys/BUILD/opt/parts`, signed on its own, because updaters before them refuse a list with names they do not know. So after an update by
  such an older one they are missing: `pacman -Syu` once more brings them. `/var/lib/pacman/without` names those that are not wanted. Which modules: `OPT` in `build_flash.sh`.
- **`network`** is an optional part as well, `MPIN`: no pack but C code (`native/netmod`), which belongs to one build. Its list is `sys/BUILD/net/parts`: updaters until 2026-12-30 refuse one in `opt/`
  with an N. A version without that list installs too, with a warning.
- There are two sets of names, `MPI?` and `MQI?`: the new
  version is written to the set that does not run, `?X` last, which makes it whole. A pulled cable leaves the running version as it was; `-Syu` again goes on.
- A part that did not change is copied from the running version. A small change is 2 of 8 parts (126 KB of 498, 24 s); a new name in the code
  gives new numbers to the others, and then most parts change (38 s).
- The loader starts the newest whole set, the other one if that is damaged. The old set is given up after the first good session of the new one.
- Space: about 570 KB must be free. The Archive gives space back only when it is cleaned: the loader asks at the start when little is left (ENTER; keep the cable in). EVOKER 2 does the cleaning after our app has ended and then shows its list.
- `<site>/arch84/sys/BUILD/parts` lists the parts with their sums, signed; the bridge checks the signature and SHA-256, the calculator its own sum.
- To release: commit, `KEY_INPUT=1 bash native/mpflash/tools/build_flash.sh --no-emu`, `python3 tools/a84nrelease.py --publish`.
- The loader itself (the app ARCH84 in EVOKER 2, `MPLOADER` in EVOKER 1) is not updated this way: `native/mpflash/tools/install_evoker2.py --install`, or `install_loader.py --install` with EVOKER 1.2.1.

## An empty calculator, Arch84 in flash: the live system
1. `python3 native/mpflash/tools/install_evoker2.py --install` (EVOKER 2 and our app, once; with EVOKER 1.2.1: `install_loader.py --install`), then
   `IMAGE_DIR=~/arch84-mpflash/image/starter bash native/mpflash/tools/send_build.sh` (`build_flash.sh` makes it beside the whole system).
2. At `root@archiso ~ #`: `archinstall` (Packages: Standard has the optional parts, Minimal only the core), or by hand `pacstrap /mnt base [PACKAGE...]` (`base` is the core), `genfstab -U /mnt >> /mnt/etc/fstab`, `arch-chroot /mnt`
   (host name, `theme`, `timedatectl set-timezone UTC-5`), `exit`, `reboot`.
3. It downloads the newest release beside itself as `pacman -Syu` does. The live system is given up after the first good session of the new one.
The files are the same in both, so `/mnt` is a link to `/`. The live system is one second older than the release built with it.

## An empty calculator, the older build of programs: the starter and `archinstall`
(Frozen since 2026-12-30: use the branch `ti-python-app`.)

Like the USB stick of Arch: a very small Arch84 (9 programs, about 115 KB) that can start, save and run `archinstall`.
1. Set up the PC side once: `python3 tools/install_bridge.py`. The PC must keep a release (`python3 tools/a84update.py --status`).
2. Calculator plugged in, at its home screen: `python3 tools/a84update.py --starter`. (`--starter FOLDER` writes the programs to a
   folder instead, to send them with TI Connect CE; the bridge is still needed for step 3.)
3. At `root@archiso ~ #` type `archinstall`: host name, packages (Standard is chosen), extras (snake, notes ...; installed at the first start), Install. The PC sends the rest.
The starter is the same release with nearly all left out, so nothing of it is wasted. A pulled cable leaves the starter working: `archinstall` again.
It refuses a calculator that has Arch84 already: `archinstall` works there too, and keeps the files.

## Pulled cable, or a bad release
* `ARC84BAK` in the Archive is a copy of the launcher, for a RAM clear (docs/RAM_CLEAR.md). Both use the same programs.
* The PC first puts a few lines in the place of both, `Update not finished. Plug in the PC and run there tools/a84update.py --finish`.
  Then the programs that differ, then the copy, and `ARCH84` LAST. Wherever it stops, a launcher that is there has all of its
  programs; old and new ones never start together (`emu/updtest.py` stops after every program). **So a cable pulled during an
  update means no Arch84 until the PC has finished it.** The files are not touched. (Until 2026-12-24 a second copy of all
  programs started then. Those 118 programs made every load slower: a start took 67 s instead of 46.)
* A new version that does not reach its prompt: the PC sends the release before it again, if that was what ran. After a build
  from `deploy.py` there is none; then the lines above stay, and `--back` or `deploy.py` sends a version.
* The PC keeps the last 5 releases (`~/.local/share/arch84/releases`); `python3 tools/a84update.py --back` sends the one before.
* A new save format: the release before it must already be able to READ it; otherwise the update needs a verified backup first,
  and `--back` past it is refused. Without this rule, going back would lose the files. (`save_format` in the manifest; the
  check comes with the first new format.)

## Releases and signatures
`python3 tools/a84release.py --channel testing --publish`, from a clean commit. A release is one file, `arch84-BUILD.zip`: a manifest
and the programs. It is signed as a whole: Ed25519 with `ssh-keygen -Y sign`, namespace
`arch84`. The private key is `~/.config/arch84/signing_key` on the owner's PC, never in the repository. The public key is
`repo/arch84.pub`. The PC refuses a wrong signature, program names other than Arch84's, and a release that is not the one asked
for; the calculator never asks for an older build. The package index of our mirror is signed too (`index2.sig`), and the bridge
checks it.

## Where the bridge runs
In its own folder, `~/.local/share/arch84/bridge` (`tools/install_bridge.py` copies it there), never from a git checkout with work in
progress.

## Channels
`testing` = a build of `main` that passed the tests. `stable` = it also passed `tools/release_check.py --stable` (fresh install and update on
emulated calculators, self-test on both). `/etc/pacman.conf`:
`channel = testing`; without that line it is `stable`. While a channel has no release, `-Syu` says so.
`testing` has its own index (`pkgs-testing/`), which may also be signed with the testing key, `repo/arch84-testing.pub`: GitHub has that one. The bridge
takes it for nothing that is in the index of `stable`.

After a change to `tools/a84bridge.py` or `tools/a84update.py`, run `tools/install_bridge.py` again: the service uses its own copy
(a calculator update was once cut short by an old one). Much writing can make the calculator defragment its Archive; it is then
busy for some minutes and the updater waits.

## Taking Arch84 off: `uninstall`, or `tools/a84uninstall.py`
On the calculator, plugged in and with the bridge running: `uninstall`, then type `uninstall` again. Arch84 saves and closes; the bridge copies
the files to `~/Arch84Backups`, then deletes every program, backup and list of Arch84 (about 3 minutes, leave the cable in). Any other answer, a
cancelled request or a missing computer deletes nothing. Python on the calculator cannot delete programs, so it does not work without a computer.

By hand: `exit`, leave the Python app, then on the PC `python3 tools/a84uninstall.py` lists every program, backup and list of Arch84 (2 minutes; it asks for
exact names). With `--delete` it first saves the files to `~/Arch84Backups`, then deletes, one by one, checking each. What Arch84 did not make stays.
Deleting works from the home screen only: with the Python app open the calculator refused it, and later all of USB, until a reset. Never cut the tool off.
