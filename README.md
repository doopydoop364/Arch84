# Arch84

A small system for the TI-84 Evo that looks and works like Arch Linux: a shell, a filesystem, `pacman`, users and passwords, and a
desktop. Not Linux; it is written in Python and C, and copies how Arch works.

**Try it in a browser, without a calculator:** https://doopydoop364.github.io/Arch84/demo/

**How to use it: [the manual](docs/MANUAL.md)**

There are two builds. The older one is frozen on the branch [ti-python-app](https://github.com/doopydoop364/Arch84/tree/ti-python-app), as of December 26, 2026: later versions are too large for
TI's Python App. It only gets repairs.

| | Native (use this one) | Older build |
|---|---|---|
| Runs on | its own MicroPython in the Archive, started by [EVOKER](https://github.com/Adamkadaban/rEVOluTIon) | TI's Python App |
| Memory free at the prompt | about 280 KB with EVOKER 2, 75 KB with EVOKER 1.2.1 | about 70 KB when nothing is installed |
| From ENTER to the prompt | about 2 seconds | 44 s or more |
| Files | in the Archive: a RAM clear does not lose what was saved | in RAM |
| Updates | `sudo pacman -Syu` while it runs, then `reboot` | Arch84 closes and the PC sends the programs |

The native build is made for OS 7.1.0.4421 only: it calls that version's own functions.

## Installing it (native)

You need the cable and a PC with Linux. Make a backup first: installing restarts the calculator, which clears RAM. EVOKER 2 also deletes apps in
the format of EVOKER 1; `install_evoker2.py` saves those on the PC first.

Put `evo_usb.py` from https://github.com/Evo-Programming/evo_usb_py into this folder (it is not part of this repository). Then:

1. `python3 tools/install_bridge.py` sets up the PC side (`docs/NETWORK.md`).
2. EVOKER 2 and our app: `native/mpflash/tools/install_evoker2.py`. It needs a checkout of EVOKER 2 and only looks until you add `--install`.
3. The live system, then `archinstall` on the calculator: `docs/UPDATES.md`, "An empty calculator, Arch84 in flash".

After each restart of the calculator: run `EVOSETUP` in the Python App, leave that app, open EVOKER and choose **ARCH84** (`MPLOADER` with EVOKER 1).
When the Archive is nearly full it is cleaned first: by itself with 60% in the battery (20% on the cable), else it asks. CLEAR goes on without. With EVOKER 2 you are back in
its list afterwards and start ARCH84 again.

Leaving: `exit` or `poweroff`. With EVOKER 2 it leaves by itself after 5 minutes without a key on battery power, and saves first;
`IdleActionSec=10min` in `/etc/systemd/logind.conf` changes that (0 is never), from the next start on.
If it hangs, hold 2ND and CLEAR for a second: what was not saved is lost.

## What is where

* `ARCH84.py` the launcher, `A84*.py` the system in small modules, `repo/src` the extra packages (snake, notes, files ...), `cas84/` an algebra program.
* `native/` the C side: `mpflash/` MicroPython, `mploader/` the app that starts it, `evoemu/` the emulator, `web/` the version for a browser.
* `test_*.py` tests on the PC (`bash tools/run_tests.sh` runs all), `emu/` the older build with little memory, `tools/evoemu.sh` a whole calculator on the
  PC. `selftest` checks Arch84 on the calculator.
* `deploy.py` sends the older build (from its own branch; here it refuses).

| To read | |
|---|---|
| `docs/MANUAL.md` | how to use Arch84, for everybody |
| `docs/BIG_PLAN.md`, `docs/CATALOGUE.md`, `docs/BUGS.md` | what is planned, all ideas, known bugs |
| `docs/UPDATES.md`, `docs/NETWORK.md`, `docs/RAM_CLEAR.md` | installing, updates and releases; the PC bridge; after a RAM clear |
| `docs/APPS.md` | writing a program for a package |
| `native/mpflash/README.md`, `emu/README.md`, `AGENTS.md` | building, the emulators, rules for contributors |
| `docs/NATIVE_PLAN.md`, `ARCH84_DEVLOG.md`, `docs/evo-*.md` | research and history: true on their date, often outdated |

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
  Flash repositories (older build): `python3 tools/ar84pack.py --repo NAME folder-or-files [--send]` turns `.ar84` packages into
  calculator modules (`K<hex><n>` package parts, `QR<NAME>` index, `R84REG` repository list, rebuilt from the calculator's
  program list with `--send`). `pacman -Syy` finds them, later `-Sy` reads them again (nothing is copied into the VFS), `-S`/`-Su`/`-Ss`/`-Si`/`-Sl` use them
  alongside the local repository; an install imports one package part at a time and frees it.
* Users: `passwd` sets a password (none is set at first), then the login, `su` and `sudo` ask for it. It protects Arch84, not the calculator: the saved
  files are not encrypted. Forgotten: `native/mpflash/tools/forgot_password.py` on the PC. `/dev/urandom`, `pwgen` and `uuidgen` use the chip's own
  random numbers (native build).
* Files in lists (older build): `vfs.externalize` (used by `pacman` and `wget`) keeps a file's text in calculator lists instead of
  the heap, so many installed packages cost little RAM; see `docs/FILES_IN_LISTS.md`.
* Networking (needs the PC bridge running, see `docs/NETWORK.md`): `wget`, `curl`, `ping`, `nc`, `ssh`, `net`, `ntpdate`, and
  `pacman -Sy` / `pacman -S NAME` against the mirror `https://doopydoop364.github.io/arch84/pkgs`. The calculator draws
  its request on the screen and the bridge types the answer back in key presses (a variable transfer would close the
  Python app). `tools/install-bridge.sh` installs the bridge as a systemd user service; `tools/mkrepo.py` builds the
  packages in `repo/src`.
* `archive create NAME PATH...` packs files/dirs into compressed calculator lists and removes them from RAM
  (frees the Python heap, which is what limits the filesystem);
  `archive extract [-k] NAME`, `archive list`, `archive check`, `archive delete NAME`. Needs ~25 KB of free
  heap to run. `fsck [-r]` checks the saved copy, archives, packages and system files and clears leftover lists.
* `man COMMAND` (or `help COMMAND`) shows a page for every command; `man -k WORD` searches.
* Also: `;` `&&` `||`, `mkdir -p`, `cp -r`, `ls -l`, `cut tr nl seq`, `test`/`[`/`expr`, generated `/proc`
  (`meminfo uptime version mounts modules`) and `/dev/null`.
