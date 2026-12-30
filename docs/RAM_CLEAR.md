# After "RAM Cleared"

## Native build
Nothing that was saved is lost: programs and files are in the Archive. Run `EVOSETUP` in the Python App, leave that app, open EVOKER and choose ARCH84. If
`EVOSETUP` is missing: `python3 native/mpflash/tools/restore_evosetup.py --store` on the PC.

A backup on the PC, for the case that the Archive itself is lost: `exit` Arch84, restart the calculator, then on its home screen `python3 tools/a84backup.py`
(a minute or two); `restore <folder>` puts it back. Encrypted files stay encrypted in it. `python3 tools/a84backup.py files <folder>` opens such a backup on the PC,
with the passphrase. Snapshots are only in backups of encrypted files.

## Older build (in TI's Python App; branch `ti-python-app`)

The programs are in the Archive and survive. Your files, and the small launcher `ARCH84`, are in RAM and do not.

With the PC, on the calculator's home screen:

1. `python3 tools/a84backup.py after-clear ~/Arch84Backups/<newest folder>` puts your files back.
2. `python3 deploy.py --archive-modules --bundle` sends the launcher (and anything else that changed).
3. Start `ARCH84` as usual.

The PC makes a backup by itself before each update (`auto-<date>`, the last 10 stay). For a newer one: `exit` Arch84, then `python3 tools/a84backup.py`. Each backup is a dated folder; the files in its
`files/` folder can be opened on the PC. `python3 tools/a84backup.py verify <folder>` checks one without the calculator.

Without the PC: the bridge also keeps your files in the Archive, as they were at the last update, in the programs `RESTOR84` and `RESTOR8D`:

1. `prgm`, Python App, then the key under SHELL. (The File Manager does not list programs that are in the Archive.)
2. Type `import RESTOR84` and press enter. `2nd` `alpha` turns the letter lock on and off, `alpha` switches between small and capital letters.
3. It says of which day the files are, puts them back and starts Arch84: 94 s in all.

If there are files already it asks first; after a yes it replaces all of them, and you start `ARCH84` as usual. To start Arch84 without `ARCH84`: `import ARC84BAK`, its copy in the Archive.
`deploy.py` or the next update brings the usual `ARCH84` back. It holds up to 45 KB of saved files; with more the bridge's log says so.
