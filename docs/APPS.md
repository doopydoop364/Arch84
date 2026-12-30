# Writing a program for a package

A program is a text file in `/usr/bin` whose first line is `#!/usr/bin/python`. Sources live in
`repo/src/<package>/root/...`, with a `PKGINFO` (`version`, `desc`, `groups`, `needs` = free memory in bytes, `depends`).
`python3 tools/mkrepo.py` builds them, `python3 test_packages.py` compares them with the real commands on the PC, and
`python3 emu/pkgtest.py` installs and runs them on the emulated calculator.

| Name | What it does |
|---|---|
| `argv` | the words of the command line |
| `print`, `input` | go through the shell, so pipes and `>` work |
| `lines(name="-")` | the lines of a file (`-`: standard input). A file that cannot be read gives a message and exit status 1 |
| `text(name="-")` | the whole file as one text, or `None` |
| `options("nw:")` | -> `({"n": True, "w": "12"}, other words)`; `w:` takes a value |
| `exit(n)` | ends the program |
| `sh` | the shell: `sh.vfs` (files), `sh.resolve(path)`, `sh.err(text)`, `sh.poll()` (lets CLEAR stop a long loop), `sh.term` |

The numbers here are for the older build, the tightest place a program must run in; natively there is far more room.

Memory: the file is compiled in pieces of about 1000 characters. A piece can only end at an empty line followed by a
statement at the left edge, so put empty lines between functions and between the steps of a long program, and keep one
function below about 2000 characters.

A program over 2000 characters gets the memory of the commands used before it (about 20 KB more; they load again when needed).

A shell script needs far less than a Python program, but `if`, `for`, `!` and functions load the block interpreter (25 KB)
and `grep` with a pattern the regex engine (22 KB). `quest` gets by with `test ... && ...` and runs in half the memory.

## Full-screen programs: `A84TK`

```python
from A84TK import App, quoted
ui = App(sh, "Title")
k, i = ui.choose(["one", ("two", "g")], 0, "ENTER opens", "clear right")   # -> the key ("enter" or one of those), the row
name = ui.ask("Name: ", "start")       # None: CLEAR
if ui.yes("Delete it?"): ...
ui.run("less " + quoted(path))         # a shell command with the normal screen
ui.paint([[("red", "r"), (" white", "w")]], "last row"); k = ui.key()
ui.close()
```

A program that calculates something shows its own screen when it is started without anything (`if not argv[1:] and sh.stdin is None` and
`ui.ok()`), and answers at the prompt otherwise: `solve`, `stats`, `units`. For the desktop it needs an icon,
`root/usr/share/applications/NAME.desktop` (`Name=` up to 7 letters, `Exec=`, `Icon=`: see `A84A2.py`); `test_screens.py` asks for one
in every package that is not only for the prompt.

`sh.then = "pacman -S tree"` and `exit(0)`: the shell runs that line when the program has left the memory, and the desktop, if
the program was started there, comes back afterwards (since 0.0.9; `software` does this).

`files`, `notes` and `todo` in `repo/src` are examples; `test_apps.py` drives them with key presses and `emu/apptest.py` does so
with the memory of the calculator.
