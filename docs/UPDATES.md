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
needs, commands (what is in /usr/bin, for `pacman -F`), desc. Rows may get more fields at the end; readers ignore those. The old
index (`ARCH84-REPO 1`, 7 fields) stays published beside it for systems that do not know the new one.

## The system: `pacman -Syu` with the PC
Python on the calculator cannot write programs, and a USB transfer closes Arch84. So the PC does it:
1. `pacman -Sy` also reads `<mirror>/system` (`ARCH84-SYS 1`, then `version`, `build`, `size`, `desc` lines; `build` is one id for the release, in the launcher only).
2. `-Su` upgrades the packages first, then, if `build` differs from the running one, asks:
   `Arch84 0.0.8 (41 KB). Save, close and update? [Y/n]`.
3. It saves. If saving fails, it stops there. Nothing else has changed.
4. It sends the request UPDATE + build to the bridge. The PC downloads the release, checks its signature and every checksum
   BEFORE it answers ok. On any error Arch84 stays open and says why.
5. Arch84 closes. The PC waits until the screen shows the Python shell or home screen (it recognises the screen before
   every key), sends only programs that differ, launcher last, and starts Arch84 again.

## Pulled cable, or a bad release
* The PC sends a small `ARCH84` FIRST: it says `Update not finished: plug in the PC` and starts the `*BAK` copies. Then the
  programs that differ, and the real launcher LAST. Wherever it stops, the calculator starts the old system, never a mix.
  (A build id in every bundle was considered: it does not see new lazy modules next to old bundles, a bundle has to be
  compiled before its id can be read, and it would change every bundle in every release.)
* The `*BAK` copies are the last version seen working. They must start with ONLY `*BAK` programs present (test in the emulator:
  grep, sed, an `if`, pacman, a save). They are refreshed only after the new version has booted.
* The PC keeps the last 5 releases it sent (`~/.local/share/arch84/releases`); `python3 tools/a84update.py --back` sends the
  previous one.
* A new save format: the release before it must already be able to READ it; otherwise the update needs a verified backup first,
  and `--back` past it is refused. Without this rule, going back would lose the files.

## Signatures
Ed25519 with `ssh-keygen -Y sign`, namespace `arch84`. The private key is `~/.config/arch84/signing_key` on the owner's PC, never
in the repository. The public key is `repo/arch84.pub`, installed next to the bridge. A release is one JSON file (program names,
sizes, SHA-256, build id, version, channel) with a signature, and the programs. The bridge refuses: no signature, wrong key, a
checksum that differs, a program name outside the release list (`ARCH84`, `A84*`), an older version (unless asked with `--back`).
The package index is signed too; the bridge checks it when it fetches the index.

## Where the bridge runs
In its own folder, `~/.local/share/arch84/bridge` (a copy of a release), never from a git checkout with work in progress.

## Channels
`testing` = what `main` builds. `stable` = the owner tried it on the calculator. `/etc/pacman.conf` has `channel = stable`.
Until the first stable release exists, `stable` says there is none.
