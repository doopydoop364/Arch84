# After "RAM Cleared"

The programs are in the Archive and survive. Your files, and the small launcher `ARCH84`, are in RAM and do not.

With the PC, on the calculator's home screen:

1. `python3 tools/a84backup.py after-clear ~/Arch84Backups/<newest folder>` puts your files back.
2. `python3 deploy.py --archive-modules --no-bak --bundle` sends the launcher (and anything else that changed).
3. Start `ARCH84` as usual.

The PC makes a backup by itself before each update (`auto-<date>`, the last 10 stay). For a newer one: `exit` Arch84, then `python3 tools/a84backup.py`. Each backup is a dated folder; the files in its
`files/` folder can be opened on the PC. `python3 tools/a84backup.py verify <folder>` checks one without the calculator.

Without the PC: the bridge also keeps your files in the Archive, as they were at the last update, in the programs `RESTOR84` and `RESTOR8D`:

1. `prgm`, Python App, then the key under SHELL. (The File Manager does not list programs that are in the Archive.)
2. Type `import RESTOR84` and press enter. `2nd` `alpha` turns the letter lock on and off, `alpha` switches between small and capital letters.
3. It says of which day the files are, puts them back (about a minute) and starts the backup copy of Arch84, which takes about 5 minutes to start.

If there are files already it asks first; after a yes it replaces all of them, and you start `ARCH84` as usual. To start the backup copy alone: `import ARC84BAK`.
At the PC, `pacman -Syu` brings the usual `ARCH84` back. It holds up to 45 KB of saved files; with more the bridge's log says so.
