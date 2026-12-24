# After "RAM Cleared"

The programs are in the Archive and survive. Your files, and the small launcher `ARCH84`, are in RAM and do not.

With the PC, on the calculator's home screen:

1. `python3 tools/a84backup.py after-clear ~/Arch84Backups/<newest folder>` puts your files back.
2. `python3 deploy.py --archive-modules --no-bak --bundle` sends the launcher (and anything else that changed).
3. Start `ARCH84` as usual.

The PC makes a backup by itself before each update (`auto-<date>`, the last 10 stay). For a newer one: `exit` Arch84, then `python3 tools/a84backup.py`. Each backup is a dated folder; the files in its
`files/` folder can be opened on the PC. `python3 tools/a84backup.py verify <folder>` checks one without the calculator.

Without the PC: Python on the calculator cannot read archived lists, so nothing can be restored yet.
