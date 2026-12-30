# Arch84: everything we could add

Made 2026-12-22 from three reviews (shell, system, apps), checked and merged. Boxes compared with the real commands on 2026-12-23: a tick means it works, "Partly" says what is missing.

335 entries (many cover several commands): 273 in the main lists, 62 in Someday. Value 5: 36. Marked plan: 82. Sizes: S 227, M 98, L 10. Where: built in 170, package 118, PC side 47.

## How to read this

- **Value** 1 = nice, 5 = you would miss it every day. **Size** S = under 3 KB of code, M = 3-10 KB, L = more, or several files. Both are estimates.
- **Built in** = part of Arch84. That does not mean always in memory: only key, prompt and parser parts need to stay loaded, the rest loads when used. **Package** = installed with pacman. **PC side** = work on the computer.
- _(plan)_ = already in `docs/BIG_PLAN.md`. (new) = none of the three reviews had it.
- **The two rules below are for the older build.** Native (2026-12-29): about 280 KB free with EVOKER 2, 75 KB with EVOKER 1.2.1, and a module loads at once.
- **The memory rule:** about 61 KB is free at the prompt and loading code needs about four times its size for a moment. So one file should stay under roughly 10-12 KB, and every L item must be split into parts.
- **The time rule:** each file that has to be loaded costs about 4-5 s, so small commands should share files.
- **Three surprises first:**
  1. Saves cannot live in the Archive and be read directly. The research branch tried it: Python stopped with `ERROR: ARCHIVED`, even inside try/except. BIG_PLAN B1 still says "unknown". The way round it is in section 2.
  2. A backup tool is already half done, on the branch `research/evo-memory-storage` (`tools/evo_backup.py`). Only the restore is unproven.
  3. Five characters (`!` `#` `%` `@` and the backtick) are on no key at all.

## 1. Foundations (each one unlocks many others)

- [x] **Keys for ! # % @ and backtick** - No key makes these five characters, so on the calculator you cannot type a # comment, $#, $@, !!, date +%H or the editor's own %s command. Many 2nd+key combinations look free, so this may only need a few table entries plus a new line in `keys`. `value 5 | S | built in` Needs: nothing.
- [x] **Cancel a running command** - Hold CLEAR to stop it, like Ctrl-C. Only network waits can be cancelled now. `value 5 | S | built in` Needs: nothing; build it before loops, sleep, yes and watch.
- [ ] **One shared option reader** - One piece of code that understands -la, -n5, --, --help and options after file names, for every command. Most of the wrong answers further down come from not having it. `value 5 | S | built in` Needs: nothing. **Partly (Dec 23):** commands still read their own options.
- [x] **"Screen or pipe?" flag** - Lets a command know where its output goes, so ls | wc -l counts files and colours never land in a file. `value 5 | S | built in` Needs: nothing.
- [x] **A real shell parser** _(plan)_ - Understands several lines at once and remembers what was in quotes. Loops, if, *.txt, functions and safe startup files all stand on this. `value 5 | L | built in` Needs: build it in parts and load the big half only when a script needs it.
- [x] **Program packages** _(plan)_ - Packages that carry real calculator programs and pictures, not only text. About two thirds of the apps below wait for this. `value 5 | L | PC side` Needs: a calculator test of exec(), and the PC sends the files.
- [ ] **App toolkit** - One small module with menus, lists, text boxes, buttons, key repeat, borders and progress bars, so every app stays small. `value 5 | M | built in` Needs: nothing. Build it before the first app, not with the desktop. **Partly (Dec 23):** A84TK: lists, a line to type, a question, a message; no buttons or progress bars.
- [x] **Small commands share a file** - Every load costs about 4 s whatever its size, so ten tiny commands in one file beat ten files. Also decides which commands stay loaded, so a loop does not reload one each time round. `value 5 | S | built in` Needs: nothing; it is a rule for all command packs.
- [ ] **One yes/no question** - A shared "Are you sure? [Y/n]" for pacman, rm -i, cp -i and restore. `value 4 | S | built in` Needs: nothing.
- [x] **Commands that can run commands** - Lets find -exec, xargs, watch, time, sudo and env X=1 CMD start another command. `value 4 | S | built in` Needs: nothing.
- [x] **File dates, rights, owner and links** - Extra facts stored with each file. ls -l, chmod, ln, touch -d, find -mtime, make and cp -u all need them. `value 4 | M | built in` Needs: your yes to a new save format. Do all four in ONE format change, with a converter for old saves.
- [ ] **Name list for program files (new)** - Calculator program names have only 8 letters. A list of who owns which name stops two packages overwriting each other. `value 4 | S | PC side` Needs: program packages design.
- [ ] **Memory check before starting an app (new)** - Packages state how much memory they need, and Arch84 says "needs 40 KB, 31 free" instead of crashing. `value 4 | S | built in` Needs: program packages. **Partly (Dec 23):** packages say what they need; no message with numbers.

## 2. Backup and safety

- [x] **backup and restore** _(plan)_ - One PC command each way for all your files. A read-only backup tool already exists on the research branch and once saved 187 of 187 items; putting them back was never proven. `value 5 | M | PC side` Needs: finish that tool, read by exact name instead of listing files, and prove a restore.
- [x] **Restore at school without the PC (new)** - The PC stores your backup as program files in the Archive, which survives a RAM clear. Arch84 can load programs from there, so a restore command could bring your files back anywhere. `value 5 | M | built in` Needs: backup first, then a calculator test. **Done (Dec 24):** `import RESTOR84` in the Python App's shell puts the files of the last update back and starts Arch84, about 5 minutes; tried on the calculator without a live save (docs/RAM_CLEAR.md).
- [x] **"My RAM got cleared" card (new)** - A half-page of steps to get going again. The small launcher lives in RAM and is lost too, so the steps must work without a PC if possible. `value 5 | S | PC side` Needs: try the *BAK copies for real once.
- [ ] **Unsaved and low-memory warning** - A note at the prompt when work has been unsaved for a while or a save might not fit. `value 5 | S | built in` Needs: nothing. **Tried (Dec 24), taken out:** the reminder in the prompt loop took 144 bytes, and installs near the memory limit failed more often (4211227).
- [x] **Autosave** - **Done 2026-12-29 (flash build): `systemctl enable --now autosave`.** Save by itself after some changes or idle time, with a setting. `value 4 | S | built in` Needs: the save bug fix (A1 in the plan); time one save on the calculator.
- [x] **Safer rm** - Ask before deleting whole folders and protect /etc and /home. rm -rf /etc runs silently today. `value 4 | S | built in` **Done (Dec 24):** the folders the system needs stay (--no-preserve-root removes them), -I asks once.
- [x] **Snapshots** (2026-12-29) - Named restore points of your files, and one automatically before each pacman change. `value 4 | M | built in` Needs: enough RAM for a second copy.
- [ ] **Read a backup on the PC** - List, open or edit files inside a backup, so nothing is locked in the calculator. `value 4 | S | PC side` Needs: backup.
- [ ] **Automatic dated backups** - The PC offers a backup when you plug in and keeps the last few. `value 4 | S | PC side` Needs: backup; only from the home screen. **Partly (Dec 24):** the bridge makes one before each update (`~/Arch84Backups/auto-<date>`, the last 10).
- [ ] **Rescue mode** - A small shell that opens when something fails to load, with repair hints. `value 4 | S | built in` Needs: nothing.
- [ ] **Crash notes** - Records the command and free memory when something fails, to read later. `value 4 | S | built in` Needs: must work when memory is almost gone.
- [ ] **OS update check (new)** - TI's OS 7.1 reportedly uses a different kind of Python module file. Check that Arch84 still installs and runs before you update the calculator. `value 4 | S | PC side` Needs: nothing; stay on 7.0 until checked. **Outdated:** the calculator is on 7.1.0.4421 since Dec 24. The native build works on that version only, so do not update the OS before Arch84 is ready for it.
- [ ] **Exam mode check (new)** - Find out what TI's exam mode does to programs and saves, so a test day never wipes your work. Always follow the school's rules. `value 4 | S | PC side` Needs: a backup, then a try on the calculator together.
- [ ] **Trash** - Deleted files go to a trash folder with undo (trash-put, trash-restore). `value 3 | S | package` Needs: nothing.
- [ ] **fsck extras** - Find leftover file lists and check quickly after a bad exit. `value 3 | S | built in` Needs: nothing.
- [x] **What happens when it switches off?** **DONE 2026-12-30 (EVOKER 2, emulated calculators):** after 5 minutes without a key on battery power Arch84 saves, ends, and closes EVOKER's list; TI's home screen then switches off (3 minutes). `/etc/systemd/logind.conf`, `IdleActionSec=`. Not while it charges, while a job of the user runs, or if the files cannot be saved. Not done: a darker screen; a game that only looks at the keys never ends. On the real one: does the charging bit follow the cable? - Test auto power-off with Arch84 open, then write it down and save before it. `value 3 | S | built in` Needs: calculator test. **2026-12-28:** the flash build stood at its prompt for hours and the battery ran down to 0, so it probably never switches off by itself. Wanted: darken the screen, then save and switch off after some minutes without a key (not during a download or a job). **2026-12-30, emulator, cable out, four minutes without a key:** TI's home screen is off after 180 s; Arch84's prompt and the list of EVOKER 2 stay on for ever (with the USB cable in, the home screen stays on as well). So Arch84 has to end AND leave EVOKER's list; on the cable it may stay on unless the battery is low, or nobody could reach it over USB. **2026-12-29:** 2ND + ON froze Arch84 (EVOKER then answers every key question with CLEAR, and a loop threw those away for ever). Now it saves and ends (tried in the emulator). With EVOKER 2 TI's home screen comes, and it is off after one more ON; EVOKER 1.2.1 leaves a frozen picture, from its own list too (fixed there in 02eb91c). Left: by itself. For that: the brightness is the register 0x40104000 (duty; +4 is the period), the battery level the comparator on the pins 5, 7, 12 and 11 (ti84evo-emu, `docs/hardware/lcdc.md` and `gpio.md`).
- [ ] **Arch84's size in EVOKER's list** (the owner, 2026-12-30) - EVOKER 2 shows it for data files whose names start with the app's `FILE_PREFIX` (`launcher.c`, `owner`, `app_files`); ours do not count: it shows only the loader, 3.9 KB (the parts of Arch84 are the archive variables `mpim`, `mpix`, `mpip`..., sent by `store_mpvars.py`; what the user saves lies in lists). `value 2 | M | native` Needs: the packs (not what the user saves) as EVOKER files, or a change in its list. Careful: DEL there deletes every file that is counted.

## 3. Shell language

- [x] **Variables X=5** _(plan)_ - Plain variables and X=5 command for one command. `value 5 | S | built in` Needs: nothing.
- [x] **File patterns *.txt ? [a-z]** _(plan)_ - Expand to the matching file names. `value 5 | S | built in` Needs: parser.
- [x] **$(command)** _(plan)_ - Put a command's output into a line; backticks as the old form. `value 5 | S | built in` Needs: parser.
- [x] **$((2+3)), (( )) and let** _(plan)_ - Whole-number maths inside the shell. `value 5 | M | built in` Needs: variables.
- [x] **if, elif, else** _(plan)_ - Decisions in scripts and at the prompt. `value 5 | M | built in` Needs: parser.
- [x] **for, while, until, break, continue** _(plan)_ - Loops. `value 5 | M | built in` Needs: parser and cancel.
- [x] **read** _(plan)_ - Ask a question in a script. `value 5 | S | built in` Needs: variables.
- [x] **source and .** _(plan)_ - Reload ~/.ashrc without a 54 s restart. `value 5 | S | built in` Needs: nothing.
- [x] **Splitting $VAR into words** - cat $FILES opens each file; an empty variable disappears. `value 4 | S | built in` Needs: parser.
- [x] **Functions, local, return** _(plan)_ - Your own commands in ~/.ashrc. `value 4 | M | built in` Needs: parser.
- [x] **Unfinished lines** - A > prompt when a quote, if or pipe is not finished, and \ at the end of a line. `value 4 | S | built in` Needs: parser.
- [x] **Special variables** - $@ $* $0 $$ $_ $PWD $OLDPWD $RANDOM $SECONDS $LINENO; $! only with queued jobs. `value 4 | S | built in` Needs: nothing. **Partly (Dec 23):** `$_` and `$LINENO` are empty. **Dec 27:** `$_`, `$LINENO`, `$PPID`, `$-`, `${!A}` too.
- [x] **> without a space** _(plan)_ - a>f and cat<f the way everyone types it. `value 4 | S | built in` Needs: nothing.
- [x] **Error redirects 2> 2>&1 &> >&2 |&** _(plan)_ - Send errors to a file, to nowhere or into a pipe. `value 4 | S | built in` Needs: nothing.
- [x] **Typing into a command** - cat > notes.txt reads what you type until an end key, as on Linux. `value 4 | S | built in` Needs: pick an end key.
- [x] **Aliases everywhere** - ; and && inside an alias, aliases after a pipe, \ls to skip one. `value 4 | S | built in` Needs: nothing.
- [x] **printf** - Formatted text and numbers. `value 4 | S | built in` Needs: the % key.
- [x] **echo -e and colour codes** - Tabs, new lines and coloured text from scripts. `value 4 | S | built in` Needs: nothing.
- [x] **exit N in scripts, set -e -u -x** - Stop with a result, stop on errors, trace. `value 4 | S | built in` Needs: the exit fix in the broken list.
- [ ] **cd -, pushd, popd, dirs, CDPATH** - Jump back to earlier folders. `value 4 | S | built in` Needs: nothing. **Partly (Dec 23):** all but CDPATH.
- [x] **sh FILE, sh -c, -n, -x** - Run or check a script, and keep its cd and variables to itself. `value 4 | S | built in` Needs: parser.
- [x] **case** _(plan)_ - Pick by pattern. `value 3 | S | built in` Needs: parser.
- [x] **${X:-default} and friends** - Defaults, length, trimming, replacing, slicing. All give an empty string today with no error. `value 3 | S | built in` Needs: variables.
- [x] **{a,b} and {1..9}** _(plan)_ - Make several words from one. `value 3 | S | built in` Needs: nothing.
- [x] **! , ( ) and { }** - Reverse a result, group commands, keep a cd inside the group. `value 3 | S | built in` Needs: parser.
- [x] **<< and <<<** _(plan)_ - Give a command several typed lines. `value 3 | S | built in` Needs: unfinished lines.
- [x] **Output in order** - Errors appear in the right place and a script's output shows while it runs. `value 3 | S | built in` Needs: nothing.
- [x] **shift, getopts, more than 9 arguments** - Proper script options. `value 3 | S | built in` Needs: parser.
- [x] **type, command -v, builtin** - Ask what a name is. `value 3 | S | built in` Needs: nothing.
- [x] **time** - How long a command took. `value 3 | S | built in` Needs: nothing.

## 4. Typing, history, Tab and the prompt

- [x] **Search old commands (Ctrl-R)** - Find a past command by any part of it. `value 4 | S | built in` Needs: pick a free key.
- [ ] **Word jumps, cut, paste, undo** - Move and delete by word on the command line. `value 4 | S | built in` Needs: pick free keys.
- [x] **Tab after ; and &&, for ./script, /path and ${VAR** - Tab finds nothing there today (reported from code). `value 4 | S | built in` Needs: nothing.
- [x] **Tab for files in every command** - man, find, du, test, unset and scripts complete nothing today (reported from code). `value 4 | S | built in` Needs: nothing.
- [ ] **Short words that expand (abbr)** - Type gs, get git status. Great on a keypad. `value 4 | S | built in` Needs: nothing.
- [ ] **Shortcut keys** - Your own keys that open an app or type a command. `value 4 | S | built in` Needs: nothing.
- [x] **Your own prompt (PS1)** _(plan)_ - Choose text and colours; it is fixed in the code now. `value 4 | S | built in` Needs: nothing.
- [ ] **Coloured typing, ls and grep** - Unknown commands red, folders blue, matches marked, LS_COLORS. `value 4 | S | built in` Needs: screen-or-pipe flag. **Partly (Dec 24):** folders blue; `grep --color`.
- [ ] **"Did you mean...?"** - Suggest the right command, or the package that has it. `value 4 | S | built in` Needs: package list with command names.
- [ ] **Real startup files** - /etc/profile, ~/.profile, ~/.ashrc and /etc/profile.d run as real scripts. `value 4 | S | built in` Needs: parser; keep "hold CLEAR to skip".
- [ ] **Wrap at spaces (new)** - Long text is cut in the middle of words at the screen edge today. Break help, man and notes between words. `value 4 | S | built in` Needs: nothing.
- [ ] **Hold an arrow to keep moving** - Key repeat for the editor, pager and games. `value 4 | S | built in` Needs: calculator test of held keys.
- [ ] **Bring back a cleared line** - CLEAR wipes a long line for good today. `value 3 | S | built in` Needs: nothing.
- [ ] **Reuse last word, open the line in edit** - Alt-. and Ctrl-X Ctrl-E, plus fc. `value 3 | S | built in` Needs: pick free keys.
- [ ] **!!, !$, !42, ^old^new** - Reuse earlier commands, including sudo !!. `value 3 | S | built in` Needs: the ! key.
- [x] **history N, -d, -w, -a, -r** - Every option except -c is ignored now. `value 3 | S | built in` Needs: nothing; goes well with the separate history list (A12). **Done (Dec 24).**
- [ ] **Tab for options and packages** - ls -, pacman -S na, later systemctl units. `value 3 | M | built in` Needs: must avoid a 4 s wait on the first Tab.
- [ ] **Prompt theme** _(plan)_ - Red after a failure, git branch, how long it took. `value 3 | S | package` Needs: own prompt.
- [ ] **Pick symbols from a table** - A pop-up grid for rare characters, Greek and maths signs. `value 3 | S | built in` Needs: calculator test of which characters the font has.

## 5. The commands you already have, finished

- [x] **ls options** - -1 -R -h -d -r -t -S -F -A -i and a true ls -l. Only -a and -l exist. `value 5 | S | built in` Needs: option reader; dates and rights for some.
- [x] **Search patterns for grep and sed** - ^ $ . * [ ] + ? | ( ). One small shared matcher, also for awk, less and [[ ]]. `value 5 | M | built in` Needs: calculator test: is there a ready-made re module.
- [ ] **--help and --version everywhere** - Done once in the shell for every command. `value 4 | S | built in` Needs: option reader. **Partly (Dec 23):** --help shows the man page of every command; no --version.
- [x] **cp and mv options** - -v -i -n -f -u -a -p -t -T. `value 4 | S | built in` Needs: option reader, yes/no question.
- [x] **head and tail options** - -c, -n -5, -n +3, -n5, -q. `value 4 | S | built in` Needs: option reader. **Done (Dec 24).**
- [x] **grep options** - -E -F -w -x -o -q -A -B -C -m -e -f -h -H -s -L -R --color --include, egrep, fgrep. `value 4 | S | built in` Needs: search patterns for some. **Done (Dec 24).**
- [ ] **find, the rest** _(plan)_ - -maxdepth -iname -path -exec -delete -empty -size -newer -o ! ( ) -print0 and several folders. `value 4 | S | built in` Needs: option reader; commands that run commands. **Partly (Dec 23):** -maxdepth -iname -path -exec -delete -empty -size -newer -o !; not -print0.
- [ ] **date +FORMAT, -d, -u, -I** - Dated file names and "days until". `value 4 | S | built in` Needs: the % key and a set clock.
- [ ] **edit: finish the basics** - Line ranges, $ for the last line, delete or copy N lines, search backwards and ignoring case, visible tabs, slashes in s/ /, open at a line, several files. `value 4 | M | built in` Needs: nothing.
- [ ] **edit: select and paste between files** - Mark several lines; the copy survives closing. `value 4 | S | built in` Needs: shared clipboard helps.
- [ ] **rm, mkdir, rmdir options** - rm -i -I -v -d, mkdir -v -m, rmdir -p. `value 3 | S | built in` Needs: yes/no question.
- [ ] **cat options** - -n -b -s -A -E -T. `value 3 | S | built in` Needs: option reader.
- [ ] **sed, the rest** - -i -e -E -f, a i c q y = ! G H N, /a/,/b/, s///2, s///i. `value 3 | M | built in` Needs: search patterns. **Partly (Dec 29):** all but N. Missing too: P, w (also s///w), Q, q with an exit status, { }, : b t T, r R, l, z, F, -z, -u, long options such as --quiet, # comments, \,a, as an address, // for the last pattern, N,~M.
- [x] **sort options** - -k -t -o -c -f -h -V -R -b -s and decimals. `value 3 | S | built in` Needs: option reader.
- [x] **cut and tr options** - cut -s -b --complement --output-delimiter; tr -s -c -t and [:upper:]. `value 3 | S | built in` Needs: option reader.
- [x] **test, the rest** - -s -r -w -x -L -nt -ot -a -o ( ) < >. `value 3 | S | built in` Needs: dates and rights for some.
- [ ] **Readable sizes** - du -h -a -c -d, df -h with total and free, free -h -m -s, uptime -p -s, uname -m -o -v -sr. `value 3 | S | built in` Needs: option reader; free storage is only an estimate. **Partly (Dec 23):** all but free -s and uptime -s (df shows no free space).
- [x] **env X=1 CMD, env -i, unalias -a, which -a, alias -p** - Ignored or refused today. `value 3 | S | built in` Needs: option reader.
- [ ] **edit: recovery copy** - Keep unsaved text if memory runs out. Cannot survive a RAM clear. `value 3 | S | built in` Needs: the save bug fix (A1).

## 6. New everyday commands

- [x] **less and more** _(plan)_ - Scroll and search any file or pipe. Old output is lost after a short scrollback now. `value 5 | M | built in` Needs: nothing.
- [x] **fzf** **DONE 2026-12-30: package `fzf`** (and `fh` for the history) - Pick from any list by typing a few letters: history, files, packages. `value 5 | S | built in` Needs: nothing; saves the most typing of anything here.
- [ ] **sleep, usleep, yes, timeout** _(plan)_ - Wait, repeat, limit. `value 4 | S | package` Needs: cancel. **Partly (Dec 23):** all but usleep.
- [x] **xargs** _(plan)_ - Turn lines into arguments, -n -I -0 -r. `value 4 | S | built in` Needs: commands that run commands.
- [x] **tree** _(plan)_ - Draw the folder tree. `value 4 | S | package` Needs: nothing as a built-in; program packages otherwise.
- [x] **bc, dc** _(plan)_ - Maths with decimals and big numbers in pipes. `value 4 | M | package` Needs: program packages; share code with calc.
- [x] **awk** _(plan)_ - Columns, sums and patterns, a useful part only. `value 4 | L | package` Needs: search patterns; program packages; in parts.
- [x] **top, htop, ps** **DONE 2026-12-30: package `htop`**, with the background jobs - Live memory, loaded modules and uptime. There are no processes to show. `value 4 | M | package` Needs: app toolkit, program packages.
- [x] **tldr / cheat** - **DONE 2026-12-30: package `tldr`; its test runs every example.** A few examples per command, offline. `value 4 | S | package` Needs: nothing, it is text.
- [ ] **dialog / whiptail** - Menus and yes/no boxes for shell scripts. `value 4 | M | package` Needs: app toolkit, shell language.
- [ ] **Clipboard for everything** - Copy in one app or command, paste in another (wl-copy, wl-paste). `value 4 | S | built in` Needs: nothing.
- [ ] **file** _(plan)_ - Guess what a file is. `value 3 | S | package` Needs: program packages.
- [x] **diff, cmp** _(plan)_ - Compare files, with -u and colours. `value 3 | M | package` Needs: program packages.
- [x] **tac, paste, join, comm, split, shuf** _(plan)_ - Reverse, merge, compare, cut up and shuffle lines. `value 3 | M | package` Needs: program packages.
- [ ] **fold, fmt, column, expand, unexpand, pr, numfmt** _(plan)_ - Wrap and line up text. fold -s and column -t suit the small screen. `value 3 | S | package` Needs: program packages. **Partly (Dec 23):** fold column expand.
- [ ] **md5sum, sha1sum, sha256sum, b2sum, cksum, sum, base64, base32** _(plan)_ - Checksums and text encoding. `value 3 | M | package` Needs: program packages; calculator speed unknown. **Partly (Dec 23):** md5sum sha256sum cksum base64.
- [x] **cal** _(plan)_ - Month calendar. `value 3 | S | package` Needs: a set clock to mark today.
- [x] **ln, readlink, realpath** _(plan)_ - Links and full paths. `value 3 | M | built in` Needs: new save format; realpath alone needs nothing.
- [ ] **chmod, chown, chgrp, stat, umask** _(plan)_ - See and change rights. `value 3 | M | built in` Needs: new save format. **Partly (Dec 23):** chmod chown stat; no chgrp, umask.
- [ ] **tar, gzip, gunzip, zcat, zip, unzip** _(plan)_ - Pack files under the usual names. `value 3 | M | package` Needs: size check; real .gz files are harder because files hold text.
- [x] **watch** _(plan)_ - Repeat a command every few seconds. `value 3 | S | package` Needs: cancel.
- [ ] **ncdu and dust** - Bars that show what uses the space. `value 3 | S | package` Needs: app toolkit, program packages.
- [ ] **dmesg, lsmod, modinfo, modprobe** - Boot messages; see, load and unload modules, for example before class. `value 3 | S | built in` Needs: nothing.
- [ ] **vim (small)** _(plan)_ - hjkl, dd, yy, p, i, a, o, :w. nano can simply be an alias for edit. `value 3 | M | package` Needs: program packages.
- [ ] **z** - Jump to folders you use often. `value 3 | S | package` Needs: functions.
- [ ] **tput, stty size, reset** - Scripts can ask the screen size, move the cursor and repair the screen. `value 3 | S | built in` Needs: nothing.
- [ ] **open (xdg-open), default editor and pager** - Pick the right app by file ending; respect EDITOR and PAGER. `value 3 | S | built in` Needs: nothing.
- [ ] **Table viewer** - Show CSV files in columns. `value 3 | M | package` Needs: app toolkit, program packages.
- [ ] **Notes viewer (Markdown)** - Headings, lists and bold in colour. `value 3 | S | package` Needs: less, program packages.
- [ ] **tmux-style tabs** _(plan)_ - Several shells, one visible at a time. `value 3 | L | package` Needs: memory test; the riskiest item for memory.

## 7. Packages and updates

- [x] **pacman -Syu for the whole system** _(plan)_ - Show the list, ask, save, close, the PC sends what changed, start again. `value 5 | L | PC side` Needs: program packages.
- [x] **Way back to the old version** _(plan)_ - The PC keeps earlier builds and restores one with a command. `value 5 | S | PC side` Needs: numbered releases.
- [x] **Update that survives being unplugged (new)** - If the cable comes out halfway, the old system must still start. `value 5 | M | PC side` Needs: part of -Syu; test by stopping it at every step.
- [x] **Dependency check before upgrades** - Refuse an upgrade that would break another package. `value 5 | S | built in` Needs: nothing; it is a bug fix too.
- [ ] **Removing program packages (new)** - Deleting over USB works from the home screen (0.2 s each, measured 2026-12-23), not while Python is open: the bridge could do it when an update restarts Arch84. Mark them unused, tell the user what to delete by hand, or find a safe way. `value 4 | M | PC side` Needs: must be solved in the design of program packages.
- [ ] **Repositories core, extra, aur, testing** _(plan)_ - Several on GitHub, with an order. `value 4 | M | built in` Needs: pacman.conf. **Partly (Dec 23):** one repository.
- [ ] **testing and stable channels** _(plan)_ - Try new things without risking your daily system. `value 4 | S | PC side` Needs: repositories. **Partly (Dec 23):** testing works; stable has no release yet.
- [x] **Signed packages** _(plan)_ - The PC checks a real signature before sending; pacman-key style. `value 4 | M | PC side` Needs: a key that you make and keep.
- [x] **"Install 3 packages, 4 KB, about 2 min? [Y/n]"** - pacman starts at once today. `value 4 | S | built in` Needs: yes/no question.
- [ ] **Everyday pacman switches** - --noconfirm --needed --asdeps --asexplicit --overwrite, -Qq -Qs -Qm -Qn -Rc -Rdd -Sw -Sp -Syy -V -h -Qkk -D -T and long names. `value 4 | M | built in` Needs: option reader. **Partly (Dec 23):** --noconfirm, -Qm and more; the rest of the list is open.
- [x] **Keep my edited config files** - .pacnew and .pacsave instead of overwriting; later pacdiff. `value 4 | S | built in` Needs: one small package-format addition.
- [x] **Which package has this command?** - pacman -F and pkgfile. `value 4 | S | built in` Needs: command names in the index only, the link is slow.
- [x] **All-or-nothing installs** _(plan A11)_ - A failed change undoes itself. `value 4 | M | built in` Needs: merge the approved branch.
- [x] **School pack** - Choose packages at home that sit in the Archive, then install at school without a PC. `value 4 | S | PC side` Needs: nothing; the storage part exists, choosing does not.
- [ ] **Local test repository** - Try your own packages from a PC folder without publishing. `value 4 | S | PC side` Needs: nothing.
- [ ] **Automatic builds on GitHub** - Test and publish packages after every merge, each in a clean simulated Arch84. `value 4 | S | PC side` Needs: working emulator tests (A2).
- [x] **A licence file (new)** - There is none in the repo, so friends do not know what they may do with the code. `value 4 | S | PC side` Needs: your choice of licence.
- [ ] **/etc/pacman.conf** _(plan)_ - Repositories, IgnorePkg, NoUpgrade, Color, ILoveCandy. `value 3 | S | built in` Needs: nothing. **Partly (Dec 23):** only the channel is read.
- [ ] **pacman.log** - Dated list of every install and removal. `value 3 | S | built in` Needs: a set clock for dates.
- [ ] **Groups, provides, conflicts, replaces, optional extras** - The missing package relations, plus sets such as base, school, games. `value 3 | M | built in` Needs: package-format change, once, together with the next two. **Partly (Dec 23):** groups only.
- [ ] **Versions like 1:2.0-3** - Epoch and release numbers, compared like vercmp. `value 3 | S | built in` Needs: package-format change.
- [ ] **Install scripts and hooks** - Steps before or after installing. `value 3 | M | built in` Needs: functions; package-format change.
- [ ] **Older versions and pinning** - Go back one version and hold it there. `value 3 | S | built in` Needs: the mirror must keep old files.
- [ ] **Continue a broken download** - Worth it at 25-45 bytes a second. `value 3 | S | built in` Needs: new bridge request.
- [ ] **pacman-contrib** - paccache, pactree, checkupdates, vercmp, recently installed list. `value 3 | S | package` Needs: nothing for tree and versions.
- [ ] **PKGBUILD and full makepkg** - Build the Arch way: package(), sources, checksums, -s -i -c. `value 3 | M | built in` Needs: functions.
- [ ] **yay and your own AUR** _(plan)_ - Search, read, build and install; friends add packages by pull request. `value 3 | M | package` Needs: PKGBUILD, review rules.
- [ ] **namcap** - Warns about a missing man page, big files or bad scripts in a package. `value 3 | S | PC side` Needs: nothing.
- [ ] **Warn about sneaky packages** - Say when a package hides a built-in command or writes outside its own files. `value 3 | S | built in` Needs: nothing.
- [ ] **Update news** - Short notes shown before an upgrade. `value 3 | S | package` Needs: a small file on the mirror.

## 8. A real system: services, users, logs, clock

- [x] **systemctl** _(plan)_ - status, start, stop, enable, list-units. Steps that run at boot, at exit or between prompts, not in the background. `value 4 | M | built in` Needs: shell language.
- [x] **journalctl and logger** _(plan)_ - A small log of boots, errors, saves and installs. `value 4 | M | built in` Needs: its own list, so logging does not force a full save.
- [ ] **Guest mode** - A session that never saves, for letting friends try it. `value 4 | S | built in` Needs: nothing.
- [ ] **Clock that remembers** - Start from the last known time, marked "approximate", instead of "clock lost". `value 4 | S | built in` Needs: nothing.
- [ ] **Big read-only packs** - Wiki, word lists and decks stay in the Archive as program files and use no RAM until read. `value 4 | M | built in` Needs: mount; the way of storing it is proven by the package repositories.
- [x] **Timers, at** (cron: not) - Run when due, checked at the prompt, with catch-up. Nothing runs while Arch84 is closed. `value 3 | M | built in` Needs: systemctl and a set clock.
- [ ] **Rescue, shell or desktop at start** - Targets, like multi-user and graphical. `value 3 | S | built in` Needs: systemctl.
- [ ] **Boot menu** - Hold a key: normal, rescue, no startup files, backup system. `value 3 | S | built in` Needs: nothing.
- [ ] **systemd-analyze blame** - Which boot step took how long. `value 3 | S | built in` Needs: nothing; helps plan item A9.
- [ ] **Real accounts** _(plan)_ - /etc/passwd and group, id, groups, who, w, users, logname. Today export USER=root is enough to "be" root. `value 3 | S | built in` Needs: nothing. **Partly (Dec 23):** users, su, sudo, id, groups, who; `export USER=root` still fools whoami.
- [x] **su and sudo** _(plan)_ - Change user, sudo !!, sudoers. For the feel, not real protection. A first sudo can just run the command. `value 3 | M | built in` Needs: accounts, rights.
- [ ] **Login screen and lock** - PIN and clock. Leaving Python always goes around it. `value 3 | S | built in` Needs: accounts.
- [ ] **Set the clock at boot by itself** - Runs ntpdate when the PC is there (timesyncd). `value 3 | S | built in` Needs: a quick "is the bridge there?" check.
- [ ] **Empty /tmp and /run at start** - They keep their files now. `value 3 | S | built in` Needs: nothing.
- [ ] **Commands visible in /usr/bin** - The folder is empty now, though which and Tab know the commands. `value 3 | S | built in` Needs: nothing.
- [ ] **More /proc and /dev** - cpuinfo, loadavg, stat, swaps; zero, full, (random and urandom: done, 512 characters at a time), tty, stdin, stdout, stderr. `value 3 | S | built in` Needs: endless files need head -c.
- [ ] **/etc/os-release, motd, issue** _(plan, motd)_ - The files Arch uses for its name and greeting. `value 3 | S | built in` Needs: nothing.
- [ ] **Settings files the Arch way** - /etc/profile.d, conf.d drop-ins, ~/.config. `value 3 | S | built in` Needs: parser.
- [ ] **mount, umount, fstab** - Attach an archive, a temporary folder or a big read-only file pack. `value 3 | M | built in` Needs: a small mount table.
- [ ] **Space limits** - df with total and free, a cap per folder. `value 3 | S | built in` Needs: only an estimate is possible.

## 9. Help and learning

- [ ] **man through less** - Read long help a screen at a time. `value 4 | S | built in` Needs: less.
- [ ] **Better man pages** - NAME, OPTIONS, EXAMPLES, sections, and a page for if, for and the shell itself. `value 4 | M | built in` Needs: keep the text out of memory.
- [ ] **Man pages from packages** - man cowsay should work once it is installed. `value 4 | S | built in` Needs: nothing.
- [x] **Welcome tour** - Short lessons on keys, files, pipes and pacman that check each step. `value 4 | M | package` Needs: shell language.
- [ ] **First start like archinstall** _(plan)_ - Asks name, host name, time, theme and package sets. `value 4 | M | package` Needs: nothing. **Partly (Dec 23):** archinstall: host name and packages; not the time, theme or a user name.
- [ ] **Settings app** - Change theme, name, prompt, autosave and startup from a menu. `value 4 | M | package` Needs: app toolkit.
- [ ] **Offline Arch84 wiki** - Short articles: keys, packages, recovery. `value 3 | M | package` Needs: less; best as a read-only pack.
- [ ] **Small offline dictionary** - Look up words without a PC. `value 3 | M | package` Needs: big read-only packs.

## 10. School, unplugged

- [x] **files** _(plan)_ - File manager on the arrow keys: open, copy, move, rename, delete, preview. `value 5 | M | package` Needs: app toolkit, program packages.
- [x] **calc** _(plan)_ - Variables, fractions, roots, big numbers, powers, trig, history. `value 5 | M | package` Needs: program packages.
- [x] **notes** _(plan)_ - Quick notes with titles, tags and search. `value 5 | S | package` Needs: nothing for a simple version.
- [x] **todo** _(plan)_ - Tasks to add, tick and sort. `value 4 | S | package` Needs: shell language.
- [x] **Homework planner and timetable** - Today's lessons and what is due, also at login. `value 4 | M | package` **Done (2026-12-30):** package `school`: `homework`, `timetable`. At login: `homework soon` in `~/.profile`.
- [x] **units and const** _(plan)_ - package `units` (2026-12-30): `units '60 km/h' m/s`, `units '80 kg _g' N`, an error when the units do not fit; `const` has 24 constants. Simple conversions with menus: `convert`.
- [x] **Equation solver** - Linear, quadratic, small systems, with the steps. `value 4 | M | package` Needs: calc. **Done (Dec 24):** `solve`.
- [x] **CAS84, algebra without Arch84** (asked for Dec 24) - A program of its own in the Python App: equations, systems, inequalities, factoring, derivatives, integrals, limits, sums, matrices, graphs, with the steps and formulas as in a book. `value 5 | L | own program` **Done (Dec 24):** `cas84/`.
- [ ] **`cas`: CAS84 from Arch84** (asked for Dec 24) - The same algebra beside the shell does not fit: loaded it takes 55 KB (the base and equations alone 36), Arch84 leaves 41. Instead a command that saves, closes Arch84, runs CAS84 and starts Arch84 again (not tried yet; CAS84 alone takes 80 s to start). `value 4 | S | package` Needs: CAS84. **2026-12-29:** native with EVOKER 2 has about 280 KB free, so it should fit beside the shell; not measured.
- [ ] **Statistics** - Mean, median, quartiles, line fit, histogram. `value 4 | M | package` Needs: program packages. **Partly (Dec 24):** `stats`: all but the histogram.
- [ ] **Periodic table** - Colours, details, molar mass of a formula. `value 4 | M | package` Needs: program packages. **Partly (Dec 24):** `chem`: `element`, `molar`; no table to look at.
- [ ] **cards** _(plan)_ - Flashcards that come back at the right time. `value 4 | M | package` Needs: program packages, set clock, decks from the PC.
- [x] **Timer, stopwatch, pomodoro** - **DONE 2026-12-30: package `timer`.** Big digits and a flashing screen, because there is no sound. `value 4 | S | package` Needs: program packages; runs only while open.
- [x] **plot** _(plan)_ - Draw functions and data, zoom and trace. `value 4 | M | package` **Done (2026-12-30):** package `plot`: `plot 'sin(x)' x/2 -5 5`, `plot -d FILE`, points from a pipe.
- [ ] **Calculator lists as files (tilist)** - L1-L6 to text and back, so data moves between TI's apps and Arch84. `value 4 | S | package` Needs: calculator test of list names.
- [ ] **Function table** - x and y values, also in pipes. `value 3 | S | package` Needs: calc.
- [ ] **Number tools** _(plan, factor)_ - factor, primes, gcd, lcm, binary and hex. `value 3 | S | package` Needs: shell language.
- [ ] **Matrix tool** - Multiply, invert, row-reduce small tables. `value 3 | M | package` Needs: calc.
- [ ] **Triangles, areas, volumes** - With a drawn figure. `value 3 | M | package` Needs: calc.
- [ ] **Physics sandbox** - Throw, swing and spring with your own numbers. `value 3 | M | package` Needs: program packages.
- [x] **Grade average** - What do I need on the next one?. `value 3 | S | package` **Done (2026-12-30):** `grade 85 92:2 want 90`, in the package `school`.
- [ ] **Small spreadsheet** - Simple formulas, small sheets only. `value 3 | L | package` Needs: table viewer; in parts.

## 11. Desktop (startx)

- [x] **startx** _(plan)_ - Starts the desktop, runs one full-screen app at a time and gives the memory back. `value 5 | L | package` Needs: app toolkit, program packages; in parts.
- [x] **Launcher** _(plan)_ - Icons or a list, opened with arrows or a number, with search. `value 5 | S | package` Needs: startx.
- [x] **Terminal in the desktop** _(plan)_ - The normal shell; exit returns. `value 5 | S | package` Needs: startx.
- [x] **Apps appear by themselves** - A package adds its name, icon and command, as on Linux. `value 4 | S | built in` Needs: nothing.
- [x] **Status bar** - Clock, free memory, unsaved mark, 2nd/alpha, PC link. `value 4 | S | package` Needs: startx.
- [ ] **File manager and editor in the desktop** _(plan)_ - The same files and edit, with menus and "Open with". `value 4 | S | package` Needs: files, startx. **Partly (Dec 23):** files and edit start from the desktop.
- [x] **Software centre** _(done 2026-12-27: `software`, the Store, is part of the desktop)_ - pacman with menus. `value 3 | M | package` Needs: memory: pacman is already large.
- [ ] **Two tiles side by side (i3 style)** - Only the focused one runs; the other is a still picture. `value 3 | M | package` Needs: memory test.
- [ ] **Pop-up menus and message banners** - (`notify-send` done 2026-12-29: the bar at the top.) Right-click style menu and notify-send. `value 3 | S | package` Needs: app toolkit.
- [ ] **Clock, calendar, system monitor** _(plan)_ - Small desktop apps. `value 3 | S | package` Needs: startx, set clock.
- [ ] **Pictures and wallpaper** - Show pictures sent from the PC, one or behind the launcher. `value 3 | S | package` Needs: picture sender.
- [ ] **Icon set** - Original icons, about 0.1-0.2 s for a page of twelve (estimate). `value 3 | S | PC side` Needs: picture sender.
- [ ] **Power menu** - Save, lock, restart, quit, with a warning if unsaved. `value 3 | S | package` Needs: startx.

## 12. Looks, themes and showing off

- [ ] **Themes** _(plan)_ - Colour sets, light and high-contrast. Colours are fixed in the code now. `value 4 | S | built in` Needs: nothing.
- [x] **cmatrix** _(plan)_ - Falling letters, a few moving at a time. `value 4 | S | package` Needs: program packages.
- [x] **QR code maker** - **DONE 2026-12-30: package `qr`, up to 271 bytes.** Turn text or a link into a code a phone can scan. `value 4 | M | package` Needs: program packages.
- [ ] **Fractals** - Rough blocks first, then finer. `value 4 | M | package` Needs: program packages.
- [ ] **draw** _(plan)_ - Pixel painting, about 32x32, saved as text. `value 4 | M | package` Needs: program packages.
- [ ] **neofetch / fastfetch settings** - Choose logo, colours and facts; every option is ignored now. `value 3 | S | built in` Needs: nothing.
- [ ] **figlet, lolcat, sl, pipes** _(plan)_ - Big letters, rainbow text, the train, the pipes. `value 3 | S | package` Needs: program packages.
- [ ] **Starfield, bouncing logo, screensaver after idle** _(plan)_ - Must not hide a network request. `value 3 | S | package` Needs: one effect first.
- [ ] **Game of Life** - About 32x20 cells. `value 3 | S | package` Needs: program packages.
- [ ] **Fire, plasma, spinning cube** - Perhaps 2-5 frames a second (guess). `value 3 | M | package` Needs: graphics test.
- [x] **cowsay and fortune, done right** - Several words, pipes, box that fits, random quotes. `value 3 | S | package` Needs: shell language and $RANDOM.
- [ ] **Turtle graphics** - Draw with forward and turn, good for learning. `value 3 | M | package` Needs: graphics test.
- [ ] **Slides** - Show a text file as coloured slides. `value 3 | S | package` Needs: program packages.
- [ ] **ASCII art editor** - Logos and banners. `value 3 | S | package` Needs: program packages.
- [ ] **Demo mode** - One command that shows everything off. `value 3 | S | package` Needs: shell language.
- [ ] **Speed test and screen test** - Scores for drawing, memory and lists; colour bars. `value 3 | S | package` Needs: program packages.
- [ ] **Faster drawing and full screen** - Use the lower-level drawing module and the top 30 pixels. `value 3 | S | built in` Needs: graphics test.
- [ ] **Key tester and key remapping** - Find stuck keys, move keys around. `value 3 | S | package` Needs: program packages.

## 13. Games (original or generic)

- [ ] **Script games kit** - Commands to place text and read a key, so games can be written on the calculator. `value 4 | S | built in` Needs: shell language.
- [x] **Learn-Linux quest** - Each level is solved with real commands. The best match for Arch84. `value 4 | M | package` Needs: shell language.
- [x] **Snake** - Fast, only two or three draws per move. `value 4 | S | package` Needs: program packages; a good first test package.
- [x] **Mine-finding puzzle** - **DONE 2026-12-30: package `mines`**, in three sizes. `value 4 | S | package` Needs: program packages.
- [ ] **Sudoku, nonogram, sliding puzzles** - Puzzles made on the PC. `value 4 | M | package` Needs: program packages.
- [ ] **Roguelike dungeon** - Turn-based in text tiles. `value 4 | L | package` Needs: program packages; in parts.
- [ ] **Text adventures** - Stories as text files that friends can write. `value 3 | M | package` Needs: shell language or program packages.
- [ ] **Solitaire** - Cards drawn or as pictures. `value 3 | M | package` Needs: program packages.
- [ ] **Checkers, reversi, four in a row, chess** - Two players on one calculator; a chess computer would be weak and slow. `value 3 | L | package` Needs: program packages; in parts.
- [ ] **Paddle and ball, dodge, lander** - About five moving things. `value 3 | M | package` Needs: calculator test of held keys.
- [ ] **Mazes and block-pushing** - Few draws per move. `value 3 | S | package` Needs: program packages.
- [ ] **Hangman, guess, dice, tic-tac-toe** - Small enough for shell scripts. `value 3 | S | package` Needs: shell language, $RANDOM.

## 14. Making programs

- [x] **A test that compares with real Linux (new)** - Runs the same lines in Arch84 and in bash on the PC and lists the differences, so the broken list never grows back. `value 5 | S | PC side` Needs: nothing; run it in a safe folder.
- [x] **python prompt** _(plan)_ - Type Python inside Arch84. `value 4 | S | package` Needs: calculator test: do exec() and eval() work.
- [ ] **App starter kit** - Example app, short guide and a PC window that shows the calculator screen. `value 4 | M | PC side` Needs: app toolkit.
- [x] **git (small)** **DONE 2026-12-30: package `git`.** _(plan)_ - init add commit log diff status checkout, on the calculator only. `value 3 | L | package` Needs: diff, program packages; in parts.
- [ ] **Script checker** - sh -n, tracing and a small shellcheck. `value 3 | S | built in` Needs: parser.
- [ ] **What did that command cost?** - Modules loaded, memory and lists used. `value 3 | S | built in` Needs: nothing.
- [ ] **Bug report command** - One file with version, memory and last errors, without your private files. `value 3 | S | built in` Needs: crash notes.

## 15. With the PC plugged in

- [ ] **push and pull** _(plan)_ - Send files both ways while Arch84 runs. `value 5 | M | PC side` Needs: your yes to a bridge that does more than fetch.
- [ ] **One arch84 command on the PC** - install, update, backup, restore, screenshot, type, logs, repair. `value 4 | M | PC side` Needs: nothing.
- [ ] **Installer for a new person** - Finds the calculator, checks space, sends everything. `value 4 | M | PC side` Needs: evo_usb.py comes from another project and is downloaded separately. **Partly (Dec 23):** `archinstall` is the first half; the starter for an empty calculator is there (`a84update.py --starter`); it does not set up the PC side. Starter, uninstaller (`a84update.py`) and `archinstall` tried on the calculator.
- [ ] **Health check on plug-in** - Compares installed files with what should be there. `value 4 | S | PC side` Needs: read by exact name.
- [ ] **Live screen on the PC, pictures and GIFs** - Up to about 5 pictures a second. Great for showing off. `value 4 | M | PC side` Needs: nothing; it shares the cable with the bridge.
- [ ] **Type on the PC keyboard** - Live typing into Arch84; sending text already works. `value 4 | S | PC side` Needs: nothing.
- [ ] **Send a picture** - Shrinks a PC picture for wallpaper, icons and the viewer. `value 4 | S | PC side` Needs: nothing.
- [ ] **Arch84 on the PC with real files** - Same system in a PC terminal, moving your files back and forth. `value 4 | S | PC side` Needs: backup.
- [ ] **Web pages as plain text** - The PC strips the page first, then sends a short version. `value 4 | S | PC side` Needs: allowed sites only.
- [ ] **Faster link** - Denser screen frames and better packing; every online feature gains. `value 4 | M | PC side` Needs: calculator session. **Partly (Dec 23):** smaller index and downloads, no key presses for most of it.
- [ ] **curl and wget options** - curl -o -O -I -L -d, wget -c -i -P --spider, and a time estimate. `value 3 | S | built in` Needs: new bridge requests.
- [ ] **Drop folder and PC editor** - Files in a PC folder go to the calculator; edit there, send back. `value 3 | S | PC side` Needs: push and pull.
- [ ] **Is the bridge there?** - A sign in the prompt or bar, so commands do not wait 40 s for nothing. `value 3 | S | built in` Needs: a cheaper check than ping.
- [ ] **Offer things on plug-in** - Backup or update when you connect. `value 3 | S | PC side` Needs: a system rule that needs your admin password.
- [ ] **Weather, news, day plan** - A few hundred bytes, ready to read at school. `value 3 | M | PC side` Needs: you choose the services.
- [ ] **ask** _(plan)_ - A question to Claude, a short answer back. `value 3 | S | PC side` Needs: your account, set up together.
- [ ] **Run a chosen PC command (ssh style)** - Only from a list you write on the PC. `value 3 | M | PC side` Needs: your yes, because this is a security decision.
- [ ] **Deck, puzzle and notes builder** - PC text files become packages. `value 3 | S | PC side` Needs: cards, puzzles.


# Broken things to fix

Newer bugs, open and fixed, are in `docs/BUGS.md` (since December 27, 2026).

**Checked again for this list** (run on the PC version, or read directly in the code where it says so). Worst first.

- [x] **`cat > file` wipes the file.** It empties the file and then says "missing operand". This loses data.
- [x] **A startup file can shut Arch84 on every start.** `true; exit` in `~/.profile` ends it before you ever see a prompt, `true && poweroff` does too, and `true; reboot` sets off a restart each time. Only the first word of a line is checked. Way out: hold CLEAR during start. **Checked (Dec 26):** refused in startup files, wherever it stands in the line.
- [x] **A script can close all of Arch84.** `echo in; exit 3` in a script shuts the system down. A line that begins with `exit` is refused instead, and the script carries on. Same cause as above, so fix both inside the shutdown code.
- [x] **`poweroff --help` switches off**, and `reboot --help` restarts.
- [x] **`pacman -Su` breaks other packages.** An app that needs `lib<2.0` is left with lib 2.0. Real pacman refuses.
- [x] **`pacman -Su` overwrites a config file you edited**, with no `.pacnew` and no warning.
- [x] **`ls | wc -l` says 1**, and `ls | grep f` prints everything, because all names are on one line.
- [x] **Silent wrong answers from `tr`:** `[:lower:]` to `[:upper:]` turns foo into fpp; `tr -s` and `tr -cd` change nothing.
- [x] **Silent wrong answers from `grep` and `sed`:** patterns such as `^foo`, `[0-9]` or `[a-z]*` never match. The help says plain text only, but there is no warning.
- [x] **Wrong lines:** `tail -n +3` prints the last 3 lines, `head -n -2` prints nothing, `sed 2,1d` deletes nothing, `sed 2p f g` starts counting again for each file, and `\n` in a sed replacement becomes the letter n.
- [x] **Wrong maths:** `expr -7 / 2` gives -4 (real: -3), and `expr -7 % 3` gives 2 (real: -1).
- [x] **Options become files or folders:** `mkdir -v zz` makes a folder called `-v`, and `touch -c nope` makes `-c` and `nope`. **Partly (Dec 23):** touch is right; `mkdir -v` still makes a folder called -v. **Done (Dec 26).**
- [x] **Options become file names:** `cat -n`, `head -n1`, `tail -c`, `rm -v`, `rm -i`, `cut -s`, `nl -ba`, `du -h`. `rm -i` complains and then deletes without asking. `cp -v`, `cp -a`, `cp -rf` and `mv -v` do nothing but complain.
- [x] **`find` accepts nonsense:** `-type x` lists everything, and a second folder is ignored. **Checked (Dec 26):** both right.
- [x] **Empty and spaced variables:** `cp f $EMPTY` copies f onto itself and says OK; `cat $V` with "f g" looks for one file. **Partly (Dec 23):** `cp f $EMPTY` refuses now. **Checked (Dec 26):** `cat $V` splits, `cat "$V"` does not, as in bash.
- [x] **`${NOPE:-x}` and `${#HOME}` give nothing**, with no error. `$@`, `$*`, `$$` and `$!` print as they are.
- [x] **Scripts and pipes leak:** `cd`, `export` and `alias` in a script change your shell, and so does `cd /etc | cat`.
- [x] **Accepted but should fail:** `cp f f`, `cp f nd/` (makes a file nd), `cat f/`, `touch ""`, `cd d s`, `cd ""`. **Partly (Dec 23):** `cp f f` refuses; `cp f nd/` still makes a file. **Done (Dec 26).** (`cd ""` stays where it is, as in bash.)
- [x] **A missing last newline is forgotten:** `echo -n ab > n; cat n > m` gives 3 characters instead of 2.
- [x] **An alias with `;` does not work**, and `cat f nofile` shows the error before the text.
- [x] **pacman ignores or misreads options:** `-Qz` is accepted, `-Qm` lists normal packages, `-Qs` does not search, `-Sw` does not download, `--needed` and `--noconfirm` are taken as package names, `-S` never reinstalls, `-Rc` and `-Rdd` are refused, and a search with no hit reports success. **Partly (Dec 26):** -Qz refused, -Qs searches, -Ss without a hit fails; -Qm was right (packages you added). **Done (Dec 26):** -Rc, -Rdd, --needed; what it does not know is refused (-Sw too: a download is installed at once). -S does not reinstall, on purpose: downloads take minutes.
- [x] **Version order:** 1.a10 is not offered as an update to 1.a9; real `vercmp` says it is newer. `1:3.0-1` is refused. **Done (Dec 26):** the order of vercmp. No epochs (`1:3.0`) and no `-1`: our versions have neither.
- [x] **`fsck -r` repairs everything and still says "1 problem remain".** Seen on a system that had never been saved: the "problem" is only that nothing is saved yet. **Checked (Dec 26):** it says "no problems found".
- [x] **`/tmp` and `/run` keep their files** after a restart. **Done (Dec 26).**
- [x] **Ignored without a word:** `history 2`, `env X=1 cmd`, `hostname newname`, `uptime -p`, `neofetch --anything`, `df /`. **Partly (Dec 23):** all right but `neofetch --anything`. **Done (Dec 26).**
- [x] **Refused but normal on Linux:** `uname -m`, `date +%Y`, `ls --color`, `seq 1 0.5 2`, `test -s`, `test a -a b`, `expr 7 - 2 - 1`, `man 1 ls`, `unalias -a`, `cd -`, `echo -e`. **Partly (Dec 23):** all right; `ls` shows folders blue. 
- [x] **`export USER=root` makes you root** in the prompt and in whoami. **Done (Dec 26).**
- [x] **Package toys** (from their code): cowsay uses only the first word and no pipe, and its box does not grow; fortune always gives the same quote.
- [x] **Editor** (from its code): `s/a/b/` changes every match in the line, not just the first, and `\/` is not understood. **Done (Dec 26),** and `/g`.
- [x] **Smaller ones:** `find -name '[fg]'` finds nothing; `basename -s .txt a.txt` prints `-s`; `dirname a/b c/d` prints only the first; `touch -d yesterday f` makes three files; `ls l g` shows the folder before the file; `cat n n` puts pieces without a newline on separate lines; `pacman -Ss aa zzzz` ignores the second word.
- [x] **`wc -c` counts characters, not bytes**, so an accented e counts as 1 instead of 2. **Done (Dec 26).**
- [x] **A script cannot read what is piped into it:** `echo in | ./s` fails.
- [x] **`pacman -R` deletes a config file you edited**, with no `.pacsave`.

**Reported by the reviewers, not run again:**

- [ ] A line `Q="a b"` in `/etc/environment` keeps the quote marks. Any text file can be run as a script. `wc` columns are wider than the real ones, and `ls -la` leaves out `.` and `..`. **Partly (Dec 26):** the quotes, and `.` and `..` in `ls -a`. **(Dec 26):** the columns of `wc`. Left: a text file without the x right runs as a script.
- [x] Some result numbers differ from the real commands (cut, tr, sed, man, unalias). **Done (Dec 26).**

# What Linux has and no plan had (2026-12-27)

Found by comparing a list of Linux commands with the commands, packages and plans here, and by trying shell features on the PC. All could exist in the flash build.

### Shell
- [x] **${!A}, $LINENO, $PPID, $_, $-** - The first is an error, the others are empty or wrong. `value 3 | S | built in` Needs: nothing. **Done (Dec 27).**
- [ ] **|&, case with ;& and ;;&, printf %q** - Today these are errors. `value 2 | S | built in` Needs: nothing. **Partly (Dec 27):** `|&`, `;&` and `;;&`.
- [x] **** and [[:alpha:]] in file names** - `shopt -s globstar`, and the letter groups. `value 3 | S | built in` Needs: nothing. **Done (Dec 27):** always on, no `shopt` needed.
- [ ] **compgen, complete, disown, suspend, coproc** - Own Tab completion; the last three belong to jobs. `value 2 | M | built in` Needs: F11 for the last three.

### Commands
- [ ] **chroot, runuser, sudoedit, newgrp, sudo -l and -i** - `sudo -l` is taken for a command today. `value 3 | S | built in` Needs: F12. **Partly (Dec 27):** sudo -l; -i was there.
- [ ] **groupdel, groupmod, gpasswd, chage, chfn, nologin, faillock** - The rest of the account tools. `value 2 | S | package` Needs: F12.
- [ ] **crontab, batch, systemd-run, systemd-cat, systemd-tmpfiles** - Beside timers. `value 2 | S | built in` Needs: F11a.
- [ ] **pidof, pstree, pmap, slabtop, fuser, setsid, chrt, taskset, prlimit** - Tools for real processes. `value 2 | S | package` Needs: F11.
- [ ] **mkfifo, mknod, flock** - Named pipes and locks: useful once two jobs run. `value 2 | M | package` Needs: F11.
- [ ] **sftp, telnet, netstat, arp, resolvectl** - Beside nc and ssh. `value 2 | S | package` Needs: a network of its own.
- [ ] **gpg, openssl, age, sha512sum** (pwgen, uuidgen: done) - `enc` for one file, keys, good passwords. `value 3 | M | package` Needs: F13 shares the C code.
- [ ] **getfacl, setfacl, getcap** - Rights finer than rwx. `value 1 | M | package` Needs: nothing.
- [ ] **dir, vdir, dircolors, hostid, pinky, ptx, stdbuf, basenc** - The last of coreutils. `value 1 | S | package` Needs: nothing.
- [ ] **col, colrm, ul, namei, lslogins, lsns, lsmem, blkid, fallocate, getopt, scriptreplay** - The last of util-linux. `value 1 | S | package` Needs: nothing.
- [ ] **bzip2, xz, zstd, cpio, ar** - Beside gzip; unpacking needs C to be quick. `value 1 | M | package` Needs: the third code part.
- [ ] **sdiff, iconv, dos2unix, envsubst, pv, parallel, entr, inotifywait, rlwrap, tig** - Small text and work tools. `value 2 | M | package` Needs: F11 for parallel, entr, inotifywait.
- [ ] **rg, btop, zoxide, stow, mc, starship, banner** - Well-known extras; some have a planned cousin (grep -r, htop, z). `value 2 | M | package` Needs: nothing.
- [ ] **strace, ltrace, gdb** - For Python programs: show each file and command a program uses. `value 2 | M | package` Needs: nothing.
- [ ] **sensors, acpi, lspci** - (`acpi` done 2026-12-29.) Battery and temperature, if the calculator tells. `value 2 | M | package` Needs: a test on the calculator.
- [ ] **pacdiff, paclog, updpkgsums** - The last of pacman-contrib and makepkg. `value 2 | S | package` Needs: nothing.
- [ ] **setfont, setterm, loadkeys, showkey, agetty** - Another font is possible now that C draws the letters. `value 2 | M | package` Needs: a test on the calculator.

### Files and folders
- [ ] **/etc/shells, hosts, services, environment, bash.bashrc, skel** - And group, sudoers, fstab from the start, not only when a tool writes them. `value 2 | S | built in` Needs: nothing.
- [ ] **/dev/urandom, /dev/random, /dev/tcp/HOST/PORT** - The last one needs a network of its own. `value 3 | S | built in` Needs: nothing for the first two. First a good source of random numbers (key timing): today they start from the clock, so passwords made from them could be guessed. pwgen and uuidgen wait for it too. **Done (2026-12-29), native:** random and urandom, from the chip's own generator, so pwgen and uuidgen are there too. Left: /dev/tcp.
- [ ] **/lib, /sbin** - Links to /usr, as on Arch. `value 1 | S | built in` Needs: nothing.

## Compared with a real Arch system (2026-12-29)

Asked for by the owner. The programs of 60 packages on the owner's PC (`pacman -Ql`) against Arch84 with all its packages; 60 lines of shell against bash; 100 usual paths.
Arch84 knows 119 of 735 program names: 66 of 102 in coreutils, all of findutils and grep. Most of the rest has nothing to act on here (disks, kernel, compiler tools,
`gprofng`, `mkfs`). Below is only what is worth having and was not in this list, or was easy to miss. Tried on the PC, not on a calculator.

- [ ] **Long options** (`ls --all`, `sort --reverse`, `grep --count`, `uname --all`) - The largest gap: of 42 common ones 29 are refused. One table for each command,
  from the long name to the letter, read by one shared reader (section 1, "One shared option reader"). `value 5 | M | built in` Needs: nothing.
- [ ] **trap** - `trap 'rm $tmp' EXIT` is taken without a word and never runs. INT (CLEAR) and ERR too. `value 4 | S | built in` Needs: nothing.
- [ ] **`<(command)`** - `diff <(ls a) <(ls b)`, `mapfile -t l < <(cmd)`: an error today. A hidden file in /tmp is enough. `value 4 | S | built in` Needs: nothing.
- [ ] **exec 3> FILE, >&3** - Files that stay open under a number. `value 3 | M | built in` Needs: nothing.
- [ ] **select, printf -v, printf %q and %(...)T, ${x@Q}, declare -n, $((16#ff)), [ -v X ], type -t, ~user, ${!PRE*}, $OSTYPE, caller** - Errors or empty today. `value 3 | M | built in` Needs: nothing.
- [ ] **shopt: nullglob, extglob, dotglob; umask, ulimit, hash, times, enable** - Scripts call them at their start; they should at least not fail. `value 3 | S | built in` Needs: nothing.
- [ ] **type and command -v for `[[`** - "not found" today, though it works. `value 1 | S | built in` Needs: nothing.
- [ ] **Permissions, the rest**: the group's bits never count (only owner and others), no `chgrp`, no `umask`, `ls -l` shows no owner and group, `./script` runs without x.
  `value 4 | M | built in` Needs: a place for the group in the save format (today the mode and the owner are one number).
- [ ] **A Python program can step around permissions** - `python -c "sh.vfs.uid = 0; ..."` writes into /etc without sudo (tried). Packages use `sh` that way on purpose.
  Closing it needs a guarded `sh` for programs of normal users; complete only with a second MicroPython or checks in C. `value 3 | L | built in` Needs: F11 decided.
- [ ] **pacman helpers: pacman-conf, paclist, pacsearch, pacsort, repo-add, repo-remove** - Beside the planned pactree, paccache, checkupdates. `value 2 | S | package` Needs: nothing.
- [ ] **run0, systemd-inhibit, systemd-escape, systemd-id128, systemd-detect-virt, systemd-cgls, systemd-ac-power, busctl** - Small ones that fit. `value 2 | S | package` Needs: F11 for some.
- [ ] **Accounts: chpasswd, newusers, pwck, grpck, lastlog2, getent** - Beside groupadd and friends. `value 1 | S | package` Needs: nothing.
- [ ] **zless, zgrep, zdiff, gunzip, bzcat, xzcat, zipinfo** - Once gzip is there. `value 1 | S | package` Needs: gzip.
- [ ] **vimtutor, pydoc, python3 as a name, manpath, mandb, tset, infocmp, renice, ionice, tload, pwdx, pidwait, prtstat, hardlink, mcookie, lsfd, lslocks, rev-parse of git** - The last small ones. `value 1 | S | package` Needs: nothing.
- [ ] **Usual files that a new system does not have** - os-release, arch-release, hosts, group, shells, issue, motd, machine-id, locale.conf, localtime, login.defs, makepkg.conf, pacman.conf,
  profile.d, skel, sudoers, services, resolv.conf in /etc; zero, full, tty, stdin, stdout, stderr, fd, shm in /dev; cpuinfo, loadavg, stat, cmdline, self, swaps, filesystems, sys/kernel/hostname in
  /proc; /sbin, /lib, /mnt, /opt, /srv, /sys, /usr/local/bin, /usr/share/doc and licenses, /var/tmp, /var/spool. (The bare tree of the PC tests; `archinstall` makes some of them.)
  Generated when read, as /proc is, so they take no memory. `value 3 | M | built in` Needs: nothing.

## Which Linux packages could Arch84 have? (2026-12-29)

Asked for by the owner. Looked at: the 1,500 packages that most Arch systems have (pkgstats.archlinux.de), what is usual on a CachyOS desktop, and well-known terminal
programs. Most of the 1,500 are libraries, drivers, codecs and parts of desktops: nothing for a calculator. Below: programs worth having that no list here had yet.
"Small version" means written anew in Python or C with the commands one really uses; the originals are 1 to 100 times larger than the whole calculator. Not tried, judged only.

**First, because they are useful every day or without a computer** (from the lists above, `qrencode` as "QR code maker" and `units` belong here too):

- [x] **git (small)** **DONE 2026-12-30: package `git`.** - init, add, commit, log, diff, checkout, branch, for a folder of notes or programs; the time travel of BIG_PLAN B10 gives the store. `value 4 | L | package` Needs: B10's snapshots.
- [ ] **sqlite (small SQL)** - Tables with select, where, order by, insert, for marks, words, collections. `value 4 | L | package` Needs: nothing.
- [ ] **lua** - The real thing: Lua 5.4 in C is about 200 KB, the only full language of Linux that fits beside Python. `value 4 | L | package` Needs: C packages that load from the Archive.
- [x] **gnuplot (small)** - `plot sin(x), "data"` from the shell, points from a file or a pipe. **Done:** `plot`, see above. `value 4 | M | package` Needs: nothing.
- [ ] **numbat** - Numbers that carry their unit through a sum: `60 km / 45 min`. Beside the planned `units`. `value 4 | M | package` Needs: nothing.
- [ ] **calcurse, taskwarrior, remind** - A diary and tasks with dates, reminders through `at`. `value 4 | M | package` Needs: atd (done).
- [ ] **pass** - Passwords in encrypted files, one master password. `value 3 | M | package` Needs: F13 (encryption).
- [ ] **frotz** - Plays the text adventures of the 80s and the free ones of today (Z-machine, story files of 50 to 300 KB); a real interpreter is small. `value 4 | L | package` Needs: story files with a free licence.
- [ ] **nethack-like: rogue** - NetHack is 3 MB; the original Rogue is about 100 KB of C. `value 4 | L | package` Needs: C packages.

**Good and small:**

- [ ] **hyperfine** - Runs commands many times and compares them; useful for Arch84 itself. `value 3 | S | package` Needs: nothing.
- [ ] **hexyl, sd, tokei, delta** - Hex in colour, simple replacing, counted lines, coloured diffs. `value 3 | S | package` Needs: nothing.
- [x] **fish-style typing** **DONE 2026-12-30** (`A84FZ`: old commands and files by some of their letters, below the line; no colours while typing) - Grey suggestions from the history, colours while typing: what people like about fish and zsh, without a second shell. `value 4 | M | built in` Needs: nothing.
- [ ] **micro** - An editor with menus and usual keys (cut, copy, paste, undo) beside edit and a small vim. `value 3 | M | package` Needs: nothing.
- [ ] **ranger, lf, nnn** - `files` with a preview beside it and keys to copy, move, rename. `value 3 | M | package` Needs: nothing.
- [ ] **duf, plocate, screenfetch, cbonsai, asciiquarium** - df in colour, find from an index, and things to show off. `value 2 | S | package` Needs: nothing.
- [x] **logrotate, snapper, btrfs-assistant** - The journal has its limit already; `snapshot` (2026-12-29) makes one before each pacman. `value 3 | M | built in` Needs: B10.
- [ ] **aspell, hunspell** - English words are 500 KB packed small: 50,000 words fit the Archive, not more languages. `value 3 | M | package` Needs: a free word list.
- [ ] **hledger** - Money in text files. `value 2 | M | package` Needs: nothing.
- [ ] **chafa, imagemagick** - Pictures: the PC makes them small, the calculator shows 320x240. Part of it is `convert`. `value 3 | M | package` Needs: nothing.
- [ ] **gnuchess** - Beside the chess for two in the catalogue: one that plays itself, in C. `value 3 | L | package` Needs: C packages.
- [ ] **groff, texinfo, pandoc** - Only the part people see: Markdown as a page with headings, lists and colours (`glow`). `value 3 | S | package` Needs: nothing.
- [ ] **yq, xmllint** - After jq. `value 1 | S | package` Needs: jq.

**Only with the computer on the cable** (the bridge does the work, the calculator shows it):

- [x] **lynx, w3m** **DONE 2026-12-30: package `lynx`**, with a start page of its own (`tools/mklynx.py`) - Web pages as text with links to follow. `value 4 | M | package` Needs: the bridge has to allow more hosts, which is the owner's decision.
- [ ] **github-cli** - Issues and pull requests of a repository to read. `value 2 | M | package` Needs: more hosts.
- [ ] **newsboat, weechat, irssi, mutt** - News, chat, mail to read. `value 2 | L | package` Needs: more hosts and a safe place for passwords (F13).
- [ ] **openssh (client), mosh** - A shell on the PC from the calculator, through the bridge. Useful and dangerous: only with the owner's yes for each. `value 3 | L | package` Needs: own network (BIG_PLAN).
- [ ] **speedtest, aria2** - The speed of the cable; downloads that go on where they stopped. `value 2 | S | package` Needs: nothing.

**Not possible, or without a point here:** browsers, desktops (KDE, GNOME, Hyprland) and their programs, Wayland, X and drivers; Steam, Wine, emulators of PCs (qemu), docker, flatpak;
music, films and recording (no sound, a slow screen); Bluetooth, WiFi, VPN, firewalls and network tools (there is no network hardware); boot loaders, disks and their file systems;
node, java, rust, go, perl, ruby, gcc, cmake (too large: the C compiler of B10 is a small one of our own); clamav (its list alone is 200 MB).

# Impossible, and why

**Written for the older build. In flash (native) these are possible or done:** things in the background, Ctrl-Z and pipes that run at the same time (BIG_PLAN F11),
reading the Archive in place, updating while Arch84 stays open (done), encrypted files (F13), connections by host and port through the PC (BIG_PLAN).

- **Real Arch packages and programs** (bash, vim, git, Python from Arch): made for PC processors and the Linux kernel. We write small look-alikes.
- **Things running in the background**, Ctrl-Z, signals, live `tail -f` of a changing file: no threads or processes are known. Work can be queued or done between prompts.
- **Pipes that run at the same time:** each step finishes before the next one starts, so `yes | head` would never end unless `yes` gets a limit or commands are rewritten.
- **Timers or cron while Arch84 is closed**, or the calculator is off.
- **Reading saves straight from the Archive:** tried on the calculator, Python stops with an error that cannot be caught. Program files can be loaded from there, which is why the restore idea uses those.
- **Installing new programs without the PC, or updating while Arch84 stays open:** Python cannot create programs, and any USB transfer closes Arch84. Text packages already in the Archive do work at school.
- **Real security** from passwords, sudo, chmod or a lock screen: anyone can leave Python and read or clear the memory. They are for the feel. (Native: passwords are real inside Arch84 since 2026-12-29, but the saved files can be read from outside until F13.)
- **Direct internet, Wi-Fi, servers, real ssh, streaming or a real browser:** everything goes through the PC at about 25-45 bytes a second.
- **Movable windows, real X11 or Wayland desktops, video:** each draw takes about 5-15 ms and no usable hidden drawing buffer is known. One app at a time or two still tiles is realistic.
- **A smaller terminal font:** Python gives us one size. Letters drawn as pictures would take about 0.3 s a line.
- **Sound, mouse, touch.** The project's notes say there is no audio, and the keypad is the only input.
- **Saving pictures on the calculator:** that call is not supported. Drawings can be saved as text.
- **A clock that keeps going when Arch84 is closed:** the time must come from you or the PC. It can only guess from the last known time.
- **nice, ulimit, drivers, kernel modules, disk partitions, btrfs:** nothing on the calculator for them to act on.
- **Copying all of the AUR:** too big, too slow, wrong format.

Native: the screen's brightness is a register (0x40104000) that an app can set; not used yet. The battery level is found (2026-12-29: `acpi`). Unknown rather than impossible: calculator-to-calculator play. No call for it has been found.

# One calculator session that answers most questions

- [x] Do `exec()` and `eval()` work? This decides how packages and the python prompt are built.
- [ ] Are the ready-made `re` and `hashlib` modules there? An earlier probe found that only `array` loaded out of the few it tried, so do not count on them.
- [ ] Which keys report being held, and what does the ON key do to a running program?
- [ ] Which 2nd+key combinations are really free for the missing symbols?
- [ ] Which special characters can the font draw?
- [ ] Do line, polygon, pixel and save/restore-screen calls work, and how fast? Can the top 30 pixels be used?
- [ ] Do the names L1-L6 work from Python?
- [ ] Can a backup stored as a program file in the Archive be loaded back?
- [ ] What happens on auto power-off, and how long does a full save take?
- [x] Does `ARC84BAK` really boot? In the emulator yes, nothing has to be unarchived (`emu/rescuetest.py`)
- [ ] How much memory is left with a normal amount of your own files?

# Suggested build order

Your order stays: backups, shell language, packages and updates, everyday commands, services and users, desktop. Things I would move are marked **(change)**.

**Wave 0: nothing gets lost**
1. Save bug (A1) and emulator tests (A2), and the test that compares Arch84 with real Linux.
2. backup and a proven restore, then the RAM-clear card.
3. **(change)** The small dangerous bugs: `cat > file`, startup lockout, `exit` in scripts, `poweroff --help`, and pacman breaking dependencies.
4. **(change)** The missing keys, because the shell language cannot be typed without them.
5. **(change)** The calculator session above, before packages are designed.
6. **(change)** Decide the new save format once: dates, rights, owner, links. Build it later, in wave 3.

**Wave 1: the shell**
1. **(change)** Cancel a running command, before any loops exist.
2. Shared option reader, screen-or-pipe flag, `ls` in a pipe.
3. The parser, then variables, patterns, `$( )`, `$(( ))`, if, loops, functions, `read`, `source`, redirects.
4. **(change)** `less`, history search, wrap at spaces, own prompt, coloured ls. They are small, need nothing else, and make every later test easier.

**Wave 2: packages and updates**
1. Package format decided once: programs, config files to keep, versions, groups, memory needed, file names, removal.
2. One small program as the first test. Snake or cmatrix would do, and it is something to show.
3. Repositories, prompt before installing, `pacman -Syu` with a way back, signatures.
4. School pack and automatic builds.

**Wave 3: everyday commands**
1. The new save format, so `ls -l`, `find`, `touch` and `ln` can be finished properly.
2. Search patterns, then the rest of grep, sed and find; xargs, fzf, tree, sleep, awk, bc, diff.
3. **(change)** The app toolkit here instead of at the desktop, then files, calc and notes. They are useful at school long before there is a desktop.

**Wave 4: a real system**
systemctl, journalctl, timers, accounts, sudo, chmod, guest mode, boot menu, better man pages, first-start setup.

**Wave 5: desktop**
startx, launcher, terminal, status bar, files and edit with menus, settings, wallpaper.

**Any time, on the PC**
push and pull, the single `arch84` command, live screen, sending pictures. These need little or no calculator memory, so they can fill gaps between waves.

**Fun, a little after every wave from 2 on**
One effect or game each time, so there is always something new to show.

# Questions for you

1. Is one new save format all right, for dates, rights, owner and links together? Old saves would be converted.
2. May the PC bridge do more than fetch pages: take files from the calculator, run commands from a list you write, answer questions?
3. Who keeps the key that signs updates? It should be you, and it must be backed up.
4. Which licence should the project have, so friends can add packages?
5. After the shell, what do you want first: school apps (calc, notes, files) or showing off (games, effects)?

# Someday (value 1-2)

Kept so nothing is forgotten. Many are small and can ride along with something else.

### From 3. Shell language

- [ ] **[[ ]] tests** - Friendlier conditions with patterns. `value 2 | S | built in` Needs: parser.
- [x] **Lists of values a=(x y z)** - Arrays. `value 2 | M | built in` Needs: variables. **Done (Dec 27):** arrays with numbers or names, slices, `mapfile`, `read -a`.
- [ ] **eval, exec, : , trap, select** - Rarer script tools; select makes number menus. `value 2 | S | built in` Needs: parser. **Partly (Dec 27):** all but select.
- [ ] **declare, readonly, export -p and -n** - Mark and list variables. `value 2 | S | built in` Needs: variables. **Partly (Dec 27):** all but export -p and -n.
- [ ] **Several redirects, noclobber, <( )** - More than one redirect per command. `value 2 | S | built in` Needs: nothing.
- [x] **pipefail, PIPESTATUS, no leaks from pipes** - cd or export inside a pipe stays there. `value 2 | S | built in` Needs: parser. **Done (Dec 27).**
- [x] **Queued jobs: &, jobs, wait, fg, kill %1** _(plan)_ - Runs things one after another between prompts, not at the same time. `value 2 | M | built in` Needs: parser. **2026-12-29:** native: real jobs instead, BIG_PLAN F11.
- [ ] **$'a\tb', ~user, ~+, X=~/f** - Rare quoting and home-folder forms. `value 1 | S | built in` Needs: parser. **Partly (Dec 27):** `$'...'`.
- [ ] **umask, ulimit, hash, times, bind, shopt, enable** - Small built-ins people rarely type. `value 1 | S | built in` Needs: file rights for umask.

- [ ] **mapfile, readarray, typeset, printf -v, caller** (found missing 2026-12-27) - With arrays and declare. `value 1 | S | built in` Needs: arrays. **Partly (Dec 27):** mapfile, readarray, typeset.

### From 4. Typing, history, Tab and the prompt

- [ ] **Skip history on purpose** - HISTCONTROL, HISTIGNORE, and a leading space for private lines. `value 2 | S | built in` Needs: nothing.
- [ ] **Logout script and starter files** - ~/.bash_logout and /etc/skel. `value 2 | S | built in` Needs: nothing.

### From 5. The commands you already have, finished

- [x] **uniq, wc, nl, rev options** - uniq -u -i -f -s -w, wc -m -L, nl -b -w -s. `value 2 | S | built in` Needs: option reader.
- [ ] **seq and expr, the rest** - seq -w -s -f, decimals, more than 2000; expr with several operators, length, substr, index, match. `value 2 | S | built in` Needs: option reader. **Partly (Dec 23):** all but seq -f.
- [ ] **touch, basename, dirname, tee, sync options** - touch -c -d -t -r, basename -a -s, dirname A B, tee -i, sync FILE. `value 2 | S | built in` Needs: file dates for some. **Partly (Dec 23):** touch -c -r, basename, dirname, tee -i; no touch -t.
- [ ] **Screenful editor help and syntax colour** - A nano-style bottom bar and coloured scripts. `value 2 | S | built in` Needs: one extra draw call per colour per row.
- [ ] **Exact messages and result codes** - Match the real wording and numbers, such as 126. `value 1 | S | built in` Needs: file rights.

### From 6. New everyday commands

- [ ] **patch, diff3** - Apply or merge changes. `value 2 | M | package` Needs: diff.
- [ ] **jq** _(plan)_ - Pick values out of JSON. `value 2 | M | package` Needs: program packages.
- [ ] **od, hexdump, xxd, strings** _(plan)_ - Look at raw characters. `value 2 | S | package` Needs: program packages. **Partly (Dec 23):** hexdump.
- [ ] **csplit, tsort, mktemp, truncate, install, dd, shred, factor, nproc, arch, tty, link, unlink, pathchk** _(plan, most of them)_ - The small rest of coreutils; factor also suits maths class. `value 2 | S | package` Needs: program packages. **Partly (Dec 24):** tsort mktemp truncate factor nproc arch tty.
- [ ] **rename, whereis, look, locate, updatedb** _(plan, some)_ - Rename many files, find programs and words. `value 2 | S | package` Needs: program packages. **Partly (Dec 23):** look.
- [ ] **bat, eza** - Prettier cat and ls. `value 2 | S | package` Needs: coloured ls and less first.
- [ ] **shutdown, halt, logout, exit aliases** - Other names for leaving, with -r, -c and a --help that does not switch off. `value 2 | S | built in` Needs: nothing. **Partly (Dec 24):** logout; --help everywhere.
- [ ] **script (record a session)** - Save what you typed and saw to a file. `value 2 | S | package` Needs: nothing.
- [ ] **Split screen** - Two panes of about four rows each. `value 2 | M | package` Needs: tabs.
- [ ] **ed, m4, expect, getent, lsof, mesg, wall (new)** - Classic tools almost nobody will type here; listed for completeness. `value 1 | M | package` Needs: program packages.

### From 7. Packages and updates

- [ ] **Second mirror, reflector** - A fallback if GitHub is down. `value 2 | S | PC side` Needs: nothing.
- [ ] **Package templates and version bump tools** - Start a new package quickly. `value 2 | S | PC side` Needs: nothing.

### From 8. A real system: services, users, logs, clock

- [ ] **hostname NAME, hostnamectl, timedatectl, localectl, hwclock** - Change name, time zone and keys by command. `value 2 | S | built in` Needs: nothing. **Partly (Dec 23):** hostname NAME.
- [ ] **useradd, userdel, usermod, passwd, groupadd, chsh, visudo** - Manage accounts. `value 2 | M | package` Needs: accounts. **Partly (Dec 23):** useradd userdel. **2026-12-29:** passwd too.
- [ ] **last, lastlog** - Login and crash history. `value 2 | S | package` Needs: journal.
- [ ] **User services, tmpfiles.d, logout hooks** - Smaller systemd features. `value 2 | S | package` Needs: systemctl.
- [ ] **Quiet boot, splash, logo** - Prettier start; each step adds a little to 54 s. `value 2 | S | built in` Needs: nothing.
- [ ] **sysctl, /sys, /dev/fb0, /dev/input** - Settings and hardware as files. `value 2 | M | package` Needs: program packages for the last two.
- [ ] **lscpu, lsusb, lsblk, inxi, vmstat** - Friendly hardware facts. `value 2 | S | package` Needs: nothing; the plan chose to skip disk and CPU tools.
- [ ] **chattr +i, lsattr** - Lock a file against changes. `value 2 | S | built in` Needs: file rights.
- [ ] **swapon, swapoff** - Show the existing paging code as swap; the gain is small. `value 2 | M | built in` Needs: an app that needs it.
- [ ] **Missing folders /mnt /opt /srv /sys /usr/local/bin** - For looks; PATH already points to one of them. `value 2 | S | built in` Needs: comes with the new save format.
- [ ] **Old versions of /etc (etckeeper), alternatives** - Track and choose settings. `value 2 | S | package` Needs: snapshots or git.
- [ ] **kill, pkill, pgrep, nice, nohup** - **`kill` works with jobs in the flash build (2026-12-29).** Names only; they could unload a module or drop a queued job. `value 1 | S | package` Needs: queued jobs.
- [ ] **Language and number style (locale)** - Translated messages. `value 1 | M | package` Needs: messages are fixed in the code.

- [ ] **findmnt, mountpoint, killall, loginctl** (found missing 2026-12-27) - Small ones beside mount, kill and systemctl. `value 1 | S | built in` Needs: nothing.

### From 9. Help and learning

- [x] **apropos, whatis, info** - The usual names for man -k. `value 2 | S | built in` Needs: nothing. **Partly (Dec 26):** apropos, whatis.
- [ ] **Website made from the man pages** - With the package list. `value 2 | S | PC side` Needs: nothing.
- [ ] **pacstrap, genfstab, arch-chroot walk** - The manual Arch install, for fun. `value 2 | M | package` Needs: mount. **Partly (Dec 23):** pacstrap.

### From 10. School, unplugged

- [ ] **Truth tables** - Type a logic rule, see its table. `value 2 | S | package` Needs: program packages.
- [ ] **Lab logger** - Type measurements with times, plot them later. `value 2 | S | package` Needs: plot.
- [ ] **Vocabulary and typing trainer** - Practise words or the alpha keypad. `value 2 | S | package` Needs: cards could do half of it.
- [ ] **Import TI's last regression** - Use it in calc or plot. `value 2 | S | package` Needs: calculator test.
- [ ] **Every TI list as a file under /mnt** - Names must be written in a settings file. `value 2 | M | built in` Needs: tilist, mount.

### From 11. Desktop (startx)

- [ ] **Graphical login (like SDDM)** - Pick shell or desktop at start. `value 2 | S | package` Needs: startx, accounts.

### From 12. Looks, themes and showing off

- [ ] **Aquarium, small pet, fake hacker typing, flipbook, title fonts** - Toys. `value 2 | M | package` Needs: program packages.
- [ ] **Colour-blind and large-text help** - Symbols next to colours; truly large text needs pictures. `value 2 | S | built in` Needs: themes.

### From 13. Games (original or generic)

- [ ] **Shared high scores** - One file format for all games. `value 2 | S | package` Needs: one game.

### From 14. Making programs

- [ ] **make** - Small rule files. `value 2 | M | package` Needs: file dates.
- [ ] **Tiny languages (new)** - A small Forth, BASIC or Lisp to play with. `value 2 | M | package` Needs: program packages.

### From 15. With the PC plugged in

- [ ] **ping HOST, ip, ss, nmcli, dig, nslookup, whois, host, traceroute** - The PC looks things up for you. `value 2 | S | PC side` Needs: new bridge requests.
- [ ] **A PC folder under /mnt/pc, rsync, scp** - Works, but very slow. `value 2 | M | PC side` Needs: push and pull, mount.
- [ ] **mkinitcpio -P** - Arch's name for rebuilding the boot bundle. `value 2 | S | PC side` Needs: nothing.
- [ ] **Windows and Mac tools, Arch package of the PC tools** - So friends without Linux can join. `value 2 | M | PC side` Needs: those machines to test on.
- [ ] **Many icons in one file** _(plan A8)_ - Drawing got slower with about 430 picture files. `value 2 | M | PC side` Needs: calculator test.
- [ ] **File locking with a password** - Light protection only, and slow. `value 2 | M | package` Needs: must be labelled honestly.
- [ ] **Text web browser with links** - Summaries only at this speed. `value 2 | M | PC side` Needs: web pages as plain text.

