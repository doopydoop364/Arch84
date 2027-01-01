# The Arch84 manual

How to use Arch84, from the first key to your own programs. No Linux knowledge needed.

**No calculator at hand?** Everything here except the parts marked *(calculator)* also works in the browser: https://doopydoop364.github.io/Arch84/demo/

1. [Starting and leaving](#1-starting-and-leaving)
2. [The keys](#2-the-keys)
3. [Your first five minutes](#3-your-first-five-minutes)
4. [Files and folders](#4-files-and-folders)
5. [Writing: the editor](#5-writing-the-editor)
6. [Saving, and getting things back](#6-saving-and-getting-things-back)
7. [The desktop](#7-the-desktop)
8. [Getting more programs](#8-getting-more-programs)
9. [Maths](#9-maths)
10. [For school](#10-for-school)
11. [Games](#11-games)
12. [Putting commands together](#12-putting-commands-together)
13. [Your own programs](#13-your-own-programs)
14. [Several things at once](#14-several-things-at-once)
15. [Making it yours](#15-making-it-yours)
16. [Users, passwords and sudo](#16-users-passwords-and-sudo)
17. [Clock and internet](#17-clock-and-internet)
18. [Updating and removing Arch84](#18-updating-and-removing-arch84)
19. [When something goes wrong](#19-when-something-goes-wrong)
20. [All commands](#20-all-commands)

In the examples, `$` stands for the prompt: type what comes after it, then press ENTER. The lines below it are the answer.

## 1. Starting and leaving

Installing is described in the [README](../README.md#installing-it-native). After that *(calculator)*:

1. After each restart of the calculator, run `EVOSETUP` once in the Python App, then leave that app.
2. Open EVOKER and choose **ARCH84**. About two seconds later the prompt is there:

       [evo@arch84 ~]$

   That is: your name, the name of the calculator, and the folder you are in. `~` is your home folder.

To leave, type `exit` or press 2ND + ON. Both save your files first. On battery power Arch84 also leaves by itself after 5 minutes without a key, and saves.

When the Archive is nearly full, Arch84 cleans it at the start, by itself if the battery has 60% or more (20% on the cable). Do not reset the calculator
meanwhile. CLEAR in the first three seconds: not now. With a low battery it asks first: plug it in, then ENTER. With EVOKER 2 you are back in its list
afterwards: start ARCH84 again.

## 2. The keys

Letters are the green ones on the keys: press ALPHA, then the key.

| To get | Press |
|---|---|
| one small letter | ALPHA, letter |
| many letters | 2ND, ALPHA: stays on until you press ALPHA again |
| a capital letter | 2ND after ALPHA, then the letter |
| space | mem, or ALPHA and 0 |
| delete the character before | DEL |
| complete a name | MODE (this is TAB) |
| the command before | up |
| find an older command | type its beginning, 2ND + ENTER |
| take one of the lines shown below what you type | DOWN, then ENTER |
| start or end of the line | 2ND + left, 2ND + right |
| scroll back | 2ND + up, 2ND + down |
| **stop what is running** | **hold CLEAR** |
| force Arch84 to end | hold 2ND + CLEAR for a second; what was not saved is lost |

While you type, up to three old commands and files that have those letters appear below the line: `cat no` finds `cat d/e/notes.txt`. They are only an offer: go on typing, or press DOWN.
Without them: `echo SUGGEST=0 | sudo tee -a /etc/environment`, from the next start on.

The signs a shell needs are on keys that calculators use for something else:

| Key | Sign | Key | Sign | Key | Sign |
|---|---|---|---|---|---|
| y= | `"` | sin | `\|` | (-) | `_` |
| window | `'` | cos | `<` | stat | `~` |
| zoom | `$` | tan | `;` | 2ND 1 | `!` |
| trace, math | `>` | x² | `\` | 2ND 2 | `@` |
| graph | `=` | vars | `&` | 2ND 3 | `#` |
| 2ND ( ) | `{ }` | 2ND − + | `[ ]` | 2ND 5 | `%` |

`keys` shows this table on the calculator.

## 3. Your first five minutes

```console
$ echo hello
hello
$ mkdir school
$ cd school
$ echo "read page 12" > homework.txt
$ cat homework.txt
read page 12
$ ls
homework.txt
$ cd
```

You have made a folder, gone into it, written a file, read it, and gone home again. Now save:

    $ sync

Three things to remember:

- **`help`** lists all commands, **`man ls`** explains one of them, and `man -k word` searches.
- **Up** brings back the last command, **MODE** completes a name you began to type.
- **CLEAR** leaves nearly everything.

To learn it by playing: `sudo pacman -S quest`, then `quest`. It has 24 levels, each solved with real commands.

## 4. Files and folders

| Command | What it does |
|---|---|
| `ls`, `ls -l`, `ls -a` | what is here; with sizes and dates; with hidden files too |
| `cd folder`, `cd ..`, `cd`, `cd -` | go into it, one up, home, back to where you were |
| `pwd` | where am I? |
| `cat file`, `less file` | show a file; page through a long one (CLEAR leaves) |
| `cp a b`, `cp -r a b` | copy a file, a folder |
| `mv a b` | rename or move |
| `rm a`, `rm -r folder` | delete. **There is no bin.** `rm -i` asks first |
| `mkdir a`, `touch a` | make a folder, an empty file |
| `find -name '*.txt'` | look for files by name |
| `grep word *.txt` | look for text in files |

```console
$ cd school
$ cp homework.txt old.txt
$ mv old.txt monday.txt
$ grep page *.txt
homework.txt:read page 12
monday.txt:read page 12
$ rm monday.txt
$ cd
```

Your own files belong in your home folder, `/home/evo`. The rest is the system: `/etc` has settings, `/usr/bin` programs, and `/tmp` is empty again after each start.

Would you rather see it than type it? `sudo pacman -S files`, then `files`.

## 5. Writing: the editor

`edit homework.txt` opens a file, or makes a new one. Type; the arrows move. **CLEAR** opens a line at the bottom for commands:

| Type | and ENTER does this |
|---|---|
| `w` | save the file |
| `q` | leave (it warns when something is not saved) |
| `wq` | both |
| `qq` | leave and throw the changes away |
| `12` | go to line 12 |
| `/word`, then `n` | find it, find the next |
| `d` `y` `p` | cut a line, copy a line, paste |
| `u` | undo |
| `%s/old/new/g` | replace everywhere |

**Smart notes** calculate. A file whose name ends in `.calc` shows answers beside the lines: write `x = 5`, and below it `x*x =`; ` = 25` appears.

For longer texts without commands: `sudo pacman -S write`. For short notes and a list to tick off: `sudo pacman -S notes`, then `notes` or `todo`.

## 6. Saving, and getting things back

Files are in memory until they are saved. That happens when you type `sync`, and by itself with `exit`, `reboot` and the automatic switch-off. Saved files are in the
Archive: clearing the RAM does not touch them.

To save by itself two minutes after each change *(calculator)*: `sudo systemctl enable --now autosave`.

**Snapshots** are a way back. Make one before you try something:

    $ snapshot create before tidying up
    $ snapshot                    lists them, with their numbers
    $ snapshot diff 2             what has changed since number 2
    $ snapshot restore 2 a.txt    only this file as it was
    $ snapshot restore 2          everything as it was

`pacman` makes one before each change, so you can undo an installation. They take space; `snapshot delete 2` removes one.

## 7. The desktop

`startx` shows your programs as icons. The arrows choose, ENTER opens, CLEAR leaves. A letter jumps to the next program that begins with it.

- **Console** is the normal prompt; `exit` goes back to the desktop.
- **Store** has all packages. Most of them put an icon here: Calc, Solve, Stats, Plot, Units, Const, School (homework, timetable, grades), Timer, QR, Passwd, games... Each of these opens a screen of its own; typed with something behind it (`units '60 km/h' m/s`) the same program answers at the prompt.
- **System** shows memory, files, the battery and whether everything is saved; S saves, R restarts, U updates.
- **Algebra** is `cas` as an app: solve, differentiate, integrate, limits, with the steps.

After an installation, or after saving, you are back where you were by itself. An error stays until you press a key.

To see the desktop at each start, write `startx` into `~/.ashrc`:

    $ echo startx >> ~/.ashrc

## 8. Getting more programs

The calculator gets its internet from the computer it is plugged into, where the bridge has to run ([how](NETWORK.md)). In the browser it just works.

| Command | What it does |
|---|---|
| `software` | the Store, without the desktop |
| `sudo pacman -Sy` | get the newest list |
| `sudo pacman -S snake` | install |
| `sudo pacman -R snake` | remove |
| `pacman -Ss game` | search |
| `pacman -Q` | what is installed |

Four parts of Arch84 are packages too and can be removed to save space in the Archive: `cas` (algebra), `man-db` (the manual pages), `network` (the signed network
of a paired calculator) and `selftest`.

## 9. Maths

**Algebra** is built in. Write the question in quotes:

```console
$ cas 'x^2-9=0'
x^2 - 9 = 0
(x + 3)(x - 3) = 0
x = -3
x = 3
$ cas 'd(x^3)'
= 3x^2
$ cas '2x+3x'
= 5x
```

`cas -s 'x^2-5x+6=0'` shows each step. `cas` alone asks for one question after the other; CLEAR leaves.

**Numbers:**

```console
$ echo $((7 * 6))
42
$ echo "2^100" | bc
1267650600228229401496703205376
```

**More, from the Store:**

| Package | For example | |
|---|---|---|
| `calc` | `calc 1/3+1/6` | exact fractions |
| `solve` | `solve 2x+3=7` | equations with the steps |
| `plot` | `plot 'sin(x)' 'x/2'` | graphs: arrows trace, + and − zoom |
| `stats` | `stats 4 8 15 16` | mean, median, quartiles; lines through points |
| `convert` | `convert 5 km mi` | units of everyday life |
| `units` | `units '60 km/h' m/s` | calculating with units, constants of physics |
| `formulas` | `formulas kinetic E=50 m=2` | your own formula sheet, solves for the missing value |

```console
$ calc 1/3+1/6
1/2 = 0.5
$ solve 2x+3=7
2x = 4
x = 2
$ convert 5 km mi
5 km = 3.106856 mi
```

`plot3d 'x^2-y^2'` draws a surface and is built in. The arrows turn it.

## 10. For school

| Package | Programs | |
|---|---|---|
| `school` | `homework`, `timetable`, `grade` | what is due, the next lesson, the grade you need |
| `calendar` | `calendar` | a month with your own dates |
| `cards` | `cards` | flashcards; wrong ones come back |
| `chem` | `table`, `element`, `molar` | the periodic table, molar mass |
| `timer` | `timer`, `stopwatch`, `pomodoro` | big digits, flashes at the end |
| `clock` | `clock` | the time, large |
| `formulas` | `formulas` | your own formula sheet, solves for the missing value |
| `qr` | `qr` | text or a link for the camera of a phone |

In `grade`, `92:2` counts twice, and `want 90` asks what the next one has to be:

```console
$ grade 85 92:2 want 90
average 89.67
next one: 91
$ molar H2O
H    2 x 1.008   =    2.016  11.2%
O    1 x 15.999  =   15.999  88.8%
H2O: 18.015 g/mol
```

    $ homework add fri Math page 12
    $ timer 25                       minutes

A set of flashcards is a text file in `~/cards`, with `question = answer` in each line.

`formulas` keeps the formulas of your class and does the solving: open one, type the numbers you know, and the missing one appears. `formulas -n` makes a sheet with 40 examples to start with. The same works at the prompt:

```console
$ formulas -n
~/formulas has examples now. Change it: edit ~/formulas
$ formulas kinetic E=50 m=2
E = m*v^2/2
v = 7.071068 m/s
or -7.071068 m/s
$ formulas kinetic v='72 km/h' m=1500
E = m*v^2/2
E = 300000 J
```

The sheet is the text file `~/formulas`, with one formula in each line: `kinetic energy: E = m*v^2/2 in J, m in kg, v in m/s`. The words before the `:` are for finding it. The rest is optional: the units after `in` (they have to fit together, as m, s and m/s do), `v > 0` when only such answers count, `g = 1.62` for a number to start with. `g = 9.81 in m/s^2` on a line of its own is known in every formula. Write `m*a` or `m a`, because `ma` is one name, as `v0` is. Angles are in degrees; below a line `rad` they are in radians. A temperature in K may be typed in C: `20 C` is 293.15 K, but for a change, a name like `dT` or `deltaT`, `5 C` is 5 K.

Some teachers and exams do not allow programs like these. That is for you to find out before the test.

## 11. Games

| Package | |
|---|---|
| `mines` | Minesweeper: ENTER opens, + puts a flag |
| `snake` | arrows steer, CLEAR ends, the best score is kept |
| `bricks` | 4 and 6, or the arrows, move the paddle |
| `quest` | learn Linux in 24 levels |
| `cmatrix`, `cowsay`, `fortune` | for fun |

`chip8` plays small games from the 1970s; alone it lists those you have, and the desktop has an icon that opens the list. `evoker` lists the other programs of EVOKER 2, for example games, and `evoker NAME` starts one from here *(calculator)*. The package `gameboy` brings one that plays Game Boy games (not Color, no sound); it is on the desktop, too. The games you send yourself, from a computer: `native/gameboy/send.py`. The package `doom` is the engine of the game from 1993. Its levels come from your computer: `native/doom/build.sh --shareware OUT` downloads the free first episode, makes levels 1 to 3 small enough, and `native/doom/send.py OUT` sends them.

## 12. Putting commands together

A `|` gives the output of one command to the next one. `>` writes it to a file, `>>` adds to a file.

```console
$ printf 'tea\nmilk\ntea\nrice\n' > shopping
$ sort shopping | uniq -c
      1 milk
      1 rice
      2 tea
$ wc -l < shopping
4
$ echo bread >> shopping
$ tail -n 1 shopping
bread
$ sed 's/tea/coffee/' shopping | head -n 1
coffee
```

`a && b` runs b only if a worked, `a || b` only if it did not, `a; b` both. `*` stands for any part of a name: `ls *.txt`.

**Pick instead of type: `fzf`** (`sudo pacman -S fzf`). It shows a list; each letter you type leaves the lines that have those letters in this order. ENTER takes one, CLEAR none.

    $ edit "$(fzf)"               a file below this folder
    $ cd "$(ls -d */ | fzf)"      a folder
    $ fh                          a command from before: it runs at once

**Versions of a folder: `git`** (`sudo pacman -S git`). It is git itself, written anew for the calculator: the same commands, the same numbers for the same commits.

    $ cd project
    $ git init
    $ git add .
    $ git commit -m "It works"
    $ git status                  what is different now
    $ git diff                    and which lines
    $ git log --oneline
    $ git restore prog.c          back to the last version
    $ git switch -c idea          try something; git switch main goes back
    $ git merge idea              take it over
    $ git stash                   put changes aside; git stash pop brings them back

If both sides changed the same lines, `merge` marks them with `<<<<<<<` and `>>>>>>>`: edit the file, `git add`, `git commit`. There are also `tag`, `blame`, `revert`,
`cherry-pick`, `rebase`, `reset`, `mv`, `rm`, `clean` and `grep`; `git` alone lists all.

**With GitHub.** The cable has to be in and `arch84-bridge` has to run on that computer (any one; nothing of yours is stored there).

    $ git clone owner/name        the newest 20 versions; --depth 100 for more
    $ git pull                    what is new there
    $ git login                   once, for push and for what is private
    $ git push

`git login` shows a code and a QR code: scan it, sign in on the phone, type the code. The key then lies on the calculator, locked with a passphrase that the first `push` after
a start asks for. `git logout` deletes it. While you push, that computer could see the key, so only use one you trust.
Pictures and files over 60 KB stay on the server; `clone` names them. A repository has to fit into the memory: about 200 KB, compressed.

**The web: `lynx`** (`sudo pacman -S lynx`, or Web on the desktop). It shows pages as text; the cable has to be in and `arch84-bridge` has to run on the computer.

    $ lynx                        the start page
    $ lynx wikipedia.org          an address
    $ lynx quadratic formula      words are searched for

| Key | |
|---|---|
| up, down | the link before, the next one; scrolls where there is none |
| right or ENTER | open it, or type into a field like `[Search___]` |
| left | back |
| 2ND + up, 2ND + down | a whole screen |
| `g`, `h`, `a` | go to an address; the start page; remember this page |
| CLEAR | leave; while a page is loading: enough of it |

The last row says which line is at the top (`12/340`) and where the link leads. Pages that are programs (videos, maps, chats) do not work: they need JavaScript.
`lynx -dump ADDRESS > page.txt` keeps the text of a page.

## 13. Your own programs

**A script** is a file with commands. Make one with `edit greet`, or like this:

```console
$ printf '#!/bin/sh\nfor name in "$@"; do\n  echo "Hello $name"\ndone\n' > greet
$ sh greet Ada Alan
Hello Ada
Hello Alan
```

After `chmod +x greet` it runs as `./greet Ada`. It may use `if`, `for`, `while`, `case`, functions, `$(command)` and `$((1+2))`.

**Python** is there as well (MicroPython, without most of the big modules):

```console
$ python -c "print(sum(range(101)))"
5050
```

`python` alone gives a `>>>` prompt; CLEAR on an empty line leaves. `python file.py` runs a file. How to draw on the screen and put a program into the Store: [APPS.md](APPS.md).

**C**: `sudo pacman -S cc`, then `cc hello.c` and `./a.out`.

## 14. Several things at once

*(calculator)*

| | |
|---|---|
| `command &` | runs it in the background; you can go on typing |
| `jobs`, `fg`, `kill %1` | which ones run; show its output; end it |
| `htop` | the same live, with memory and battery (`sudo pacman -S htop`) |
| `openvt` | another prompt beside this one |
| 2ND, then MODE | all prompts as cards: ENTER opens one, DEL ends it |
| `at 15:30 notify-send Bus` | does it at that time; if Arch84 is closed then, at the next start |
| `sleep 600 && notify-send Tea &` | a message in ten minutes |

Programs that should always run are services, as on Linux: `systemctl list-units` shows them, `man systemctl` how to write one.

## 15. Making it yours

| | |
|---|---|
| `theme`, `theme nord` | the list of colours, choose one |
| `sudo hostname pluto` | the name of the calculator |
| `alias ll='ls -l'` | a short name for a command |
| `edit ~/.ashrc` | commands that run at each start, for example your aliases |
| `touch ~/.hushlogin` | no logo at the start |
| `sudo pacman -S settings` | a menu for all of this: name, clock, colours, saving by itself, switching off, updates, password |

The minutes until it switches off are in `/etc/systemd/logind.conf`: `IdleActionSec=10min`; 0 is never.

## 16. Users, passwords and sudo

You are `evo`. Changing the system needs the rights of `root`: put `sudo` in front of the command.

`passwd` sets a password. Then the start, `su` and `sudo` ask for it. **It keeps curious people out of Arch84, but it does not encrypt your files:** with a cable and a computer they can still be read.
Do not keep real secrets on the calculator.

`sudo useradd NAME` adds another user with an own home folder. From then on file permissions count.

Forgot it? On the computer: `native/mpflash/tools/forgot_password.py`.

### Encrypted files

    $ sudo cryptsetup encrypt     asks for a passphrase, twice
    $ sudo cryptsetup status
    $ sudo cryptsetup passwd      another passphrase
    $ sudo cryptsetup decrypt     back to readable files

From then on nobody can read your files without the passphrase, not even with a cable and a computer. Arch84 asks for it at each start. It has nothing to do
with your password. **Forgotten means all files are lost: nobody can reset it.** `archinstall` offers it as well ("Encryption"); the first start then asks for a passphrase.

Encrypting leaves the old, readable copies in the Archive, deleted but still there. `reboot`: Arch84 finds them and erases them (or asks, when the battery is low).
This needs the ARCH84 app of 2026-12-30 or newer. Names of commands and packages, and how much you have stored, can still be seen from outside.

## 17. Clock and internet

The calculator does not know the time by itself. `ntpdate` takes it from the computer, `sudo date -s '2026-12-30 14:00'` sets it by hand. `sudo timedatectl set-timezone UTC-5` sets the time zone.

*(calculator)* With the bridge running, `net` tells whether it answers, `curl URL` prints a page and `wget URL` saves one. The bridge only fetches from the sites on its list ([NETWORK.md](NETWORK.md)).

## 18. Updating and removing Arch84

*(calculator)* With the cable in:

    $ sudo pacman -Syu
    $ reboot

You can go on working while it downloads. If the cable comes out, the old version stays; type it again. Your files are kept.

`uninstall` removes Arch84 with all files. The computer keeps a copy of the files.

## 19. When something goes wrong

| What you see | What to do |
|---|---|
| It does not react | Hold CLEAR. If that does not help, hold 2ND + CLEAR for a second |
| `command not found` | A typing mistake, or not installed: `pacman -F NAME` tells which package has it |
| `cas is not installed` (or `man`, `selftest`) | `sudo pacman -S cas`. After an update from an older version: `sudo pacman -Syu` once more |
| `Permission denied` | Put `sudo` in front |
| `out of memory` | Leave other prompts and jobs, or `reboot` |
| Nothing comes from the internet | Cable in? `net` asks the bridge. On the computer: `systemctl --user status arch84-bridge` |
| "RAM Cleared" | Saved files are still there. Run `EVOSETUP`, then open Arch84 as always ([RAM_CLEAR.md](RAM_CLEAR.md)) |
| Deleted or broken a file | `snapshot`, then `snapshot restore N FILE` |
| Something seems damaged | `fsck` looks, `sudo fsck -r` repairs. `selftest` tests all of Arch84; `reboot` before and after it |

Found a bug? https://github.com/doopydoop364/Arch84/issues

## 20. All commands

`man NAME` explains each of them.

**Files:** `.`, `basename`, `cat`, `cd`, `chmod`, `chown`, `cp`, `df`, `dirname`, `dirs`, `du`, `edit`, `file`, `find`, `less`, `ln`, `ls`, `mkdir`, `more`, `mv`, `popd`, `pushd`, `pwd`, `readlink`, `rm`, `rmdir`, `stat`, `touch`

**Text:** `awk`, `cut`, `egrep`, `fgrep`, `grep`, `head`, `nl`, `rev`, `sed`, `sort`, `tail`, `tee`, `tr`, `uniq`, `wc`

**Maths:** `bc`, `cas`, `expr`, `let`, `plot3d`, `seq`

**Packages and system:** `acpi`, `archinstall`, `evoker`, `free`, `fsck`, `lsblk`, `makepkg`, `mount`, `neofetch`, `pacman`, `poweroff`, `reboot`, `selftest`, `snapshot`, `software`, `startx`, `sync`, `uname`, `uninstall`, `uptime`

**Settings and time:** `alias`, `date`, `export`, `hostname`, `keys`, `ntpdate`, `setenv`, `theme`, `timedatectl`, `unalias`, `unset`, `unsetenv`

**Users:** `cryptsetup`, `groups`, `id`, `passwd`, `su`, `sudo`, `useradd`, `userdel`, `who`, `whoami`

**Internet:** `curl`, `nc`, `net`, `ping`, `ssh`, `ssh-copy-id`, `ssh-keygen`, `wget`

**Several things at once:** `at`, `atq`, `atrm`, `autosave`, `bg`, `chvt`, `fg`, `jobs`, `journalctl`, `kill`, `logger`, `notify-send`, `openvt`, `systemctl`, `timeout`, `wait`, `watch`

**Help:** `apropos`, `help`, `history`, `man`, `type`, `whatis`, `whereis`, `which`

**For scripts, and the rest:** `:`, `[`, `arch`, `arch-chroot`, `archive`, `break`, `builtin`, `chip8`, `clear`, `command`, `continue`, `declare`, `echo`, `env`, `eval`, `exec`, `exit`, `false`, `genfstab`, `getopts`, `local`, `logout`, `mapfile`, `pacstrap`, `pkginst`, `printenv`, `printf`, `python`, `read`, `readarray`, `readonly`, `return`, `set`, `sh`, `shift`, `sleep`, `source`, `test`, `time`, `trap`, `true`, `tty`, `typeset`, `umount`, `xargs`, `yes`
