# Arch84 for TI's Python App (frozen)

**This branch is the older build, as it was on December 26, 2026: the last one that fits the memory of TI's own Python App well (70 KB free).** It only gets
repairs. New things go into the native build on `main`, which has about 280 KB: use that one if your calculator can run EVOKER.

Installing: `evo_usb.py` into this folder (see below), the calculator at its home screen, then `python3 deploy.py --archive-modules --bundle` (some minutes). On the
calculator: PRGM, Python App, `ARCH84`. After a RAM clear: docs/RAM_CLEAR.md. The network is slow here (a few dozen characters per second).


An Arch Linux-inspired CLI operating environment for the TI-84 Evo, written in
Python (MicroPython on the calculator). Not Linux; it reproduces the Arch-style
filesystem layout, shell workflow, fish-like completion and (planned) package
management on top of a small persistent VFS.

* `ARCH84.py` launcher; `A84*.py` the system, split into small modules so each one
  compiles within the calculator's tiny Python heap (see `ARCH84_DEVLOG.md`).
* `test_*.py` desktop tests (`python3 test_arch84.py`, `test_storage.py`,
  `test_bigfiles.py`, `test_deploy.py`, `test_net.py`, `test_blobs.py`); the `selftest` command runs checks on the device.
* `deploy.py` sends the modules to the calculator (and a copy of the launcher, `ARC84BAK`, for after a RAM clear).

Deploying needs `evo_usb.py` from https://github.com/Evo-Programming/evo_usb_py placed in this
folder (it is not part of this repository).

## Using it

* Pipes and redirection: `cat f | grep x | sort | uniq -c > out`, `wc < f`, `tee`. Typeable on the
  calculator: `|` = sin key, `<` = cos key, `;` = tan key, `\` = x^2 key, `&` = vars key (`keys` lists them).
* `edit FILE` is a small full-screen editor. CLEAR opens a command line: `w` save, `q` quit,
  `qq` quit without saving, `wq`, `N` go to line, `/text` find, `n`, `d` `y` `p` line cut/copy/paste,
  `s/old/new/` and `%s/old/new/`.
* Environment: system-wide variables live in `/etc/environment` (`USER HOME PATH SHELL HISTSIZE HISTFILE HOSTNAME`);
  `setenv NAME=VALUE`/`unsetenv NAME` change the file and the session, `export`/`unset` only the session.
* Scripts and the shell language: `if for while until case`, functions, `$(...)`, `$((1+2))`, `X=5`, `${X:-y}`,
  `*.txt`, `{a,b}`, `2>`, `<<`, `read`, `source`, `[[ ]]`. A file on `PATH` (or run with a `/`) is a command with
  `$1 $2 ... $#`. Hold CLEAR to stop a loop; `cat > FILE` writes what you type (CLEAR on an empty line ends it).
* `.ar84` packages: `makepkg [-d DEP] DIR NAME VERSION [DESC]` packs a staging tree (DIR mirrors `/`) into
  `/var/cache/pacman/pkg/NAME-VERSION.ar84`; `pacman -U FILE` installs, `-S NAME` installs from that
  repository with dependencies, `-R` removes, `-Q`/`-Qi`/`-Ql`/`-Qk`/`-Qo`/`-Qp` query and verify, `-Sl`/`-Ss`/`-Si` list, search and describe the
  repository (index `/var/lib/pacman/sync/repo.db`, rebuilt by `-Sy` or when stale), `-Su`/`-Qu` upgrade/list
  upgradable, `-Sc`/`-Scc` clean the cache, `-Rs`/`-Rns` remove with unneeded dependencies, `-Qe -Qd -Qt -Qdt`
  list explicit / dependency / unrequired / orphan packages. Dependencies may carry versions (`makepkg -d 'lib>=1.2'`;
  quote them, `>` is a redirect). Changing operations hold `/var/lib/pacman/pacman.lock` (stale after a power cut: `fsck -r` or `rm`).
  Format and rules: header of `A84PM.py`.
  Flash repositories: `python3 tools/ar84pack.py --repo NAME folder-or-files [--send]` turns `.ar84` packages into
  calculator modules (`K<hex><n>` package parts, `QR<NAME>` index, `R84REG` repository list, rebuilt from the calculator's
  program list with `--send`). `pacman -Syy` finds them, later `-Sy` reads them again (nothing is copied into the VFS), `-S`/`-Su`/`-Ss`/`-Si`/`-Sl` use them
  alongside the local repository; an install imports one package part at a time and frees it.
* Files in lists: `vfs.externalize` (used by `pacman` and `wget`) keeps a file's text in calculator lists instead of
  the heap, so many installed packages cost little RAM; see `docs/FILES_IN_LISTS.md`.
* Networking (needs the PC bridge running, see `docs/NETWORK.md`): `wget`, `curl`, `ping`, `net`, `ntpdate`, and
  `pacman -Sy` / `pacman -S NAME` against the mirror `https://doopydoop364.github.io/arch84/pkgs`. The calculator draws
  its request on the screen and the bridge types the answer back in key presses (a variable transfer would close the
  Python app). `tools/install-bridge.sh` installs the bridge as a systemd user service; `tools/mkrepo.py` builds the
  packages in `repo/src`.
* `archive create NAME PATH...` packs files/dirs into compressed calculator lists and removes them from RAM
  (frees the Python heap, which is what limits the filesystem; Python cannot reach the flash Archive itself);
  `archive extract [-k] NAME`, `archive list`, `archive check`, `archive delete NAME`. Needs ~25 KB of free
  heap to run. `fsck [-r]` checks the saved copy, archives, packages and system files and clears leftover lists.
* `man COMMAND` (or `help COMMAND`) shows a page for every command; `man -k WORD` searches.
* Also: `;` `&&` `||`, `mkdir -p`, `cp -r`, `ls -l`, `cut tr nl seq`, `test`/`[`/`expr`, generated `/proc`
  (`meminfo uptime version mounts modules`) and `/dev/null`.
