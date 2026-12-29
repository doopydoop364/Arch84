# Arch84 development log

Single-file source: `ARCH84.py`. Local tests: `python3 test_arch84.py`
(fake `ti_system`, desktop CPython 3.14 -- proves logic only, NOT calculator
compatibility). No MicroPython / mpy-cross was available locally.

Honest note on process: the code was written in one pass and the milestones
below are *feature groups*, not separately-tested snapshots. The pre-existing
0.0.2 file (VFS + `input()` shell) was the starting point; its VFS was reworked
to raise `VFSError` with real messages instead of returning booleans.

## 0.0.2-dev -- VFS foundation
- In-memory VFS (`VFS`, `Node`), default layout incl. `/etc/hostname`, `/etc/version`.
- `normalize()`: absolute/relative, `.`, `..`, `~`, clamps `..` at `/`.
- API: get/exists/isdir/isfile/mkdir/touch/write/append/read/listdir/remove/rename.
- Commands: help clear pwd ls cd mkdir touch cat echo rm uname whoami hostname exit.
- Tested: path normalization table, default layout, all VFS ops + error cases.

## 0.0.3-dev -- line editor
- `LineEditor` is a pure state machine (`feed(keyname)`), `TiTerm` draws it.
- left/right/home/end, backspace, delete, clear-line, history up/down
  (prefix search, newest first), autosuggestion shown on the hint row,
  accepted with Right at end of line.
- Tab completion: commands, paths (dirs get `/`, hidden files only when prefix
  starts with `.`), common-prefix extension, then cycling with `[current]`
  marked on the hint row. Mid-line completion works.
- Key names are NOT documented anywhere in this repo. Defaults in
  `DEFAULT_BINDS` (`left right up down enter del clear tab home end pgup pgdn`)
  are GUESSES. `keytest` shows what `get_key()` really returns and
  `bind NAME ACTION` remaps (persisted in `/etc/keymap` after `sync`).
  Ints from `get_key()` are named by `str(k)` (e.g. `bind 105 enter`,
  `bind 22 ins:q`).
- Startup asks `Enter=editor k=keytest p=plain`; `p` is the pure
  `input()` fallback so the shell is always usable.

## 0.0.4-dev -- parser
- Quotes ('..' literal, ".." expands vars), backslash escape, `$VAR`, `${VAR}`,
  `$?`, `~` at word start, `>` and `>>` (one per line), `#` comments,
  aliases (`alias`/`unalias`, recursion-guarded). `| ; & <` give a clear error.
- `env`, `export`, `which` (builtins/aliases/PATH lookup in the VFS).
- Env defaults USER/HOME/PATH/SHELL as specified.

## 0.0.5-dev -- persistence
- `encode_fs/decode_fs`: text format `A84FS1`, `D`/`F` records, `END` marker,
  escapes for `\\ \n \t \r`; strict validation (bad paths, missing parents,
  duplicates, truncation, version).
- `TIListStorage` (the only TI storage code): 2 chars/number, blocks of 200
  elements, double-buffered slots `S0xxx`/`S1xxx`, meta list `A84` written
  last (commit point) with magic, version, slot, nblocks, nchars, checksum.
  Lists whose first element is not the magic are never overwritten.
- Failed/corrupt load => fresh in-memory FS, `sync_ok=False`: `sync` and
  `exit` refuse to overwrite (`sync -f` overrides for our own corrupt data).
- `sync`; automatic sync on `exit` when dirty and safe.
- Tested with a dict-backed fake: multi-block, slot flip, corruption,
  foreign lists, failed store keeps previous state, the spec scenario
  (mkdir/echo/sync/exit/relaunch/cat).

## 0.0.6-dev -- quality pass
- cp, mv, rmdir, head, tail (`-n`), history (`-c`), `uname -a/-s/-n/-r`,
  `rm -r`, `ls -a`, Unix-style error messages, argument completion
  (dir-only for cd/rmdir, `which`/`help` -> commands, `export` -> vars,
  `unalias` -> aliases, `uname -`, `>` targets, `$VAR`), quote-aware completion.
- History persisted to `~/.ash_history` (last 40) on sync.
- `clear` empties the scrollback; screen is fully redrawn every key, wrapped
  to `cols`, input window follows the cursor; `term ROWS COLS` re-tunes geometry.

## Calculator-dependent / unverified (must be checked by hand)
1. `import ti_system` exists and has `get_key`, `disp_at`, `disp_clr`,
   `store_list`, `recall_list`. Missing pieces degrade: no store_list =>
   RAM-only FS (MemStorage); no get_key/disp_at => plain `input()` shell.
2. `disp_at(row, text, "left")` signature and rows 1..10 / 26 columns are
   ASSUMED (TI-84 CE Python recollection). Wrong => draw raises; use mode `p`
   and fix `TiTerm.draw`. Adjust with `term ROWS COLS`.
3. `get_key()` return type/values and whether it blocks. TiTerm auto-detects
   non-blocking (falsy return) and debounces held keys; blocking keeps doubles.
   Run `keytest`, then `bind` anything that differs. Also pick a Tab key.
4. `store_list/recall_list`: list name rules (`A84`, `S0001`-style names with
   digits), max list length (block size 200 assumed), whether recall of a
   missing list raises or returns empty (both handled), element precision.
   Test: `mkdir p; echo hi > p/t; sync; exit`, relaunch, `cat p/t`.
5. Source is ~51 KB; compiling it needs heap. If it fails with MemoryError
   on the calculator, the source must be trimmed or sent as bytecode.
6. Runs `main()` at import unless `_ARCH84_NORUN` is defined (tests do that).

## Pre-transfer review fixes
- `make_term` probes `disp_clr`/`disp_at` before using TiTerm; failure => plain shell.
- `Shell.run` catches terminal exceptions and degrades to `PlainTerm`
  (stops cleanly if PlainTerm itself fails -- no infinite loop).
- `history -c` no longer uses slice deletion (safer on MicroPython ports).
- Device inspection before transfer (`--list-files`): no `A84`/`S0xxx` lists
  existed; an old `ARCH84` (type 15, the 0.0.2 build) existed and was the
  intended overwrite target. No ti_system module file is visible in the
  listing, so the API could not be read from the device; assumptions stand.

## Transfer (2026-10-07)
    python3 evo_usb.py --get-info          # OK (OS pkg 7.0.0.3996)
    python3 evo_usb.py ARCH84.py ARCH84
    -> sent ARCH84.py -> 'ARCH84' (51916B source, 52011B payload)
    python3 evo_usb.py --list-files
    -> ARCH84  type=15  size=51940  RAM
    python3 evo_usb.py --get-file ARCH84 15 <tmp>   # source found verbatim in the object
Only ARCH84 was written; no other variables touched. The program was NOT run on
the calculator (launch it from the Python app, then do the checks above).

## Manual checks on the calculator, in order
1. Launch ARCH84. If it prints a probe/terminal error, use `p` (plain mode).
2. Enter -> editor. Check text appears, no traceback. If rows/cols look wrong: `term R C`.
3. `keytest`: note names for arrows, Enter, DEL, CLEAR; `bind` as needed; choose a Tab key.
4. Typing, arrows, history, completion (`mk`<tab>, `cd pro`<tab>, `cat /etc/ho`<tab>).
5. Persistence: `mkdir projects`, `echo hello > projects/test.txt`, `sync`, `exit`,
   relaunch, `cat projects/test.txt` => hello. Then `--list-files` should show
   lists `A84` and `S0000`/`S1000`... (cheapest proof store_list accepted the names).
6. If launch fails with MemoryError, the 51 KB source is too big to compile: trim or ship bytecode.

---
# Update: hardware findings and module split (2026-10-07, later)

The first single-file build (51 KB) failed on the calculator with
"memory allocation failed, allocating 214 bytes" while compiling (heap is
~152 KB free). Probe programs sent to the device established the real API:

| Fact | Result |
|---|---|
| Free heap | 152832 bytes; Python 3.4-flavoured MicroPython |
| `ti_system` | disp_at, disp_clr, disp_cursor, disp_wait, escape, getKey, get_key, recall_RegEQ, recall_list, sleep, store_list, wait, wait_key |
| `get_key` | needs an argument: `get_key(1)` blocks and returns an int key code, `get_key(0)` returns 0 when idle. `get_key()` raises TypeError |
| Key codes | positional, row*10+col (Enter 105, left 24, up 25, right 26, down 34, 2nd 21, alpha 31 ...). All 49 keys checked against my table, 0 mismatches |
| `disp_at(row, text, align)` | 3 args only, rows 1..11 valid (row 30 = "Invalid row"), 31 columns, left/center/right work |
| Lists | `store_list` max **100** elements ("List length > 100"); big ints and floats round-trip |
| ANSI escapes | swallowed silently, NO colour (via print or disp_at) |
| `ti_draw` | set_color, fill_rect, draw_text, draw_rect, ... ; screen dim [319, 209] below the status bar; font 10 px wide, 16 px rows -> 32 cols; `draw_text` y is NOT the baseline (glyph spans y-18..y-7); `paint_buffer` = "Unsupported operation"; `show_draw()` BLOCKS (hung a probe) |
| Imports | stored programs import each other by name (`from A84PRB4 import *`) |

## Resulting design
Split into modules that compile separately (each parse tree is freed after
compiling): `A84FS` (paths, VFS, codec, storage), `A84KN` (parser, kernel,
line editor), `A84UI` (PlainTerm, TiTerm/disp_at, key tables), `A84GX`
(GfxTerm colour terminal on ti_draw, `pick_term`), `A84CD` (commands),
`A84SH` (shell), `ARCH84` (launcher). Send each as its own program:
`python3 evo_usb.py A84FS.py A84FS` etc. (RAM; programs must be in RAM to run;
a RAM clear removes them and the saved `A84`/`S0xxx` lists).

## Features added since the first pass
- Typing with alpha / 2nd+alpha lock / 2nd for uppercase; symbols on spare
  keys (see `keys`): mem=space, (-)=_, stat=~, Y="  window=' zoom=$
  trace/math=>  graph==  2nd+( ) - + = { } [ ].  mode=Tab, del=backspace.
- Boot sequence: each step shows `[ *** ]` while it runs and is replaced by
  its real result (`[  OK  ]`, `[FAILED]`, `[ WARN ]`, `[ FIX  ]`).
  Lines are reported live by the kernel as steps finish.
- Colour terminal (green OK, red FAILED/errors, yellow WARN/FIX, coloured
  prompt, grey inline autosuggestion, block cursor), hint line pinned to the
  bottom row. Falls back GfxTerm -> TiTerm -> PlainTerm if a first draw fails.
- No startup prompt any more.
- `bind`, `keytest`, `term` and keymap persistence were removed (key codes
  are now known).

## Verified on the calculator (by screenshot / user)
Memory error gone; editor typing; Tab completion (`cd pro` -> `cd projects/`);
persistence across relaunch (`echo hi > t; sync; exit; relaunch; cat t`);
colour boot screen; cursor/row alignment after the y-offset fix.

## Still unverified
Long-session behaviour, scrollback keys (2nd+up/down), `sync` with a large
filesystem (list RAM use: ~9 bytes/element, two slots briefly), uppercase
input path, and every command beyond those exercised by hand.
Local tests: `python3 test_arch84.py` (76 tests).

---
# Roadmap status (mapped 2026-10-07)

Direction: the 24-phase roadmap supplied by the user (CLI first, Arch conventions
where they fit, no faked capabilities, TI code isolated, low RAM, conservative
writes). Status of the current code against it:

| Phase | Status | Notes |
|---|---|---|
| 1 Core shell + VFS | **mostly done** | Missing: roadmap directory tree (boot, dev, proc, root, run, usr/lib, usr/share, var/cache, var/lib, var/log). `/proc` and `/dev` are plain empty dirs until Phase 7 makes them generated; nothing may ever be persisted under them. |
| 2 Line editor | **done** | History, prefix search, Tab cycle + common prefix, inline gray suggestion, Home/End/Del, scroll. Deferred: `/usr/share/ash/completions/`, persistent per-command completions. |
| 3 Shell parser | **mostly done** | Missing: `PATH=/usr/local/bin:/usr/bin:/bin`, startup files `/etc/profile`, `~/.profile`, `~/.ashrc`. |
| 4 Persistence | **done (v1)** | Versioned text format, checksum, double-buffered slots, foreign-list guard, no overwrite after a failed load, `sync`, auto-sync on exit. Later: recovery path, block packing (Phase 19/20). |
| 5 Core command set | partial | Have cp mv head tail history sync. Missing: grep find sort wc basename dirname true false yes date uptime du df free mount umount reboot poweroff. |
| 6-20 | not started | users/ownership, /proc /dev, processes, init/services, journal, editor, packages, pacman, repos, makepkg, man, app framework, apps, fsck, optimisation |
| 21 Boot experience | **partly done, ahead of order** | Live systemd-style lines with `[ *** ]` pending state, colours. Kept (user asked for this style; the roadmap's `::` style was only a suggestion). |
| 22 Safe mode | minimal piece being added with startup files | |
| 23 Dev tooling | partial | `test_arch84.py` (desktop) and the `selftest` command (on-device). |
| 24 Release hardening | not started | |

Deviations from the roadmap, deliberately: boot lines use `[  OK  ]`; commands
needing pipes (`grep`, `sort`, `wc`) take file arguments because the parser
rejects `|`; the calculator has no confirmed clock so `date`/`uptime` report
what is actually available.

---
# Milestone: roadmap phases 1/3 gap-fill + phase 5 (2026-10-07)

## Clock probe results (on the calculator)
`time` has `ticks_ms`, `ticks_diff`, `monotonic`, `sleep` and nothing else:
no `time()`, no `localtime()`, no `ticks_us`. `utime` and `os` do not exist.
`gc` has `mem_free` (and `mem_alloc`, `collect`). ticks_ms was ~10,158,000 ms
(counts from calculator start). So: there is no wall clock, and `date`
cannot be derived; uptime can.

## Phase 1 / 3 gaps closed
- Directory tree per roadmap (boot dev proc root run usr/lib usr/share
  var/cache var/lib var/log). `/proc` and `/dev` are empty placeholders.
  An existing saved filesystem gets the new dirs through `fix_system_files`
  and shows one `[ FIX  ] Repaired N system files` line on first boot.
- `PATH=/usr/local/bin:/usr/bin:/bin`.
- Startup files `/etc/profile`, `~/.profile`, `~/.ashrc`, one command per
  line, run from `Shell.run` (not from `Kernel.boot`, so `selftest` sandboxes
  and unit tests do not run them). `/etc/profile` is also re-created if
  missing; the two user files are seeded only on a brand-new filesystem so a
  deliberate deletion sticks.
- Safety (there is no editor yet): `exit`, `reboot`, `poweroff` are refused
  inside startup files, each file reports `[  OK  ]` or `[ WARN ] N errors`,
  and holding CLEAR while Arch84 starts (a 0.5 s window, shown as
  `[ *** ] Startup (hold CLEAR to skip)`) skips them all. Minimal phase 22.

## Phase 5 commands (module A84C2, registers into COMMANDS)
grep (-i -n -v -c), find (-name with * and ?, -type f|d), sort (-r -n -u),
wc (-l -w -c), basename, dirname, true, false, du (-s), df, free, mount,
umount, uptime, date, reboot, poweroff.
- They take FILE arguments only: the parser rejects `|` by design, so there
  is no stdin. The usage messages say "(no pipes yet)".
- `yes` is deliberately NOT implemented: output is collected until a command
  returns, so an endless command would exhaust RAM. Needs phase 8 jobs.
- `find`/`du` walk iteratively (MicroPython recursion limit is low).
- `df` shows encoded size and block count; capacity is unknown to Python.
- `free` uses gc.mem_free/mem_alloc (run it right after boot to see the heap
  left after all modules load).
- `uptime`: Arch84 uptime plus the calculator tick counter.
- `date`: no wall clock exists, so `date -s 'YYYY-MM-DD HH:MM[:SS]'` stores
  (day, seconds, monotonic counter) in `/etc/clock`; `date` adds the elapsed
  counter. It survives relaunching Arch84 (and `sync`) but NOT a calculator
  restart (detected: "clock lost") and may drift if the counter pauses while
  the calculator sleeps (unverified). Date arithmetic checked against
  Python's calendar for 800+ days.
- `reboot`: syncs, refuses if the sync fails, then `main()` rebuilds the
  kernel from storage (a real reload). `poweroff` = sync + exit.

## Tests
`python3 test_arch84.py`: 114 tests (desktop). `selftest` on the device: 97
cases covering every command, with an UNTESTED check against the command
table. New module sizes: A84C2 15.3 KB, A84FS 15.0 KB (previous rule of
thumb was ~13 KB: watch for MemoryError on first launch; split if needed).

## Not yet verified on the calculator
Startup files and the CLEAR bypass, reboot, date persistence across a
relaunch, free/uptime values, and whether A84C2/A84FS still compile within
the heap.

## Shutdown sequence (exit / poweroff / reboot)
`Shell.shutdown(kind)` reports each real task like boot does (`[ *** ]` pending,
then `[  OK  ]` / `[ WARN ]` / `[FAILED]`): save command history (only written
if it changed, so it does not dirty the fs), sync filesystem (skipped with
"Filesystem already synced" when clean; "Unsaved changes NOT synced" if storage
did not load cleanly; `[FAILED] Sync` on error), then `Reached target
Shutdown` / `Power-Off` / `Reboot`, or `Shutdown finished with errors`.
A failed sync aborts `reboot` ("Reboot aborted") but not `exit`/`poweroff`.
Tests: ShutdownTests (123 desktop tests total).

---
# Standing rule: archived backups (from now on)

Every deploy also stores a backup of the whole OS in the calculator's Archive
(survives a RAM clear), named `<name>BAK`: A84FSBAK A84KNBAK A84UIBAK A84GXBAK
A84CDBAK A84C2BAK A84SHBAK A84TSBAK, and `ARC84BAK` for the launcher
(`ARCH84BAK` would be 9 characters; names allow 8).

- Deploy with `python3 deploy.py` (`--no-bak`, `--bak-only`, `--dry-run`).
  It sends the RAM copies that run and re-archives a backup only when its
  content changed (hash in `.deploy_state.json`) to spare flash.
- Each backup is a complete second system: its imports are renamed to the
  *BAK modules, so after unarchiving the *BAK programs to RAM, `ARC84BAK`
  runs on its own (tested on the desktop with only the *BAK modules present).
- The backup is the version just deployed, not the previous one. It protects
  against RAM clears, not against a bad deploy.
- It does not include the saved filesystem lists (`A84`, `S0xxx`).
- Tests: `python3 test_deploy.py` (5 tests).
- New modules must be added to `MODULES` in deploy.py.

---
# Storage density investigation (planned as "Phase 4b")

Not in the roadmap as written (Phase 4 only says "later: optimize block
packing"). Proposed as Phase 4b, before the package phases (12-13), because it
changes the saved format (needs an FS version bump + migration, and the
`*BAK` backup of the programs).

## Why
Current format: 2 chars (16 bits) per list element, 99 data elements per list.
A 5.6 KB "used" filesystem (synthetic: notes, scripts, history) = 29 lists,
~25 KB of list RAM; a sync holds two copies briefly.

## Measured on the calculator (probe programs, since deleted)
- `recall_list` returns plain `int`.
- Memory per list element depends on the stored number: 8-16 bit ints ~7 B,
  24-32 bit ints ~9 B, 40-46 bit ints ~11 B, half-integers (`v + 0.5`) ~13 B
  (99-element lists: 707 / 905-907 / 1097 / 1301 bytes).
- Integers are NOT always exact above ~29 bits: 2 of 3661 32-bit values and 1
  of ~300 at 33 and 44 bits came back exactly 1 too low (e.g. 988593390 ->
  988593389). 24-bit: 0 of 3637. 47/48-bit ints are clearly lossy.
- Storing `v + 0.5` and reading back with `int()` removes that error: 0 bad of
  ~18,000 values at 32, 36, 40, 44 and 46 bits (random + all 2^k, 2^k+-1).
- Heap: ~152 KB free at start but even 8 KB and 16 KB single allocations
  failed (fragmentation). Any large list/string must be avoided: work in
  chunks of a few KB, stream records, never build a whole-filesystem string.
- Pure-Python speed (2000-char sample): pack 2/5 chars 51/68 ms, unpack
  80/214 ms; LZSS (255-byte window, int-keyed dict) 2000 -> 874 B in 145 ms,
  decompress 47 ms; static 16-word dictionary 16 ms (flattering sample).

## Conclusions
| option | bytes of list RAM per char | gain vs now |
|---|---|---|
| now: 16-bit ints | 3.5 | 1.0x |
| 24-bit ints | 3.0 | 1.2x (error rate unproven) |
| 32-bit +0.5 | 3.25 | 1.1x |
| 40-bit +0.5 (5 chars) | 2.6 | 1.35x |
| 46-bit +0.5 bit-stream | 2.26 | 1.55x (edge of range) |

Packing alone is a modest win (my first estimate of 2.5x assumed a flat
9 B/element). Compression is the bigger lever: LZSS ~2x on text-like data
(synthetic sample 2.3x; real files will differ). Combined ~2.5-3.5x less list
RAM, and 5 chars/element means 495 chars per list instead of 198 (2.5x fewer
lists to write).

## Recommended design (not started)
1. 40-bit `+0.5` packing (byte aligned, 6 bits of margin).
2. Compress per chunk of ~2 KB with LZSS (bounded RAM/time), flagged per chunk
   so incompressible data is stored raw.
3. Tree encoding (parent index instead of full paths, ~13% of the sample) and
   omit unchanged default nodes.
4. New format version; keep reading v1 and migrate on the first sync; keep the
   existing checksum; double-buffered slots stay.
5. Compress only during `sync` (shown with a `[ *** ]` line); decompress at boot.

---
# Storage v2 implemented (phase "4b"): packing + compression + compact tree

Implements all five agreed pieces. New/changed modules: A84CZ (codec), A84ST
(list storage), A84FS (now VFS + the old v1 text codec only), A84KN (kernel
sync/boot), A84CD/A84SH (lazy commands), A84TS (device-side checks).

## What was built
1. **40-bit packing**: 5 bytes per list element stored as `v + 0.5`
   (meta list and magic included). 99 data elements per list (495 bytes).
2. **LZSS compression** per frame of <= 2048 raw bytes (12-bit distance,
   length 3-18); a frame is stored raw when LZSS is not smaller or when
   compression hits MemoryError (a sync never fails for that).
3. **Compact tree**: directories referenced by number (0 root, 1-18 the frozen
   factory dirs, then new dirs in record order); files/dirs identical to the
   frozen FACTORY1 image are not stored, differences and deletions are
   (records D/F/X/E, LEB128 lengths, UTF-8). `/etc/version` is never stored
   (always the running VERSION). A fresh filesystem is ~20 bytes raw.
4. **Versioned format, migration**: meta version 2 written; version 1 (old
   text format) is still read; loading a v1 save marks the fs dirty so the
   next sync/exit writes v2 and shrinks the v1 lists. The v1 reader accepts a
   stored checksum 1 below the computed one (plain ints can read back 1 low).
5. **Compress only at sync, decompress at boot**, with the `[ *** ]` lines.

## Safety
- Two slots; a save writes the inactive slot, **reads it back, verifies the
  checksum and (memory permitting) decodes it and compares with the live
  tree**, and only then writes the meta list. Failure at any point leaves the
  previous save live. Low memory skips only the tree compare (warning).
- FACTORY1 is frozen (a test pins its hash). Changing shipped defaults needs a
  FACTORY2, never an edit.
- Lists whose first element is not our magic are never overwritten.
- `Kernel.sync` turns MemoryError into StorageError("out of memory (nothing
  was changed)"); boot reports `Load fs: out of memory (needed N B)` and
  disables saving instead of calling the save corrupt.
- Decoder: bounded name/data lengths, strict record checks, every failure is a
  ValueError; file data is decoded in <= 1 frame pieces (peak ~2x the text).

## Measured on the calculator (new probes, since deleted)
- Real `store_list/recall_list` accept the 40-bit half-value lists; write +
  read-back + checksum verify + commit + reload all worked on real lists.
- Sample filesystem 6,987 B raw -> 1,038 stored (6.7x); 7,370 -> 1,118.
- Real save in the dry boot: 12 nodes, v2 would be 46 -> 51 B (one list).
- Heap: 127,440 free at start; module costs (heap bytes): A84FS 9.5K, CZ 6.0K,
  ST 5.9K, KN 10.9K, UI 5.4K, GX 10.4K, CD 9.6K, C2 13.3K, SH 6.9K. All loaded:
  ~49.6K free. Largest single block ~16K at start, ~12K later.
- **Known limit**: with ~50K free a filesystem of roughly 8-9 KB of file data
  loaded fine at ~7.9 KB but failed at ~8.9 KB with `MemoryError allocating
  4801 bytes` (joining one 4.8 KB file): fragmentation, not total memory.
  Safe failure (nothing lost, saving disabled). Real fix = chunked file
  storage in the VFS (roadmap phase 20); not done yet.
- `Kernel.__new__` does not exist on this firmware (fixed in A84TS).

## Memory work
- `A84C2` (phase 5 commands, 13 KB of heap) is loaded on first use (LAZY map in
  A84CD; names still show in help/which/completion). `A84TS` also lazy.
- `Kernel` no longer builds a throw-away default tree before loading.
- `lz_decompress` uses a pre-sized buffer.

## Tests
`python3 test_arch84.py` (123), `python3 test_storage.py` (68: packing, LZSS
fuzz, codec fuzz incl. every chunk-boundary size and dir/file swaps on factory
paths, corrupt/truncated/malicious streams, flaky-recall FakeTI that
reproduces the probed -1 error, fault injection, verify, memory failures,
v1 -> v2 migration), `python3 test_deploy.py` (5). On the device: `selftest`
now runs 8 extra storage/codec checks in memory (utf8, pack, lzss, codec,
ratio, store+reload, corruption, migration).

## Pending
Real migration on the user's calculator (launch, exit to sync, relaunch),
then `python3 deploy.py --bak-only` to refresh the *BAK backups. The OLD *BAK
set cannot read a v2 save (it refuses to save rather than damage anything).
PC copies of the v1 save: fsbackup_20261007/ (A84.8xl, S0000.8xl).

## Self-test made memory-aware (after the first real migration)
Migration confirmed on the calculator: `df` shows 46 raw -> 51 stored, 1 block.
`selftest` then reported 99/105 with MemoryErrors: with all modules plus the
lazy A84C2 and A84TS loaded only ~20 KB of heap is left, and the storage checks
built a 7 KB sample plus several copies. Changes: smaller samples (a 2080-char
file still crosses the 2048-byte frame boundary), storage checks run BEFORE the
lazy command module loads, gc.collect() before every check with one retry, and a
persistent memory shortage is reported as `LOWMEM <label>` and counted
separately (never a FAIL). Summary line is now
`selftest: P/T passed, L lowmem, U untested`; failure lines are one line each.
Relaunch Arch84 after deploying (a running Arch84 keeps the old A84TS cached).
Tests: 129 + 68 + 5.

## Backups refreshed (python3 deploy.py --bak-only)
*BAK set now = the version with storage v2 + lazy commands + memory-aware
selftest. ARC84BAK can read/write v2 saves.

---
# Big files (chunked file storage) + animated progress bar

## Chunked file data (A84FS, A84CZ, commands, shell)
Cause: loading a filesystem with one ~4.8 KB file failed on the calculator
(`MemoryError allocating 4801 bytes` while joining it) because the heap
fragments even with ~50 KB free. Fix: a file's `data` is a `str` up to
BIGMIN=2048 chars, otherwise a list of SPLIT=1024-char pieces (last piece
1..1024). The shape is CANONICAL (equal text -> equal representation), so
`==` still works on data, and decoded/appended/copied data always matches
`dnew(text)`. Nothing on these paths joins a big file into one string:
- codec: the writer encodes slice by slice from the pieces; the reader
  decodes into pieces (`Rd.take_data` = `dchunks(text_pieces(n))`).
- `VFS.append` only touches the last piece; `VFS.copyfile` shares the (immutable)
  pieces, so `cp` of a 100 KB file costs a small list; `mv` moves the node.
- `cat`, `head`, `tail`, `grep`, `wc` stream line by line (`VFS.lines`);
  `du` uses `dlen`; `sort` still needs the lines in memory.
- Shell output is flushed to the terminal / redirect target in ~1 KB batches
  on line boundaries, and a redirect target is opened (and `>` truncated)
  BEFORE the command runs, like a real shell (so `cat f > f` empties f, and
  `cat f >> f` reads a snapshot and terminates).
Limits that remain: the whole filesystem still lives in RAM. Chunking removes
the fragmentation failure, not the total: with ~50 KB of heap free expect
roughly 30-40 KB of file data in total. `read()` of a big file (used by few
code paths) still needs one contiguous string.
Tests: test_bigfiles.py (31): canonical shape fuzz, append/copy sharing,
codec round trips up to 150 KB, "never joins" patches, tracemalloc proof that
transient memory of save/load/cat/cp does not grow with file size (a
mutation check confirmed the old joining decoder fails it), streaming command
output equality, redirect semantics. On the device: `selftest` builds a 3 KB
file by doubling with `cat` and checks wc/grep/head/tail/du/cp on it.

## Progress animation (systemd style)
`[*     ]` -> `[***   ]` -> `[ ***  ]` ... `[     *]` (8 frames, an 8-char tag
like `[  OK  ]`, asterisks red on the colour terminal). Steps are blocking
calls, so the animation advances only when real work is reported:
`ListStore.progress` fires after each list read/written, `Kernel.sync` after
each compressed frame, the startup loop after each command and the
hold-CLEAR wait on every poll; `Kernel.tick()` advances at most every 90 ms
(frame order is strictly sequential). Used by boot, startup files, shutdown,
`sync`. Very fast steps flash by without moving (nothing to report).
Tests: SpinnerTests (15). Total tests: 248.

---
# MemoryError regression on the calculator: cause and fix

## Symptom
`MemoryError` during ordinary use on the real calculator, before any big-file
test; an earlier build did not show it.

## Method
The calculator was not attached, so a real MicroPython (32-bit unix port,
v1.20.0, built with `MICROPY_FORCE_32BIT=1 MICROPY_NLR_SETJMP=1`) was run with
`-X heapsize=N`, one CPU core, 64 MB address-space cap, CPU/wall timeouts, and
shims for `ti_system`/`ti_draw` (scripted keys, lists on disk, screen capture).
Calibration: the emulator starts with ~126 KB free like the device (127 KB) but
has ~25 KB more free after all modules load (device ~50 KB vs ~75 KB), so
`HEAP=127800` is the device-like setting. It is NOT the real firmware: treat
it as a relative measure. The harness lives outside the repo (not committed).

## Cause
Not a leak (free heap is flat over 400 repeated commands). The heap was too
thin for the COMPILE of late-loaded modules. MicroPython builds the parse tree
of a whole module before compiling, so a module needs roughly 4x its source
size free on top of what is already resident:
- A84KN (16.9 KB), A84CD (12.8 KB), A84SH (12.9 KB) and the lazily loaded
  A84C2 (15 KB) / A84TS (15 KB) each needed 50-60 KB at the moment they loaded.
- With ~44 KB free after boot, the first use of `grep`/`date`/`df`/`sort`...
  failed with `out of memory loading A84C2` (reproduced in the emulator).
- A MemoryError while typing/drawing also dropped the shell into the bare
  `input()` fallback for good, and one in `echo`/`busy` escaped and ended the
  program.

## Fix
- Smaller modules (each compiles with a small peak): A84PE (parser, line
  editor; split from A84KN), A84CE (env/shell commands) and A84CP (tab
  completion) split from A84CD/A84SH, A84C2..C5 (phase-5 commands, four lazy
  pieces of ~4 KB each), A84TD/A84TX/A84TS (selftest, three lazy pieces).
  `deploy.py` MODULES updated.
- `from X import *` replaced by explicit imports in all modules except the
  launcher (smaller module namespaces; ~4.6 KB more free after boot).
- Load order: biggest compiles first (A84CD right after A84KN), A84GX last.
- The shell survives MemoryError: readline errors gc and retry (4 tries, then
  "ash: low memory"), echo/busy/history failures are ignored, a command that
  runs out of memory prints "ash: out of memory" and the shell continues.
  `selftest` reports low memory clearly, and unloads its modules afterwards
  (calculator only) so a later `sync` has the memory back.
- Storage unchanged: a failed sync still raises StorageError("out of memory
  (nothing was changed)") and the previous slot stays live.

## Measured (emulator, HEAP=127800, 300-command session with Tab/up-arrow,
## cp/mv/grep/find/sort/..., sync)
- Before: first `grep` after boot -> out of memory; later in the session the
  shell fell back to input() or exited.
- After: 304 commands + sync clean, minimum free 37 KB; free after boot 48.5 KB
  (was 43.9 KB), after loading all four lazy modules 39 KB (was 31 KB).
- Still true: `selftest` does not complete from a fresh boot at this heap
  (it does at 152 KB: 103/112 passed, 9 skipped for low memory). Everything
  else in ordinary use is clean.

## Tests
149 + 68 + 31 + 5 desktop tests pass (new: MemoryResilienceTests; lazy tests
updated for the four pieces).

## Not verified on the calculator yet
Everything above is emulator + desktop. Needs a deploy and a hand test:
boot, `free`, ~20 ordinary commands, `grep`/`date`/`df`/`sort` as first
commands, `sync`, `exit`, relaunch.

## Next ideas (not done)
Precompiled bytecode (mpy v5) would remove compile peaks entirely, but device
execution of .mpy modules is unverified (README says only transfer was
validated).

---
# Big-file save runs out of memory (found on the calculator) and the fix

On the device the doubling test (`cat a b`-style) stopped at 8 KB total.
Reproduced in the emulator: the doubling works, but `sync`/`df` then fail with
`MemoryError` allocating ~1.4 KB while 28 KB are free: the heap is fragmented
(`max free sz` was ~1 KB), and the writer needs contiguous buffers.

- File pieces are 512 chars (BIGMIN 1024) instead of 1024/2048, output flush
  batches are 512 B, frames are 1024 raw bytes (readers still accept frames up
  to 2 * CHUNK, so older saves load). In-memory shape only: the saved format is
  unchanged.
- `Kernel` reserves a 3 KB block at boot (`hold_spare`) and hands it back just
  before a save or `df` (`release_spare`), re-reserving it afterwards, so the
  writer's buffers find a contiguous hole. Costs 3 KB of free heap.
- Emulator, HEAP=127800: one file doubled in place to 12,288 bytes with
  `cat a >> a` saves (12,724 -> 1,962 bytes, 4 blocks) and reloads. Two files
  of that size (`cat a a > b`, ~18 KB total) are still over the limit: the
  whole filesystem lives in RAM, so keep the total file data under ~12 KB on
  the device. Use `cat a >> a` to double a file; it needs one copy only.


---
# Pipes, stdin, editor, scripts and .ar84 packages (campaign follow-up)

All of this was developed and tested on the desktop and in the MicroPython emulator (emu/); none of it has
run on the calculator yet.

* **Pipes / stdin**: `parse(..., pipes=True)` returns stages `[(words, redir, infile)]`; `Shell.execute` runs them
  in order, keeping each non-final stage's output as canonical file data (pieces, never one big string) and feeding
  it as `sh.stdin`. `<` shares the file's own pieces. `cat head tail grep sort wc` read stdin (or `-`);
  new lazy module A84C6: `uniq`, `tee`. Aliases expand only on the first word of the line; `;` and `&` are still
  unsupported. `$0..$9` and `$#` expand (so `$5.00` now prints `.00`, like sh).
* **Keys**: the calculator had no `|`, `<` or `\`: now x^-1, sin and x^2 (A84UI.NORM; `keys` lists them).
* **edit**: A84ED (pure state machine) + A84EV (terminal driver), both lazy. Whole file as a list of lines
  (limit 20000 chars / 1500 lines); saving builds the new data first and swaps it in (`VFS.put`), so a failed save
  leaves the old file. `qq` discards because `!` has no key.
* **Scripts**: A84SC, loaded when a command is not built in: PATH lookup, `$1..$9 $#`, output goes through the
  caller's pipe/redirect, `exit/reboot/poweroff` refused, nesting limit 4. No control flow yet.
* **.ar84 packages / pacman / makepkg**: A84PM (format, validation), A84PD (database in
  `/var/lib/pacman/local/NAME/{desc,files}`), A84PI (install/remove with rollback), A84PB (build, local repository
  `/var/cache/pacman/pkg`), A84PX (commands). Packages may only write under /usr /opt /etc /home /var, never the
  system files or the pacman database; everything is validated (paths, sizes, per-file and whole-package checksums)
  before anything is written; a failure mid-install restores the previous state. Packages are plain text, so they
  can be written by hand or built on the device; there is no download path yet (the calculator has no network).
* **Memory**: resident heap after boot 47.1 KB -> 44.7 KB (parser, pipeline executor, hooks); boot compile peak
  87.8 KB -> 90.2 KB min heap. The new commands are lazy modules (each <= ~8 KB source).
* **Tests**: test_pipes.py, test_editor.py, test_pacman.py (damaged-package fuzz, rollback sweep), fuzz_pkg.py
  (CPython == MicroPython), emu/edtest.py; selftest gained 13 cases.


---
# archive and fsck (autonomous follow-up session)

* **Why not the real Archive**: the probed `ti_system` API has `store_list`/`recall_list` only; nothing moves data into
  the flash Archive from Python. The saved filesystem already lives in list memory, off the Python heap; what runs
  out is the heap, because the whole tree is loaded at boot. `archive` therefore keeps selected files only in lists.
* **Format/commit**: stream `Q1` + records (68 dir / 70 file, varint path, varint data) in the usual compressed
  frames (512-byte raw frames: smaller buffers fit a fragmented heap), lists `Q<id><nnn>` (ids 0-9), catalogue in
  `/var/lib/archive/index`. Create writes + reads back the lists, removes the files from RAM, then saves; extract
  restores in RAM, saves, and only then clears the old lists; a failed save is a warning ("run sync"), never data loss.
* **Modules** (all lazy): A84AX (command line, list/check/delete), A84AI (catalogue helpers), A84AR (create),
  A84AE (extract), A84FK (fsck). They unload themselves before the save so their code is not resident while saving.
* **Eviction**: `A84CD.evict()` drops every idle lazy module when loading the next one hits MemoryError, then retries.
  (MicroPython keeps interned names after a module is dropped, so the first use of a module still costs a few KB.)
* Emulator: with 5 files of ~1.4 KB, `archive create` frees about 6.4 KB net of the heap; 6 files 10.9 KB.

* **Command lists**: `;`, `&&`, `||` (`split_commands` in A84PE, run by `Shell.execute`; each piece is a pipeline;
  a syntax error runs nothing). Typeable: `;` = cos key, `&` = 2nd + x^-1 (a single `&` is still unsupported).
* **Resident memory**: uname/whoami/hostname/which/keys/selftest moved to lazy A84C7 (-1.5 KB resident);
  free heap at the prompt is now 44.9 KB.
* **/proc and /dev (phase 7)**: `VFS.proc` is a hook the kernel sets (`Kernel.procfs` -> lazy A84PF). `VFS.get`
  asks it for `/proc/*` and `/dev/*` paths the saved tree lacks; `/proc/{meminfo,modules,mounts,uptime,version}`
  are generated on every read, `/dev/null` discards writes. Everything under /proc and /dev is read-only
  ("Read-only file system") and never stored. `ls` no longer assumes listed names are tree children.
* **More commands**: `mkdir -p`, `cp -r` (iterative, shares file pieces; refuses to copy a directory into itself -
  found by the shell fuzzer when `cp -r / x` looped forever), `ls -l` (sizes), lazy A84C8 (`cut tr nl seq`) and
  A84C9 (`test [ expr`), which make scripts with `&&`/`||` practical.
* `emu/push_main.sh` runs the full validation and pushes to main only when it passes.
* **man / help COMMAND (phase 16)**: lazy A84MN, one page per command (usage + description), `man -k WORD`;
  `test_manpages.py` fails if a command has no page or a page names an unknown command.
* **Resident memory** again: the lazy-command table is one string per module (class `Lazy`), and the v1 text
  reader (`decode_fs`) lives in A84V1, loaded only when a v1 save is found: free heap at the prompt 45.0 KB.

## pacman: lock file, repository index, upgrades
- `pacman.lock` (/var/lib/pacman/pacman.lock) is taken by -U/-S/-R and released in a `finally`; an existing
  lock aborts with a hint and is never removed by the loser. `fsck` reports it as stale, `fsck -r` removes it.
- /var/lib/pacman/sync/repo.db: one line per repository package (name, version, file, depends, desc). Used by
  -S (dependency planning no longer scans every package), -Sl, -Ss, -Si, -Qu, -Su. Rebuilt by -Sy, when the
  file list of the repository differs from the index, or when missing; makepkg deletes it. It is regenerable, so
  it is never trusted over the package files (install still validates the package).
- -Su/-Syu upgrade installed packages that have a newer repository version; -Qu lists them.

## grep -r/-l, sed `$`
- `grep -r` walks directories in name order (`.` by default, paths printed relative to what was given),
  `-l` prints matching file names only. `sed` accepts `$` and `N,$` addresses (one line of lookahead).
- Found by low-heap cmdfuzz: when `exit` failed (out of memory) and input then ended, the shell retried `exit`
  forever (emulator-only: the device never sees end of input). It now gives up after a few attempts, and
  `exit` evicts lazy modules and retries once when out of memory.

## Global environment: /etc/environment
- `/etc/environment` (created by the first `setenv`; it is not part of the factory tree, which the storage
  format uses as its baseline, so without it the built-in defaults apply) holds NAME=value lines read at every
  startup (not in safe mode) over the built-in defaults: USER, HOME, PATH, SHELL, HISTSIZE (1..500),
  HISTFILE, HOSTNAME (used when /etc/hostname is empty). Invalid lines are ignored.
- Replaced hardcoded values: history file/size now follow $HISTFILE/$HOME/$HISTSIZE, the startup cwd and `~`
  follow $HOME, pacman protects `$HOME/.profile .ashrc .ash_history`, the factory /etc/profile exports of PATH/SHELL are ignored
  (that file is part of the storage baseline, so it stays unchanged; other exports in it still apply).
- New: `unset` (session), lazy `printenv setenv unsetenv` (setenv/unsetenv rewrite /etc/environment, keeping
  comments, and change the running session). Cost: ~1.1 KB of resident heap.

## pacman: dependency handling, -Sc, -Rns
- Dependencies are `name` or `name OP version` (>= <= = > <, compared with the package version order). `-S`
  plans them (installs or upgrades what is missing/too old, reports `cannot satisfy`), `-U` reports every
  missing/unsatisfied dependency at once.
- Install reason: packages pulled in only to satisfy a dependency get `reason dep` in their database entry;
  naming a package with `-S` makes it explicit. `-Qe/-Qd/-Qt/-Qdt` list explicit/dependency/unrequired/orphans,
  `-Qi` shows Reason and Required By.
- `-R` now works on a set (dependents first; refuses if something that stays still needs a target);
  `-Rs`/`-Rns` also remove dependency-only packages nothing else needs (`n` is accepted: there are no .pacsave files).
- `-Sc` removes cached package files that are not the installed version, `-Scc` all of them. The cache is also
  the repository here, so packages built with makepkg but not installed are removed too.

## Flash repositories (packages as calculator modules)
- Python on the calculator can only import modules, so packages from outside travel as modules (the calculator allows
  8 capital letters/digits per program name, hence hashed ids): `K<6 hex><n>` = part n of one package (a LINES tuple of the
  .ar84 text), `QR<NAME>` = a repository's index (ROWS), `R84REG` = the list of repositories. `tools/ar84pack.py` writes them
  (it validates packages with the pacman parser; a repository is always rebuilt from its folder; with `--send` the registry
  is rebuilt from the calculator's program list, so other repositories are never forgotten).
- pacman: `-Sy` imports the registry and indexes (A84PL) and merges their rows into /var/lib/pacman/sync/repo.db; installs read
  the package straight from its modules (`mod:<repo>:<id>:<parts>` path, one part in memory at a time, freed afterwards).
  The local .ar84 repository still works and wins ties.
- Memory: the package modules had grown past what loads at the stock heap (min heap for `pacman -Q` 124000 -> 125500).
  Fixed by splitting A84PM (parser/validator -> A84PS), A84PX (queries -> A84PQ), flash code in A84PL, lazy helper imports
  (with a gc.collect() first), dropping the planner before installing and releasing the reserved block during an install.
  `Kernel.sync` now also evicts lazy modules before its retry (a save after `pacman -S` used to fail out of memory).
- `emu/flashtest.py` runs the whole flow on the emulated device (sync, list, info, install with a dependency and a
  multi-part package, verify, run, remove); `test_flashrepo.py` has 15 unit tests.

## 2026-10-08 (late): key injection and a smaller selftest

- `evo_usb.py --key/--keys` send TI-84 CE scancodes (Enter 9, `)` 0x15, prgm 0x1F, 2nd 0x36, mode 0x37);
  get_key reports the positional code Arch84 already uses (all 49 keys verified). `tools/type.py` turns text
  into key presses using the A84UI tables (`test_type.py` checks the round trip), so commands can be typed
  into the calculator from the PC. On/home cannot be injected. From the home screen, prgm, down, enter,
  enter starts ARCH84; 2nd+mode, enter quits the Python app. Always screenshot first: keys sent to the
  wrong screen (the apps menu) cleared RAM twice.
- selftest was resetting the calculator (hard reset, RAM cleared): the ~25 KB of test data left ~21 KB of
  heap, too little for the lazy command modules. The cases are now generated into A84T1..A84T4
  (`tools/gen_selftest.py` from A84TD + A84TY) and loaded one quarter at a time: `selftest N [-r] [-p] [name]`.
  Parts 2 and 3 pass (48/48, 47/48). Part 4 (pacman, archive, fsck) reports LOWMEM for most cases even at
  50 KB free: the heap is fragmented; pacman itself works from a fresh launch (makepkg, -U, run, -Q by hand).
- Do not run selftest after `reboot`: the reboot leaves less usable heap (lazy commands fail to load).
- A failed import leaves a half-built module in sys.modules on MicroPython; `mod()` in A84PX now drops the
  helper modules on failure (before, makepkg/pacman raised "no attribute" until the next launch).

### Measured heap use (device, fresh launch, 2026-10-08)
Heap 167 KB total; 103 KB used at the prompt, ~64 KB free. Resident cost of each boot module
(gc.mem_alloc delta): A84FS 21k, A84CZ 9k, A84ST 6k, A84KN 7k, A84CD 9k, A84CE 10k, A84UI 5k,
A84SH 10k, A84GX 5k (~82 KB; the rest is interpreter, terminal and the saved filesystem tree).
Lazy modules add: A84C4 (free/mount/...) and A84C2 ~+3 KB each, pacman+archive ~+14 KB, date ~+3 KB.
Candidates to shrink: A84FS (21k), A84CE (10k, env commands: could be lazy), A84CZ (9k: only boot/sync),
A84SH (10k).

### Does evict() free memory? (device probe, 2026-10-08)
A temporary `memprobe` command loaded a lazy module and evicted it: A84C8 +2992 B -> 240 B left; A84PX
(pacman) +9936 B -> 1408 B left (and 1312 B after a stack scrub). So eviction does release the code; the
selftest LOWMEMs are heap FRAGMENTATION (free bytes exist but no block big enough to compile a module),
not leaks. Also: the per-module boot costs above include the modules each one imports first (A84CE's
10k mostly was A84PE), so splitting A84CE into a lazy part saved nothing (tried, reverted).
Tried: on a failed lazy load, release the kernel's 3 KB spare block and retry (A84SH.run_stage): no change
(selftest part 4 still 33/48, 14 LOWMEM), reverted. Module sources are small (A84PX 8 KB, A84AX/A84PB < 8 KB),
so the compile peak is not what fails; the pacman/archive cases run out of memory while WORKING (packing,
scanning, hashing) next to the test harness. They pass by hand from a fresh launch.

### Hand verification on the device, 2026-10-08 (fresh launch, typed with tools/type.py)
makepkg, pacman -U / -Q / -Qi / -Ql / -Qk / -R (removed command is gone), archive create / list / check /
extract -k / delete (files really leave and come back), fsck ("no problems found"), & typed from the vars
key, echo > file / cat: all correct. selftest parts 1-3 pass except memory-induced failures; the pacman/
archive/fsck cases of part 4 report LOWMEM inside selftest (the sandbox leaves too little contiguous heap:
A84PX imports fine with 40 KB free in a clean heap but not at 47 KB next to the harness).
Tried a lighter selftest harness (no spare block in the throwaway kernels, the real shell's block released
while testing): part 4 still 33/48 with 14 LOWMEM, reverted. Pacman/archive/fsck are verified by hand
(see above); selftest reports them as LOWMEM on the device.

### RAM experiment 1: boot-only code in a module dropped after boot (A84BT) - no gain, reverted
Baseline (fresh launch, fresh fs, `free` first): 97952 used / 68960 free. With Kernel.boot/load_fs/
fix_system_files in A84BT, imported at boot and removed from sys.modules: 100240 used; with a scrub()
after Kernel(): 98464; deeper scrub: 98368. Never better than the baseline. A module that is LOADED and
then dropped is not fully released (stale pointers); only code that is never loaded at idle really saves RAM.

### RAM diet results (device, fresh launch, `free` first; used bytes at the prompt)
baseline 97952 used / 68960 free
 - rm/rmdir/cp/mv/head/tail -> lazy A84CG ........................ 94240 (-3.7 KB)
 - compress half of the codec -> lazy A84CY (loaded by sync/df/archive) ... 91248 (-3.0 KB)
 - list Writer -> lazy A84SW, VFS.rename/copyfile -> A84CG, Node class defaults .. 88768 (-2.5 KB; this run also had
   one more file node and 4 history lines)
 total: 88768 used / 77952 free = +9.0 KB free (+13%).
Not worth doing: boot-only code dropped after boot (A84BT, no gain: a loaded-then-dropped module is not
fully released), shell extras (the rest of Shell is hot or must stay resident to handle memory errors),
string dedupe (~800 B of duplicates, mostly the frozen FACTORY1 tables), micropython.const (~28 constants).
Only code that is never loaded at idle really saves RAM.
selftest part 4 improved from 33/48 (14 LOWMEM) to 37/48 (10 LOWMEM, 1 FAIL: "archive takes files out").


## 2026-10-09: networking through a PC bridge

Goal: wget/curl/ping/ntpdate and pacman -Sy/-S over the internet, through a program on the computer (docs/NETWORK.md).

* First design (rejected after measuring): a mailbox of calculator lists (PC reads/writes them with evo_usb). The list
  format was decoded (elements come back reversed, 11 bytes each: 00 00, 7 BCD mantissa bytes LE, sign 01/ff, signed
  exponent), a 495 byte write/read takes 0.16-0.19 s and round-trips exactly. But **any variable transfer over USB, read or
  write, closes the running Python app** (home screen within 0.5 s, no shutdown) and once ended in a firmware
  "ERROR: UNEXPECTED". Reading by name needs no directory listing (0.16 s instead of 10 s).
* What does not interrupt the app: screenshots (0.19 s) and key injection. Key injection is lossless: 300 of 300 random
  keys in order, both with a blocking get_key(1) loop and with get_key(0) polling and edge detection; 20-70 keys/s
  (slower while the prompt redraws on each key). Several scancodes in one transfer are ignored.
* So: calculator -> PC is the SCREEN (rows of characters from a 32-glyph alphabet, matched exactly against templates learned
  from a screenshot: the font is crisp 7x11 glyphs in 10x18 cells; the first and last screen column draw differently, so
  frames use columns 1..30) and PC -> calculator is KEYS (32 harmless keys = 5 bits). Frames are A8/type/seq/len/payload/Adler,
  chunks LZSS-compressed with the same codec the filesystem uses, go-back-N resend driven by a STATUS frame with a round
  number, resync inside damaged frames.
* Real hardware results: `ping` 3-5 s; a real HTTPS 404 from doopydoop364.github.io shown in 4 s; a 642 byte page byte-exact in
  31 s; `pacman -Sy` then `pacman -S cowfortune` (cowsay + fortune as dependencies) installed three packages over the
  internet in 74 s, including a chunk lost to a dropped key and resent by the bridge. hello, cowsay, fortune, cowfortune
  and ascii all run on the calculator.
* A84NT/A84NC/A84PN are lazy modules (no idle RAM); the glyph shapes, the bridge and the repository builder live in tools/.
  The bridge runs as a systemd user service (tools/install-bridge.sh) and presses key 0x28 (the one key no Arch84 table
  maps) every 150 s as a keepalive. All USB users share /tmp/arch84-usb.lock (tools/usblock.py, tools/evo, deploy.py, type.py).
* Never run `ps | grep a84bridge | kill` from a Bash tool call: the shell's own command line matches. Use an anchored
  `pgrep -f '^python3 tools/a84bridge.py'`.
* Tried and dropped: pipelining the four Kermit packets of each injected key (several keys' packets written before the
  answers are read): 27 keys/s at depth 1, 2, 4 and 8 alike. The calculator's per-key handling (about 14-37 ms, more while
  the prompt redraws) is the limit, not the USB round trips.


## 2026-10-09: files kept in calculator lists (A84BL), one-file package database

Why: installing many packages must not eat the heap. Measured on the desktop for the five real packages: most of the
per-package cost is tree NODES (a directory about 250 bytes, a file about 150), not text. So two changes:
* A84BL: a file's text can sit in lists X0000.. (user RAM) with a small `Ext` in the tree; reads stream one list at a
  time; saves record list numbers (record B); numbers are not reused before a save without them; fsck checks them.
  Applied to downloads, installed files and the database entry. The cached .ar84 of a network install is deleted
  after installing.
* The package database is one file per package instead of a directory with desc and files (2 nodes fewer each).
  Old directory entries still work.
* Rough model: 5 packages about 7.3 KB (+2 KB cache) of heap before, about 3.8 KB now; to be measured with `free`
  on the calculator. docs/FILES_IN_LISTS.md.

## 2026-10-09: unload-after-use never ran on the calculator (fixed), swap pager, index in lists

* Bug: five places decided "am I on the calculator?" with `sys.implementation.name == "micropython"`. On the Evo it is
  `'tipython'`, so unload_pacman, drop_net, drop (A84NT), unload_codec and unload_selftest were dead code on the device
  (they only ran in the emulator). Now the test is `!= "cpython"`. Measured: free after `pacman -Q` 40,368 -> 55,792 B;
  after a network `pacman -S hello` 55,616 B (was 26 KB after -Sy/-Ss). Idle is ~62 KB. A stack-scrub idea turned out to
  be a no-op for the same reason and was dropped.
* Caveat seen: after `selftest 2` (loads and drops ~15 KB of test modules) the heap is fragmented and loading a module
  can fail with "out of memory" although `free` shows 57 KB: reboot after selftest (the message already says so).
* A84VM (docs/SWAP.md): pager with LRU, write-back, automatic eviction under memory pressure (guard/make_room), list and
  file backends. Nothing in Arch84 stores data in it yet: the heap holds almost no cold data.
* The package index (REMOTEDB) is kept in lists after `pacman -Sy` and its rows are streamed.

## 2026-10-09: heap fragmentation measured; a boot-time reserve block did not help (reverted)

* New `free -l` prints the largest contiguous block (bisection with bytearray, nothing kept). Device, 5 packages
  installed: idle 58,272 B free but largest block only 2,674 B (emulator at the device heap size: 65 KB free, 5.4 KB
  block); after `pacman -Q` 55.9 KB / 2.4 KB. So the free heap is shredded into small holes right after boot (the boot
  compile peak scatters long-lived objects across the whole heap).
* Tried: an 8 KB block taken before the first import (ARCH84.py), kept in A84FS, released just before every lazy
  module import (load_command, mod) and re-taken after evict/unload/selftest. Result on the device: idle free -5.5 KB
  (52.7 KB), idle largest block 4.1 KB, but after `selftest 2` the same failure remains ("out of memory loading
  A84PX / A84FK" with 54 KB free, largest block 2.5 KB). Each module loaded into the released block keeps its code
  there, so the block does not come back. No gain for 5 KB of idle heap: reverted. Only the diagnostic stays.
* Practical rule stays: reboot (relaunch) after `selftest`.

## 2026-10-09: reliability overhaul plan and baseline

Work is on `feat/reliability-overhaul` from `bf28517`; the tree was clean at start. The short emulator gate passed its desktop files through `test_neofetch` and `test_blobs`; `test_net.py` failed only because sandbox sockets were denied and passed separately with socket permission (49 tests). The gate then stopped because `/tmp/a84-micropython` is absent. `python3 test_vm.py` passed. No calculator operation has been authorized.

Existing guarantees: `A84VM` has configurable pages/window, linear-scan LRU, dirty write-back, zero pages, reusable backend slots and `guard`/`make_room`. The shell has lazy-module eviction and a 3 KB save reserve. `.ar84` records stream from VFS lines, with a full validation pass before a second installation pass; metadata and file lists are bounded at 300 entries and 20,000 characters per file. The VFS uses immutable external-list references and defers their reuse until after a save. `A84ST` writes and verifies an inactive slot, then selects it through one metadata list; version 1 remains readable.

Verified gaps: the pager has no pinning or bounded recovery callback, and list swap allocation does not inspect foreign `V` lists before writing. Backend write failure can leave an old slot ambiguous. Shell command splitting concatenates one character at a time. Package line length is unbounded, and an upgrade failure after stale-file removal can lose old files or its database entry in the current session. Existing storage tests cover write and commit failures but not every package/metadata boundary.

Order: (1) pager ownership, pinning, failure handling and low-cost metrics; (2) bounded pressure policy integrated with existing `guard` and lazy unloading; (3) parser scanning and differential corpus; (4) transaction/rollback fixes plus crash injection around saved slots and external lists; (5) bounded package parsing and incremental installation, followed by cross-feature tests. Keep MicroPython imports and allocations small. A list has 100 elements, 40 data bits per real element, and a list read costs roughly 4 ms plus 1.1 ms per element. The device may have ~58 KB free with only a ~2.7 KB contiguous block, so desktop performance alone will not establish hardware suitability. Preserve package format 1, save versions 1 and 2, lazy modules, existing list namespaces and command behavior. The largest risks are backend partial writes, package upgrades, extra import cost, and fragmentation. Measure only in the available environment and label emulator results separately from hardware results.

## 2026-10-09: reliability changes and verification

* A84VM now supports pinning, bounded recovery callbacks and metrics. List swap skips foreign `V` lists and writes a new slot before dropping the old one; a failed dirty write leaves the resident page authoritative. A partially written multi-list slot is reclaimed when possible. `A84VM` is now in `deploy.py` but is still an optional library: no current cold production data justifies routing the already-streamed package/VFS text through the slower `V` lists.
* A84PE scans separators using offsets and groups plain argument spans; line, argument, command and pipeline limits prevent unbounded input. In a CPython benchmark of 500 parses of a 900-character plain argument, baseline/current were 0.096/0.028 seconds and tracemalloc peaks 8962/1218 bytes. This is a host benchmark, not device timing.
* A84TR adds a bounded in-memory undo log for package install, upgrade and removal. A84ST's existing two-slot verified save remains the durable commit mechanism. A84PS caps each archive record at 1024 characters and checks the archive sum on the install pass too. A84BM streams installed files of at least 1024 characters directly into `X` lists. The `.ar84` and filesystem formats are unchanged. See docs/RELIABILITY.md for exact recovery limits.
* Focused desktop tests pass: `test_pacman.py` 54, `test_bigfiles.py` 31, `test_vm_reliability.py` 6, `test_vfs_transaction.py` 2, `test_deploy.py` 6; `test_vm.py`, `test_blobs.py`, `test_storage.py`, `test_arch84.py`, `test_pipes.py`, `test_campaign.py`, and `test_flashrepo.py` also passed during development. `test_vm_pressure.py` on the correctly built 32-bit MicroPython 1.20 passed (368 pages, 681 evictions, 275104 bytes initially free).
* The quick emulator gate on the correct interpreter has three failures also present on the untouched `bf28517` checkout: flash repository device case, archive device case, and 40-file power-cut case. The new tree also fails the artificial 103 KB key fuzz boot by a 336-byte allocation during `A84GX` import; the baseline passes. One editor run failed, while two repeats passed; the big-file editor case reports an out-of-memory message in both runs. These stress results need follow-up; do not treat the gate as green.
* Hardware with the experimental Archive deployment (`--no-bak`): boot succeeded; `free -l` reported 159360 total, 101648 used, 55712 free, largest block 2986 bytes. Read-only `fsck` found no problems. Quoted command parsing worked. A unique scratch package built and installed, `pacman -Qk` reported one file and zero altered, and it was removed with staging and archive files; a later `fsck` again reported five installed packages and no problems. On a fresh boot, `selftest 2` passed 50/50 with no low-memory skips. A RAM-only Python probe imported `A84VM` from Archive and read back a page after eviction (`VM OK b'pager'`), so device compilation succeeded. This probe used `MemBackend`; list-backed pager I/O and a large-file package install have not been validated on hardware.

## 2026-10-09: final regression audit and hardware access limit

* Final focused desktop runs: `test_arch84.py` 156, `test_pacman.py` 56, `test_storage.py` 68, `test_blobs.py` 33, `test_bigfiles.py` 31, `test_vm_reliability.py` 7, `test_vfs_transaction.py` 2, and `test_deploy.py` 6 passed. `test_vm.py` and `tools/genman.py --check` passed. On 32-bit MicroPython 1.20 with a 292000-byte heap, `test_vm_pressure.py` passed with 368 pages and 682 evictions. The new package tests include interrupted commits at each store boundary, a changed archive between passes, partial list-write rollback, and restoration of the VFS external-data flag.
* The full emulator gate is **not green**. The three device cases already failing at `bf28517` still fail (flash repository, archive, 40-file power cut). This branch additionally fails the 103 KB key fuzz boot, the editor device case in repeated runs, and the leak check after an early abort. Those are unresolved constrained-heap regressions; the editor path can fail while importing `A84EV`. No tests were disabled or weakened.
* After the last experimental Archive deployment, the calculator booted and read-only `fsck` found no problems: 7 external files, 5 installed packages, and 0 missing files. A later `selftest 2` was started, but the USB device disappeared before its result could be captured. A small subsequent undo-log fix was desktop-tested but has not been redeployed, so the exact final tree has not been fully hardware-verified. The `*BAK` copies were not refreshed.
* The observed CPython parser improvement is specific to the plain-argument benchmark above. Package tracemalloc results on the desktop are not comparable to device memory because the test store keeps calculator lists in the host heap. No large-package device peak or installation time was measured.

### Differential correction

The available 32-bit MicroPython binary at `~/.claude/jobs/0160a791/tmp/mp/ports/unix/build-standard/micropython` was used for a same-path, same-interpreter check. With the baseline versions of the boot modules (`A84FS`, `A84PE`, `A84CD`) temporarily restored and then restored back, the 103 KB key fuzz **also** failed during `A84GX` import (336-byte allocation); the current modules failed on a 1336-byte allocation. Both versions failed the editor create/save/cat case, with 12/12 editor fuzz runs passing. Thus the earlier label of these two cases as confirmed branch regressions was too strong; the available interpreter/build and narrow heap margin affect both. The current editor big-file run had 26,736 bytes minimum free after GC versus 27,712 for the baseline boot modules. The full gate remains non-green, and the leak-check failure has not been differentially classified.

## 2026-10-11: phase 2 memory and storage research

* Recovered the 32-bit MicroPython executable above and separated the
  lifecycle profiler into `emu/profile_run.py` so normal emulator tests run
  the unchanged `emu/run.py`. In the 127,800-byte requested emulator heap,
  lazy `A84NF` unloading after greeting increased prompt free heap by 1,728
  bytes and file-cycle minimum free after GC by 1,584 bytes. A manual
  `neofetch` still reloads. The after-exit free count in the file cycle fell
  3,712 bytes, so only the prompt/minimum improvement is claimed.
* On the physical Evo (OS 7.0.0.3996), a newly named read-only `EVOPROF`
  script measured 153,776 bytes free after GC at standalone start, 80,144
  after staged base imports, and 68,160 after temporary kernel/shell
  construction. The 4 KiB bounded allocation succeeded. This is a staged
  run, not a full Arch84 boot. No list writes or Archive backup refresh.
* The firmware reported 483,448 bytes free user RAM and 2,187,276 bytes
  free Archive before the profile transfer. A full 485-byte `X` payload
  occupied 1,314 directory bytes. The conservative storage model gives an
  upper bound of 177,995 payload bytes in all then-free user RAM, or 67,415
  with 300,000 bytes reserved; both ignore heap shrinkage and other overhead.
  Archive list access from Python remains unverified.
* The read-only desktop cold-storage proof exported existing `X0002` through
  documented USB retrieval into a 1,410-byte local container, with SHA-256
  recorded in `research/results/evo-phase2-export.json`. No restore, deletion
  or scratch write was attempted. `EVOSCR` provides a collision-checked,
  explicitly opted-in 16-element list test for a later run.
* The quick emulator gate passed its 18 desktop files and several fuzz cases,
  but still failed five constrained/device cases: 103 KB key fuzz, flash
  repositories, editor create/save/cat, archive extract, and 40-file
  power-cut. Matched-length baseline checkouts also fail key fuzz and editor;
  short checkout paths can change those outcomes. Baseline flash/archive/
  power-cut failures were already recorded above. A new transaction test
  confirms allocation failure before a replacement write preserves the old
  file. See `docs/evo-memory-profile.md`, `docs/evo-memory-research.md` and
  `docs/RELIABILITY.md` for methods and limits.
* A focused namespace audit found that `A84BM.free_id` identified reusable
  `X` lists from the magic number alone. It now also checks the embedded list
  index and a plausible byte count; a regression test preserves a foreign
  list with a colliding magic. The on-disk format is unchanged. A new
  `MemoryError` transaction test confirms a failed undo-log allocation does
  not replace an existing VFS file.

## 2026-10-11: phase 3 physical baseline and storage/firmware research

* Local Phase 2 commits and connector-created remote equivalents had identical trees but divergent SHAs. Preserved the local tip under `research/evo-memory-storage-local-phase2` and aligned the working branch to the remote tip; no completed work was discarded.
* Read-only Evo inventory: OS 7.0.0.3996, 961,536 B total RAM counter, 481,256 B free user RAM, 3,141,632 B total flash counter, 2,187,276 B free Archive. Installed pre-Phase-2 Arch84 reported 54,960 B free GC heap and a 2,146 B bounded block at first prompt; `pwd; ls` gave 55,680/1,957 B, and `pacman -Q` 53,536/1,934 B. See `docs/evo-phase3-hardware-validation.md` for screenshots and caveats.
* `A84SH` now imports `A84CP` on first completion use. Matched 127,800 B requested MicroPython emulator heap: prompt free 37,536 -> 39,424 B (+1,888), file-cycle minimum 32,528 -> 34,432 B (+1,904), bounded block 4,741 -> 4,977 B (+236). A low-memory Tab failure now returns empty candidates without terminal fallback; four 103 KiB key-fuzz seeds passed. CPython shell suite 156/156 and an emulator typed-Tab test passed. Physical post-change measurement is pending.
* Offline compression candidate reuses bounded `A84CY` LZSS in independent list blocks. It saved zero list variables for individual demo-package files, which are all short; representative larger source texts saved 4–8 lists. New magic values prevent old readers from mistaking it for the existing `X` format. No migration or device write occurred.
* Added a collision-checked, SHA-required cold-list restore companion. A test mock accidentally delegated one invalid synthetic transfer to the real USB library. The Evo replied `INVALID_DATA_PAYLOAD`, but `X0002` disappeared. Restored the exact Phase 2 export; USB readback matched all 1,410 bytes and SHA-256, and read-only `fsck` found 7 external files, 5 packages, 0 missing files and no problems. The test now uses a fake object with no USB send implementation. Treat failed raw transfers as potentially mutating.
* Downloaded TI's public US Evo 7.1.0.4421 bundle to `/tmp` for static analysis only. SHA-256 `86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96`; ZIP metadata targets product 23. Ten MCUboot-format images each have a matching SHA-256 TLV and an RSA-3072-PSS signature TLV. Signatures and boot enforcement were not verified; no firmware was flashed. Exact core, TrustZone settings, physical partition map, and Python heap policy remain unknown. See `docs/evo-hardware-architecture.md`.
* Pending hardware comparison: approval is required by the project safety instruction before replacing installed `A84NF`, `A84SH`, and `A84CP`. Their `*BAK` Archive copies exist; no backup refresh is planned. Full `deploy.py` targets 58 modules plus launcher, including two modules without observed backup copies, so it is not the comparison path.
* Final quick emulator gate: all 18 desktop files, differential fuzz, normal and 103 KiB key fuzz, command fuzz, and editor passed. Flash repository, archive extract, and 40-file power-cut scenarios still failed as documented in Phase 2; do not call the gate green. `test_bigfiles`, `test_deploy`, `test_vm`, `test_vm_reliability`, `test_vfs_transaction`, Phase 2 research tests, 12 new tests, `genman --check`, and small-heap `test_vm_pressure` passed separately.

## 2026-10-11: approved three-program hardware validation

* With explicit approval, updated only Archive programs `A84NF`, then `A84SH` and `A84CP`, via locked selective `deploy.py --archive-modules --no-bak --only`. Dry runs named only those targets. Backups were present before and unchanged afterward; `X0002` and all 187 variables remained listed. No firmware or whole-system deploy was used.
* Fresh-session `free -l` at first prompt: installed old build 54,960 B free / 2,146 B bounded block; `A84NF` stage 56,832 / 2,664; full stage 58,704 / 2,177, with a repeat boot 58,976 / 2,936. The first full-stage boot showed +1,872 B for each change, +3,744 B combined. The block size varied and did not scale with total heap.
* After `pwd; ls`, old/`A84NF`/full-repeat free: 55,680 / 57,552 / 59,808 B. After `pacman -Q`: 53,536 / 55,264 / 57,808 B. One mistyped line from key timing preceded the `A84NF` post-pacman reading. Tab completed `mkd` to `mkdir`; free then fell from 58,704 to 56,736 B as completion loaded. Read-only `fsck` found 7 list-backed files, 5 packages, 0 missing and no problems. `selftest 2` from another fresh boot passed 50/50; exited Python to app launcher afterward.
* Matched-path emulator timing of five `pwd; ls` runs had median boot 528 ms both before and after, so deferring completion caused no measured emulator startup penalty. No hardware monotonic timing was recorded. Data and screenshots: `research/results/evo-phase3-hardware-staged.json`; methodology and limitations: `docs/evo-phase3-hardware-validation.md`.

## 2026-10-11: Phase 4 backup, codec, and static firmware continuation

* Added a resumable read-only `tools/evo_backup.py`: one directory snapshot, private atomic desktop files, a fsynced manifest, offline verification, and retry only of failed exports. The long-read wrapper now overrides the library's explicit five-second read timeout. On the physical US Evo, all 187 directory variables exported after recognizing CBOR-array settings and header-only empty built-in lists; offline verification passed after moving the 1.5 MiB backup to `~/Arch84Backups/evo-phase4-2026-10-11` (0700). A later read-only directory query matched the prior 187-entry directory exactly. Restore of these files was not attempted; `restore_verified` remains false. See `docs/evo-usb-backup-reliability.md`.
* `tools/evo_cold_restore.py` now treats a send exception as indeterminate, requires readback SHA-256 after an opt-in write, and can select an `X` list only from a fully verified backup manifest. Mock tests cover send and readback failure. No Phase 4 USB write was performed.
* The offline compressed-list candidate now uses the existing 8486 raw block as fallback and a new 8487 compressed block with a 768-byte decoded cap and Adler-32. Decoder tests reject corrupt header, payload, checksum, length and padding. Desktop corpus: `A84FS.py` 31 to 24 lists, `A84SH.py` 27 to 18, 4 KiB random 9 to 9. Whole-file CPython encoding peaks 55–73 KiB for the sources, so on-device writing remains disabled pending a streaming implementation and hardware heap measurement. See `docs/evo-compressed-storage.md`.
* `A84CD.evict()` now includes the lazily imported `A84CP`. A matched 127,800-byte MicroPython Unix-port test recovered 1,808 B after Tab when evicted; before the change, eviction removed zero modules and recovered zero bytes. Fresh-boot idle heap is unchanged. The installed Evo `A84CD` was not replaced. The integrated emulator/desktop benchmark booted at 39,424 B free and reached a 36,816 B minimum after GC; see `research/results/evo-phase4-benchmark.json`.
* Extended the offline firmware parser with image extents, body digests, keyhash fingerprints, dependencies and protected security counters. TI's 7.1.0.4421 bundle still has ten hash-consistent MCUboot-format images and two distinct keyhash values; signature verification, key trust, exact core and native loader remain unknown. The reported official 7.0 URL returned HTTP 404, so no second authentic bundle was compared. No firmware was flashed. See `docs/evo-native-execution.md` and `docs/evo-phase5-roadmap.md`.
* Verification: 10 backup tests, 8 restore tests, 7 codec tests, 4 firmware-parser tests, one benchmark test, 14 research-tool tests and 3 lazy-completion tests passed. Existing `test_storage.py` (68), `test_blobs.py` (34), `test_pacman.py` (56), `test_vfs_transaction.py` (3), `test_bigfiles.py` (31), and `test_deploy.py` (8) passed. The quick emulator gate passed its desktop files, fuzz cases, low-memory key fuzz and editor but retained the same three documented Phase 3 failures: flash repository, archive extraction and 40-file power-cut. No new gate failure was introduced; log at `research/results/emu-phase4-quick-gate.txt`. The current hardware build was not replaced, so the `A84CD` change is emulator-validated only.

## 2026-10-11: Phase 5 scratch storage and recovery experiments

* Copied the unchanged 187-variable backup to the separately mounted 1 TB HDD without overwriting it. Both copies passed local validation; the manifest SHA-256 matched. Restore of the 187 original variables remains unverified.
* Added `tools/evo_scratch.py` with reserved `Z84R`/`Z84A` names, cross-type collision checks, RAM/Archive reserves, fsynced journals, overwrite policy 0, readback SHA-256, and content-checked cleanup. Eight mock tests include partial transfer, changed content, and changed location. `Z84R` in RAM and `Z84A` in Archive were each created, USB-readback-verified, and deleted. The final device directory had 187 variables. A first `Z84R` cleanup attempt timed out in directory preflight and was logged as indeterminate; after the Evo responded again, retry verified the original hash and completed. No existing `X`, `S`, or `*BAK` variable was intentionally changed.
* A new, collision-checked `EVOCOLD` program called `ti_system.recall_list("Z84A")` while that list was archived. The Evo displayed `ERROR: ARCHIVED` and instructed unarchiving; Python stopped despite a `try/except`. `EVOCOLD` was verified against its exact source readback and deleted. The 86-byte directory list consumed 140 bytes of firmware-reported Archive during its creation; this is one small-list observation, not a capacity limit. See `docs/evo-phase5-experiments.md` and the screenshot.
* Extended offline 7.1 firmware inventory with vector candidates and Python/runtime string markers. Two image bodies begin with plausible Cortex-M vector words; image 1 contains `tipython` and `heap_lock`, and image 7 contains memory-allocation error text. Exact CPU core, heap configuration, executable policy, trust enforcement, and native loader remain unknown. No firmware was flashed.
* `A84CD.evict()` no longer builds full command/module lists when recovering from low memory. In 20 matched CPython calls, median temporary peak fell 2,969 to 567 bytes; 32-bit MicroPython emulator boot free stayed 39,552 bytes and scenario minimum free rose 36,848 to 36,928 bytes. No device build replacement occurred. The Phase 5 quick emulator gate retained the same three known failures (flash repository, archive extraction, 40-file power-cut), with no new gate failure. The 64 `test_evo_*` research tests, 162 focused storage/package/reliability tests, lazy-completion test, and 156 shell tests passed.

## 2026-12-22: boot 86 s -> 54 s (bundles), largest free block 3 KB -> 27 KB (gc.threshold)

All numbers from the TI-84 Evo (OS 7.0), launch key to the login greeting, modules in the Archive.

* **Where the time went.** Importing a module that does not exist takes 7.4 s (15.4 s the first time); a real one takes
  3.6-5.3 s almost whatever its size (A84CE 2.9 KB: 3.6 s, A84FS 14 KB: 4.1 s). So finding the file is most of the cost, and
  boot did 12 imports (A84CE also loads A84PE, A84SH loads A84CP and A84SD): 57 s of the 86 s. The search probably goes
  through the whole file directory, so fewer files on the calculator should help too; that part is not tested.
* **tools/bundle.py, `deploy.py --archive-modules --bundle`.** The 13 boot modules are merged into A84B1-A84B4 (71 KB, one shared
  namespace each, comments dropped) and registered in sys.modules under their own names. Module loading 57 -> 21 s, boot 53-54 s
  (three runs). The separate modules stay on the calculator: the launcher falls back to them when a bundle is missing or does not
  fit, and the *BAK system uses only those.
* **`gc.threshold(8192)` first in the launcher** (written 2026-10-18, never measured until now): largest free block at the prompt
  2,445 -> 26,889 and 26,943 B (two boots), total free unchanged (about 61 KB), boot time unchanged.
* Tried and rejected: three bundles (48 s, but largest block 4.2 KB, one run); the whole system as precompiled .mpy (about 140 s,
  largest block 5.2 KB): bytecode saves the compile but loads at about 1 s per KB.
* `selftest 2` on the device: 50/50, 0 lowmem, also before these changes. Desktop: every test file passes, also with the bundles
  standing in for the modules. The emulator gate was not run (its MicroPython 1.20 build is not installed).
* Left: about 24 s pass between the launch key and the splash (Python app start, finding ARCH84), before any of our code runs.

## 2026-12-22 (evening): save fix, safe shutdown, five keys, reliability branch merged

Everything here is from the desktop and the emulator until the device entry that follows.

* **Save bug.** A module that ran out of memory while loading stays in `sys.modules` half-built; `df`, `archive` and the list writer
  could leave A84CY/A84SW like that and the next `sync`/`exit` failed. `A84FS.whole()` checks for the last name of the module.
  Same 24 random sessions: 5 failed before, 0 after.
* **Shutdown.** `true; exit` in a startup file closed Arch84 on every start; `exit` in a script closed everything. `exit [N]` now ends the
  script; `reboot`/`poweroff` are refused in both; `--help` and unknown arguments do nothing.
* **`cat > f`** (and sort, wc, head, rev, nl without input) keeps f.
* **Keys.** 2nd + 1 2 3 5 = ! @ # %, 2nd + window = backtick.
* **Merged `research/evo-memory-storage`** (package transactions, bounded readers, lazy completion, `deploy.py --only`). Completion
  left the bundles (loaded at the first Tab). The greeting moved to A84B2, and `unload()` now removes its names from the shared
  namespace. Emulator, before -> after: boots from 108 -> 106 KB, can save from 128 -> 122 KB, free at the prompt 56,352 -> 58,048 B.
* **Finding: below about 122 KB of Python heap Arch84 boots but cannot save.** The calculator's heap shrinks as its RAM fills.
* **Finding: MicroPython 1.13 use-after-free** when the name table cannot grow; see `emu/README.md`.

**On the calculator (10b2422):** 63 programs sent in 14.5 s; boot to the prompt 58 s; `free -l` right after login 62,240 B free, largest
block 26,014 B; the five keys, `cat > f`, `exit 3` in a script and `poweroff --help` behave as above; `selftest 2` 50/50, 0 lowmem;
files saved, app closed and reopened, files back. Pushed to `main`; the 59 backups refreshed (22 had changed) and read back.

## 2026-12-22 (night): pacman keeps your settings and refuses to break things

* `-S`, `-Su`, `-Syu` and `-U` check the whole change first: `lib 2.0` is refused while something installed wants `lib<2.0`.
* `-Su` plans dependencies (it upgraded in alphabetical order, so `app 2` needing `lib 2` failed; new dependencies were not fetched).
* Files under /etc and /home that you edited survive an upgrade (the new default lands as `.pacnew`, only when it changed) and a removal
  (`.pacsave`, unless `-Rn`). Programs are always replaced.
* `deploy.py` no longer lists the calculator's files (that can freeze it): each backup is read by name, sent only when it differs, and
  read back.

## 2026-12-22 (late): backups, fewer loads, and pacman -Syu fits

* **`tools/a84backup.py`** backs up only Arch84's own lists, by exact name, opens the copy with Arch84's own loader before it counts as a
  backup, and restores (what is there is backed up first; the list that makes a save live goes last). See docs/RAM_CLEAR.md.
* **`pacman -Syu` ran out of memory** at the calculator's heap size after a `makepkg` (the old version too). The planner now leaves before
  the installer loads, and the index is downloaded before the planner loads. Install works from 136 KB of heap (was 146).
* **Fewer loads.** Helpers that always load together are merged (`GROUPS` in tools/bundle.py, `A84KN.together`), only when there is room and
  otherwise one by one: a save 2 -> 1, `pacman -Q` 5 -> 3, `-Ss` 5 -> 4, a mistyped command 1 -> 0. Merging all of pacman was tried and undone:
  compiling a program takes about 4 bytes of free heap per byte of source.
* **Deploying** sends modules without comments, skips what is unchanged, and reads back what it sent. (Rewriting everything on every
  deploy made the calculator stop to defragment its Archive for about ten minutes; leave it alone while it says so.)
* The emulator reports the last screen only: checks that look for an error must make it stay on screen.

## 2026-12-22 (night): the shell language

`if for while until case`, functions with `local`/`return`, `$(...)`, `$((...))`, `((...))`, `[[...]]`, `X=5`,
`${X:-y}` and friends, `*.txt`, `{a,b}`, `2> 2>&1 &> <<< <<`, subshells, unfinished lines at a `> ` prompt, holding
CLEAR to stop a loop, `cat > f` reading what is typed; commands `read source set shift let eval sh type command
printf sleep yes time xargs watch sudo`.

* `test_shell_vs_bash.py` runs 169 snippets through real bash and Arch84 and compares output and status;
  `emu/shtest.py` runs the same ones on MicroPython with the calculator's heap. The second one found what the first
  cannot: the maths recursed once per precedence level and overflowed the small stack.
* Modules: A84PE/A84PW (parser), A84LE (line editor), A84EX (executor) and A84BT (boot only, dropped after login)
  are in the boot bundles. A84SL (reader), A84SR (runner), A84SX, A84SM, A84SV, A84SG (expansions) and A84SB, A84SP
  (commands) load on first use. A84SC and A84SD are gone.
* Output goes to a "sink": None = terminal, a list = memory, a str = file. Nested commands inherit it, so a
  script's output shows while it runs and errors appear in order.
* Memory: the first version could not boot below 128 KB (108 before). What helped: smaller modules; boot-only code
  dropped after login (4.5 KB); the compressor in two halves (A84CM, A84CY); and above all the order. Single modules:
  display and other big compiles first, shell late: boots from 109 KB, saves from 121 KB (124 before).
* **Bundle layout and scattered memory.** On the calculator the first build had 52.8 KB free but a largest block of
  2.7 KB (22 KB before): a 27 KB bundle's compile filled the heap and left what survives all over it; in the emulator
  saving then failed after a few commands. The emulator had hidden it by skipping that bundle for lack of 1 KB. About 30
  layouts were compared at six heap sizes, `emu/heapcheck.py` now guards the result.
* **A failed import costs 18 s.** `import micropython` (for `opt_level`) was tried first in the launcher. The
  calculator has no such module, so it searched every file: 60 -> 79 s to the prompt, and nothing was saved. Removed;
  a test now allows only imports the calculator has.
* **Lost keys.** `TiTerm.read_key` threw away keys pressed while something else ran, so fast typing after a pause
  lost characters. They are queued now; a repeat of the same key still counts as one held key.
* `python`: files, `-c`, a `>>>` prompt; a script that starts with `#!/usr/bin/python` is a command.
* Changed on purpose, tests adapted: an unquoted empty variable is no word and one with spaces is several (as in any
  shell); `a>b` works; `ls` into a pipe or file prints one plain name per line; scripts keep their variables and `cd`
  to themselves.
* Known differences from bash: `>&2 2>f` is read as `2>f >&2`; the last part of a pipe runs in this shell (so
  `... | read x` works); no `&` jobs, arrays, `=~` or `getopts` yet.

### 2026-12-22 (late night): grep, sed, less, first Python packages

* A84RE is the shared pattern matcher (own stack, longest match); 18,000 random patterns against GNU grep, 5 odd ones differ.
  A84GP (grep), A84CA (sed) and A84LS (less) use it; test_text_vs_real.py compares about 125 commands with the real tools.
* 2nd+ENTER searches the history for the typed text anywhere. less keeps 240 rows in memory.
* Snake and cmatrix are packages run by `python`; emu/gametest.py installs and plays them. Only `getrandbits` and `seed`
  are used from `random`, the only two known to exist.
* `selftest 2` on the calculator (build 00d1714): 54/55, 1 lowmem ("big wc -c"), 0 failures. This is a step back: before the
  shell language it was 50/50 with 0 lowmem, in the emulator at every size from 153 to 161 KB. Now the emulator gives
  53/56 with 3 lowmem at 158,500 and 32 lowmem at 155,000. Inside selftest only 20-24 KB is free (the test and its sandbox
  need the rest) and A84GP needs about 27 KB to compile. At the prompt 43-53 KB is free and the same commands work.
  To do in the memory round: less resident shell code, or a smaller selftest.
* `=~`, getopts, pushd/popd/dirs. pacman lists the packages and asks before it installs or removes (`--noconfirm`).
* less stopped with a TypeError on the calculator: MicroPython's next() has no default. Tested on desktop Python only; now in
  emu/edtest.py. The grep and sed cases run on MicroPython too (emu/shtest.py).
* Boot to the prompt: about 79 programs on the calculator 67-69 s, 82 programs 75 s, 87 programs 78 s (one run each). +7 s for
  3 programs and +3 s for 5 do not fit a simple cost per file; the time per bundle has to be compared first.
* On the calculator: `python -c`, CLEAR stops an endless loop, 2nd+ENTER history search, grep and sed patterns all work.
* Boot frames (v7/v8, seconds): 31-34 before any of our code runs, then 6-7 for each of the four bundles, then 10 for drawing a
  progress line for each of the 11 modules that are in the bundles anyway, then 6-7 to the greeting. The launcher now draws
  nothing for modules that are loaded already (771 -> 436 draw calls in a session). The first part grew from 24-29 s to 31-34 s
  as programs were added.
* `selftest 2` on 9a09268: 52/57, 4 lowmem, 1 failed (reboot). The failure was a shortage too: the save before the reboot ran out
  of memory, the reboot was refused, nothing changed; selftest dropped the message. Now counted as lowmem. The case list of a
  part takes 9 KB as tuples; as text it would be about 4.
* emu/baktest.py: the *BAK programs start and work with nothing else present, started by the small launcher an update will send first.
* Build 3c47ead on the calculator: 68 s to the prompt (78 before the launcher change). less works: `seq 60 | less`, `/4.`, `nn`, q.
* pacman -Sy ran out of memory after less had loaded its parts: pacman now drops the other commands' modules first when less
  than 52 KB is free. At 155,000 (3.5 KB below the calculator) A84PN + A84NT still do not fit; to split in the memory round.
* pacman -Sy no longer looks for flash repositories (R84REG) that were never there: a missing program costs 18 s. `-Syy` looks.
* pacman over the network in the memory there is. On the calculator `pacman -Sy` downloaded the index and then ran out of memory.
  emu/nettest.py reproduces it: the emulated calculator draws the frames, the real bridge code answers with key presses.
  `pacman -Sy snake` needed a heap of 170,000 (the calculator is about 158,500); it now works from 155,000. What helped:
  A84NT in two parts (A84NS), makepkg (A84PK) and removal (A84PR) apart from pacman, no rename in -Sy (it loaded cp/mv),
  downloads before the installer is loaded, the 3 KB reserve block for all of pacman, and no second copies of
  shared parts after a failed import.
* A84CD: the tables of commands and helper modules are strings: 1.1 KB more free at the prompt.
* On the calculator (5e062fe): `pacman -Sy`, `pacman -S cowsay` with the question answered n and y. Backups refreshed.
* System updates (docs/UPDATES.md): signed releases (tools/a84release.py), tools/a84update.py, OP_UPDATE in the bridge, A84PU on the
  calculator. emu/updtest.py stops an update after every program sent: the emulated calculator starts the old version or the backup
  each time and the update can be continued. Found by the tests: saving while pacman still had its lock would have locked
  pacman in the updated system; the system step now runs at the next prompt, when pacman has also left the memory.
* The bridge gets its own folder (tools/install_bridge.py).
* First real system update on the calculator (0.0.7, build 8ed25ad). Sending much made the calculator defragment its Archive (it
  answers "busy" for minutes): the updater now waits, holds the USB lock for the whole transfer, and was continued with --finish.
* Everyday commands as packages: coreutils-extra (15), diffutils, hashsums, util-linux-extra, tree; compared with the real ones
  (test_packages.py; the real `patch` accepts what our diff writes). `head`/`tail`: -c, -n -N, -n +N.
* `python` compiles a program piece by piece (docs/APPS.md): diff (4.5 KB) went from out of memory to working at 155,000 bytes.
  The installer writes files of 200 characters and more straight into lists: a 9 KB package installs at 155,000.
* `pacman -Syu` for real: typed on the calculator, build 8ed25ad -> b54234d, 9 programs sent, files kept. (The bridge's own copy of
  the updater was older and gave up early; the new version had started anyway.)
* Apps: files, notes, todo, calc (packages), on a small toolkit (A84TK, docs/APPS.md). Large programs run after the unused modules
  have left (22 KB more).
* pacman no longer holds the package list in memory (1 in 40 installs ran out of memory with 15 packages): rows are read one at a
  time, the mirror's index is kept once, downloads go into lists as they arrive. 75 packages work at 155,000.

## 0.0.8, 2026-12-23 -- 5 KB more memory at the prompt
- The launcher keeps the code of all its functions while Arch84 runs, so it only draws the first line now; the start-up
  screen and loading are A84BO, which leaves with A84BT. `alias`, `export`, `env`, `history` ... (A84CE) leave after the
  startup files ran and load again when typed. Saving and `exit` (A84EN) always stay: they must work with full memory.
- The 3 KB kept for saving is allocated again after those left. Before, it sat at the top of the heap, where the big
  free block is. The text terminal's drawing goes away when there is the colour one.
- Emulator, free / largest block: 155,000 heap 52.2 / 11.1 -> 57.5 / 10.4 KB, 158,500 heap 55.5 / 14.5 -> 60.9 / 13.7 KB.
  Largest block grows evenly with the heap; other groupings of the bundles looked better at one size and failed at the next.
- Tried without gain: putting all names in the name table early (tools/bundle.py). The pieces moved, the holes stayed.
- The bridge sends up to 8 pieces per answer while none get lost (it was always 4), and gives up after 20 rounds without
  any progress.

## 2026-12-23 -- snake and cmatrix on the calculator
- `ti_draw.fill_rect` refuses a width or height of 1 ("cannot be negative"); 2 works. Snake stopped there. The emulator
  refuses it now too. cmatrix 1.1 ignores the bridge's keepalive press (key 32), which ended it after up to 150 s.

## 2026-12-23 -- a save that was refused, an index that is not sent twice
- After `sed -i` on a short file no save was possible ("verify failed: saved tree differs"; the old save stayed): sed left
  the text as a list of pieces, the loaded copy was a string, and the check compared the two forms. sed hands over the
  normal form now, and the check compares the text. In every version since `sed -i` exists.
- `pacman -Sy` sends the checksum of the index it has ("index2#SUM"); the bridge answers 304 when it is the same. That
  download took 62-79 s.
- Downloads are 27% smaller (all packages: 42,317 -> 30,686 bytes on the wire): a chunk may refer to the 1,000 bytes before
  it (flag 2), and the bridge looks for the shortest encoding. The calculator asks for it with "+" at the end of the URL
  ("...#+"), so old and new versions of both sides work together. The bridge waits 0.35 s after each chunk (was 0.12).

## 2026-12-23 -- pacman in less memory
- On the calculator, `pacman -Su` ran out of memory after a long session (150,528 bytes in `free`: like 154,000 in the
  emulator, not 158,500 any more). Now its planning (A84PB.choose) leaves before the download, fetching and installing are
  A84PG, and a download unpacks into one buffer it allocates at the start. Same session in the emulator: 154,000 works
  (before: 155,000), 152,000 still stops, rolled back. The network test runs at 154,000 too.
- After "ash: out of memory" the loaded commands leave, so that a second try has room.
- The launcher collects garbage before it decides whether the bundles fit: without that, one start on the calculator went
  module by module (85 s, 16 KB free at the prompt).
- `reboot` gives back what the commands before it loaded: 37 -> 52 KB free (emulator). On the calculator it had come back
  with 31 KB instead of 45, and `pacman -Syu` failed.
- About one key press in 800 gets lost, and with it everything after it in the batch. The calculator shows a missing chunk
  at once now (STATUS with round 0), the bridge goes back to it, and chunks are 220 bytes (300 before). Modelled time for
  two files (6.9 KB) at that loss: 1,273 s with yesterday's bridge, 365 s now.
- A full list costs 1.2 KB of user RAM, and the Python heap is sized from what is left of that. Files kept in lists that
  were replaced or removed stayed full for good: after two updates 72 lists held 86 KB, 35 of them unused, and the heap was
  124 KB instead of 150 (bundles refused, module by module start, save on exit out of memory). A verified save now empties
  the lists nothing refers to; `fsck -r` finds strays of sessions that ended without saving. `a84update` waits 300 s.
- Programs are sent as lists of short texts now and compiled one after another (`tools/bundle.py`, `pieces`). Compiling a whole
  program took 4 bytes of free heap per byte at once and left its results scattered over that room. Emulator, largest free
  block at the prompt: 43-46 KB instead of 10; with the calculator's own files and a 134-140 KB heap the save could not even
  be read at start before (a 1.4 KB request failed with 24 KB free), and `sync` was "out of memory".
- Correction to the entry above about leftover lists: they explain 11 of the 26 KB the heap had lost. The other 15 are the
  lists in use: 485 characters of a file take 1.26 KB of RAM, which is about 400 bytes of heap at the next start. Files in
  lists are not free. Measured on the way: an archived list cannot be read from Python (the OS closes the app with "ERROR:
  ARCHIVED"); 46 bits per number come back wrong, 40 do not; importing a 4 KB program from the Archive takes 10 s.
- Known limit: `pacman -Syu` with the calculator's packages needs a heap of about 154 KB. With less it stops, unchanged.
- **Start: 25 s were TI's own modules.** `import ti_draw` takes 20.7 s and `import ti_system` 5.1 s: both are Python code on top of
  the built-in `ti_graphics` and `ti_sys`, which load in 0 ms. Arch84 uses those now (`TI`, `TD` in A84FS). The functions of
  `ti_system` are the very same objects; drawing is as fast; `fillRect` also takes a size of 1. `setColor((r, g, b))`,
  `drawString(text, x, y)` with y the top of the letters, `fillRect(x, y, w, h)`, y from the top of the screen (status bar 30).
  Other times: a stored program 5.1-5.6 s to find, one that is not there 15.5 s, and `import random` 15.5 s although it is built
  in, because all programs are searched first (`urandom`: 0 ms). Compiling: 1.1-1.2 s for bundles 3 and 4.
- **Less memory while loading, smaller programs.** Programs are now `_T`, a list of their pieces, and the launcher's `import`
  (`builtins.__import__`, which the calculator lets a program replace) compiles and frees one after another; before, a program held
  all its text until its last line. The bundler also gives local variables one-letter names (MicroPython keeps every name for good)
  and puts several statements on a line (each function carries a table of its lines): 516 -> 440 KB for all programs.
  `unesc` used a list with one entry per character (4 KB in one block for a 1 KB line of a package).
  `pacman -Syu` with the calculator's real files: needed an emulator heap of 153,000, now 147,000 (the calculator is at about 150,000:
  the emulator's stand-ins for TI's modules take 9 KB of its heap). Not better: saving at 128,000-130,000 still runs out.
- **History in its own lists** (`SHIS0`..): `exit` has nothing else to save when no file changed. The old `~/.ash_history` is read once
  and removed at the next save; with $HISTFILE or another $HOME it is still a file. Older versions simply start with an empty history.
- `import random` took 15 s (all programs are searched before the built-in module); it is there from the start now.
- On the calculator, 2026-12-23 03:40, build 62d288c: `free -l` 137,088 total, 43,936 free, largest block 28,360 (evening before: 33,104 and
  9,923). `pacman -Syu` upgraded cmatrix and snake (from files already in the cache; the index came over the network, 2 KB in 151 s).
  A save went from 8 blocks to 2 because the package lists left the tree. In the emulator, with the download, it works from 144,000.
- **The whole of `pacman -Syu` works on the calculator** (2026-12-23 04:04): index 2 KB in 133 s, snake 1.2 (3.6 KB) in 108 s, installed, then
  the system itself (8 programs that differed) and a restart, all from one command.
- **Dates, modes and owners.** `Node.t` (minutes since 2020, 0: unknown) and `Node.m` (mode + 4096 * user, None: what is usual for the
  path, `A84FS.usual`), so a file without a chmod costs nothing: `data` and `t` share one 16 byte block. They are saved behind the end mark
  of the record stream (`A84CY.write_meta`, `A84CZ.read_meta`), one entry for each node that has any, in the order of `walk()`. Versions from
  before stop at the end mark: b54234d, a2489d0 and 62d288c load such a save, and drop the times when they save. New: `stat`, `chmod`,
  `chown`, `ls -lhtSr1dRF` (A84MD). On the 32 columns `ls -l` leaves out links and owner; into a pipe it is the usual line. Nothing is
  forbidden by a mode yet. A save whose checksum is wrong only at the very end now loads with a warning (it was not noticed before).
- `sync` makes room first when less than 30 KB is free: after `ls -l` it ran out of memory at 134,000.
- **Links** (`ln -s`, `readlink`, `find -type l`, `test -L`, `ls -l`): a small file whose text is the target, with the mode
  `A84FS.LINK`; versions from before see that file. `VFS.get(path, False)` is the link itself, `VFS.real` (A84CG) the path without
  links. `rm -r`, `cp -r`, `find`, `du`, `chmod -R`, `tree` never go through one. `test_links.py` runs random commands next to the real
  ln, cp, mv, rm, mkdir (6,000 sequences compared once). That found `mv link target` and `cp -r b b` destroying the file: both are
  refused now ("they are the same file"). No hard links: a file has one name.
- Archives keep dates, modes and links (behind the end mark, as in a save). `touch -c -d -r`.
- `rm -r > /dev/null` (a mistyped command into a generated file) raised VFSError; older than this branch, found by `fuzz_shell` 16.
- **Memory.** Dates and links cost 3 KB of the memory that is always used. Won back: the check of a save (A84CY.save, verify), the
  reader of the old store format (A84V1.read1) and resolving links (A84CG) are loaded with what uses them; the index half of A84PN is
  A84PC. After writing, the compressor is dropped before the save is read back, text is read in pieces of 512 instead of 1,024, and the
  compare is tried once more without the other commands. Saves with a compare, `ln; ls -l; sync` five times each: all from
  137,000 up (62d288c: some skipped it up to 140,000 with fewer commands). `pacman -Syu` works from 144,000, as before.
  Tried without gain: `MemStorage` in a module of its own. `micropython.opt_level` cannot be used: no such module.
- `selftest 2` on e41965c on the calculator: 53/57, 4 lowmem (big wc, grep, tail, head), 0 failed; it took between 5 and 9 minutes.

## 2026-12-23, morning: awk, bc, services, users, a desktop
- **The table of names.** MicroPython keeps every name it has met; at about 1,260 the table doubles and needs 5,136 bytes in one piece (the
  message says "allocating 1280 bytes"). Without it no program loads until a restart. `tools/bundle.py` now shares private names
  between programs (`private()`): 832 -> 731 at the prompt. `test_built.py` runs 22 suites on the generated programs, since the renaming can break them.
- `awk` (compared with gawk) and `bc` (compared with GNU bc). A program marked with `OWN` is emptied by hand when it ends: the collector keeps
  anything an old stack slot still points at.
- **Services**: `/etc/systemd/system/NAME.service`, `systemctl enable` links it into `multi-user.target.wants`, boot runs those. The journal is a file.
- **Users**: the first `useradd` writes `/etc/passwd`; from then on modes and owners count (`A84UA`, asked by `VFS._parent`, `_file`, `listdir` when
  `vfs.uid` is not 0). Without it nothing is forbidden, as before. `su` keeps what `exit` goes back to in `sh.su`. No passwords.
  `test_users.py` lets a second user try 400 random commands on other people's files: nothing may change.
- **Desktop**: `startx` (A84XS) loads the launcher (A84XD), drops it, runs the program, loads it again. "Console" is the ordinary prompt with
  `sh.desktop` set; `exit` then returns. Programs are `.desktop` files in the packages; an icon is a colour and boxes of five characters.
- `quest`, 24 levels. As a Python program it ran out of memory at level 2. As a shell script without `if`, `!`, functions and `grep` patterns it can
  be played from 146,000 on. (**Wrong at first here: "the calculator is at about 152,000". See the next section.**)
- That found: **a script that ran out of memory while reading an `if` went on with the lines inside it, without the condition**. It stops now. A program
  that did not fit gives back its text at once, and a command is tried once more after the failed try has unwound.
- **Doom** (games/doom84): the real E1M1 drawn on the PC with the work counted, plus the calculator timed: 2-3 frames a second are possible.

## 2026-12-23, later: the emulator was too kind; names, saving at exit

- **The calculator is like the emulator at 139,400, not 152,000 or 156,880.** `free` on it: 134,528 in all, 37,344 free, largest piece 22,829.
  Python gets the RAM that is left, and **installed packages live in lists, in RAM**: 9 bytes hold 5. Five small packages (cmatrix, cowsay, diffutils,
  snake, tree) are about 18 KB, with nothing else the heap is about 159,000. `emu.HEAP` is 139,000 now. `quest` could not be installed at that size;
  1.1 has four level files instead of 24, installs from 139,400 and plays about three levels between two "out of memory" (`quest` again goes on).
- `A84CD.room(low)`: before a script starts and after a command is loaded, what is not in use goes when little is left. Scripts used to collect every
  command they had used until one ran out half-way.
- Saving when memory is short: A84CM loads before A84CY, the check of a save is a program of its own (A84CV), and the second `exit` takes the shell
  apart first (`A84EN.end_shell`, 11 KB). Sessions of 48 commands: all saved from 133,000 up; before, 5 of 11 failed at 136,000.
- Names are never freed: 743 after the boot, about 26 more for each program used, 1,737 (27 KB) after 48 commands. Strings of up to 10 characters count.
- Gate: `emu/needtest.py` is new (14 heavy commands from a fresh prompt at 135,000 and 139,000); games, apps and packages also run at 139,000.
  `shtest` and `baktest` stay at 156,880 as before, because at 139,000 they fail: 350 snippets in one session without a prompt (74 differ, also
  in build 29bfd1b), and `pacman -S` in the backup system (one program per module). In sessions of 10-30 snippets 0-1 % run out at 139,000,
  nearly all `[[ =~ ]]` or sed. `room()` before the regex engine was tried and did not help (summed over five session lengths).
- `pacman -Sy --noconfirm snake` over the network now and then runs out at 136,000-139,400; it rolls back, and a second try usually works.
  `emu/pkgtest.py` and `emu/apptest.py` ask up to three times at 139,000 (only there) and print how often (`nettest.install`).
- At 1,260 names nothing could be loaded any more, not even the save: `exit` then lost the session. The table is now made to grow at the prompt (A84NM) and
  `exit` stays when saving fails, until it is typed again. 56 sessions of 48 different commands: failed saves 14 -> 0.
- `man` loads a third of the pages. The journal is its own program (A84JR). PlainTerm (A84PT) and MemStorage (A84MS) are not resident any more.
- On the calculator: startx, Snake from the desktop and back, awk, bc, useradd, su, "Permission denied", userdel, the journal, `pacman -Syu` (25 programs).
  `selftest 2`: 52 of 59, 7 without enough memory, none failed.

## 2026-12-23, saves read one program less

- While the bundle A84B5 was still loading, `whole("A84CM", ...)` at the top of A84CY did not find A84CM in `sys.modules` and read it a second time from its
  own program, in every save. `tools/bundle.py` drops such a call for a module of the same bundle (test in `test_bundle.py`).
- Calculator, `time sync` twice: 22.7 s and 19.4 s before (19434b0), 11.7 s and 12.7 s after (bbbcbf7).
- The bundle is only used with 27,000 bytes free (22,000 before). 29 sessions of 48 commands per size: unsaved 0 at 133,000, 136,000 and 139,400, as before;
  at 130,000 18 instead of 13.

## 2026-12-23, pacman reads fewer programs; deploy.py --help

- The network side of pacman is two programs, A84BE (NS NT) and A84BF (BM PN PC), instead of five, when 30,000 and 18,000 bytes are free (`A84PX.net`).
  `pacman -Sy` reads 12 programs instead of 16, `-Sy tree` 18 instead of 24 (one of the saved ones each is the save fix above). 48 installs in the
  emulator at 136,000-141,000: 41 worked before and after; higher limits (32,000 and 23,000) gave 40. Calculator, `time pacman -Sy` with nothing new: 123 s before, 89 s and 80 s after (a046a99).
- Tried and undone: pacman trying an undone install once more by itself. The code for it takes room just then: at 136,000 3 of 12 installs
  worked instead of 8, at 139,000 10 instead of 12.
- `deploy.py --help` had no meaning and sent plain copies of 70 programs to the calculator's RAM (2026-12-23). They were restored from a clean copy of
  bbbcbf7 and all programs and backups read back; `fsck` found nothing. `--help` prints the text now, and an unknown option stops before
  anything is sent.

## 2026-12-23, smaller packages and programs

- `tools/mkrepo.py` (`smaller`) packs Python programs without comments, with short local names and without spaces around operators; `tools/bundle.py`
  (`tight`) drops those spaces from Arch84's own programs too. Packages 41 KB -> 28 KB, the four boot programs 82.4 -> 75.5 KB. Both compare the
  syntax tree before and after. cmatrix, cowsay, diffutils, snake and tree with all they store: 37 -> 29 lists (emulator).
- `A84PY.parts` compiles a program in parts that end at an empty line. The first version removed those lines and calc ran out of memory at every size;
  `smaller` puts them back, and `test_apps.SmallerTests` checks that no part gets longer.
- Calculator after `pacman -Syu` (44389d2), fresh start, same five packages: `free` total 134,528 -> 137,152, used 97,056 -> 94,768, free 37,472 -> 42,384,
  largest block 28,213 -> 30,917; `fsck` 44 -> 37 lists; start from the home screen 81 s, 81 s -> 77, 79, 77, 79 s.

## 2026-12-23, boot in 60 s, and downloads without key presses

- Two boot programs instead of four (`tools/bundle.py`): start from the home screen 77-79 s -> 60 s (one run). Largest free block at the prompt
  about 1 KB smaller, memory shortages in the long emulated sessions fewer (133,000: 75 -> 62; 136,000: 53 -> 41).
- What a download costs, traced on the calculator: 24.4 ms for each key press, 5 bits in each. That time is the calculator's own: a tight loop around
  `ti_sys.getKey` gets the same (300 calls of it take 20 ms), leaving out or pipelining packets saves 3 ms at most. Key codes 0x39-0xFF give nothing
  (one key of 160 came through), so there are no more bits to be had.
- Images do not help: an image variable (type 8, to the Archive, `policy=1`) closes the Python app like any other variable. `gotohome=0` in that request
  is refused as a bad parameter, `policy=2` with "user not in receive"; `policy=3` and `memtarget=2` were not tried.
- A lost key cost two chunks and more: the damaged frame took the first key of the next one, so that was lost too, and the alarm (STATUS round 0) only
  went off for the chunk right after the missing one, the one that never arrived. It had never fired. Now four filler keys follow each chunk and
  the calculator reports a damaged frame at once. The same 2,471 bytes: 140.6 s before, 102.6, 113.7, 108.4 s after.
- `pacman -Sy` gets only the changed lines of the index when the bridge has the one the calculator has ("ARCH84-DIFF", A84PC.patched); the result is
  checked against the checksum of the whole index, and that is fetched if it does not match.
- The packages come with the system as programs A84K0-A84K5 (`bundle.shipped`), checked against the index like a download. The names are fixed, so that an
  update overwrites them. `pacman -Syu` lets the system go first when it would otherwise download packages.
- Reading a file from lists made six copies of each 485-byte block; now one buffer serves all of them (A84BL). Together with statements of at most 1,000
  characters in the package programs, all 16 packages install at heaps of 137,500 and 139,000 in three different memory layouts (95 of 96 at the first
  try). At 136,000 four of 16 fail (`emu/slottest.py`).
- A `reboot` now and then keeps about 6 KB: one old module, held by a stale pointer. Which sessions do it depends on the memory layout, even on the
  length of the path of the test folder: one layout kept it in 4 of 10 sessions, two others in 0 of 10, the version before in 1 of 60. Emptying the
  command modules first did not help (undone). `emu/heapcheck.py` now takes the middle of five sessions.
- A program stopped in the middle of a USB transfer leaves the calculator refusing every new one ("NAK'd"), 8 s later too. A Kermit error packet ends it
  (4 of 4); the bridge does that now.
- On the calculator (build 5a7ee1e): `pacman -S calc` with the bridge stopped works, 128 s. None of that is a transfer: about ten programs are loaded one
  after another, at 8-10 s each. (Finding a program: 8.2 s with the six new ones there, 8.7 s before; one that does not exist 21-33 s.)
- After that install nothing large loaded any more, not even `reboot`: 34 KB free, 4,289 bytes in one piece. Not new: a downloaded package left
  5-6 KB in one piece in the emulator, before this version too. The entries of the new files were made while the installer was loaded, so above it, and stayed
  there. Now the prompt makes room when something did not fit (`A84NM.make_room`): it copies the entries of the tree, the copies go to the lowest gaps
  (3-5 KB -> 10-13 KB in one piece), and a single command that could not even be loaded is tried again. The code for it is loaded only then: 1 KB more in
  A84SH had made 137,500 fail.
- **A file could be lost by `exit`** (build 5a7ee1e, on the calculator, and 2 of 12 emulated sessions): after an install the save did not fit into the split memory; the
  second `exit` leaves in any case, and could not save either. Now the first failed save makes room and is tried again at once, only then does it ask;
  and when the shell is taken apart for the last try, the tree is copied too. 0 lost in 18 sessions at 133,000-136,000.
- The calculator reported 133,760 bytes in all today, which is a heap of about 137,000 in the emulator, not 139,000: the files kept in lists take RAM.
- pacman drops what a command does not need before it loads the next part (`A84PX.lighten`; A84PX alone is 8.7 KB), and the prompt tries it again once when it
  ran out. At 137,000 and 137,500 every install and removal works in `emu/slottest.py`, some at the second or third try.
- On the calculator (build 0400ace, now on `main`): `pacman -Sy` with a changed index 7.6 s for the transfer (93 bytes; the whole index 85 s). `pacman -S calc`
  without the bridge: out of memory after 101 s, installed at the second try. `reboot` right after it works, `exit` saves at once, the file written before is there.
- **Installed packages make Python's heap smaller, and that is the next thing to solve.** Total by `free`: 133,632 with 5 packages, 123,136 with calc as well, 128,128 after
  removing it (two starts later still; `fsck`: no leftover lists; where the other 5.5 KB went is not known). Below about 130,000 the start takes 88-90 s
  instead of 60-62 s. After a session that ended without saving, 26 leftover lists (31 KB) had the same effect until `fsck -r`.
- Ideas for it: files of packages that came with the system stay in A84K0.. (Archive) and are read from there, with only a reference in the tree; leftover
  lists are emptied at the start (19 ms for each number).
- The missing memory was the package cache: `calc-1.2.ar84`, `snake-1.1.ar84` and `cmatrix-1.1.ar84`, 24 of the 56 lists, copies that failed installations had left.
  Without them: start 64 s instead of 90, 137,856 bytes in all, 40,512 free, 27,337 in one piece. Now a copy of what came with the system never stays, a
  half-written one neither, and a download that is kept for the next try (mode 444) goes once it is installed (`A84PG.install`).

## 2026-12-23, afternoon: Arch84 as packages, step 1
- Build 1c8323a on the calculator: `calc` installed at the first try (under 2 minutes) and removed, the package cache stayed empty, the next start 61 s with
  36 KB free (137,920 bytes in all before it). The failed-installation path itself is covered by `test_net`, it did not come up on the calculator.
- `A84YS.py` says which modules make which package; pacman shows them. Nothing else changed in what is loaded: the boot programs are 3 bytes larger, A84PX is smaller.
- Found with it, at a heap of 139,000: about 1 in 10 installations runs out of memory. (1) Tidying before the automatic second try could itself run out
  and then cancelled that try. (2) When it ran out just after installing, asking again printed nothing: now "calc is up to date". (3) A
  `StorageError` inside pacman was shown as an internal error. `emu/pkgtest.py 139000`: 12 of 12 afterwards, 10 of 12 before.
- `test_*` and the emulator checks that compare the list of added packages use `pacman -Qm` now; `-Q` also lists the system.
- An installation that runs out of memory is undone and tried once more on the spot, with everything still loaded (`A84PG.install`). `pacman -S calc` at 32 heap sizes
  from 134,000 to 141,750: at the first command 28 (every one from 135,000 up), before 25-26 with gaps in between. The memory was there (12-15 KB), in small pieces.
- The full gate still failed at 137,500, only inside `run_all.py`: it sets one more environment variable, which shifts the emulator's memory. Measuring with 8-16 sizes
  of the environment (instead of one layout) showed that step 1 had made `pacman -S coreutils-extra` worse: 15 of 16 before, 0 of 16 after, from a function that moved.
  At the moment it failed 5.6 KB were free, and 13 KB right after: copies of the block being written. Now `BlobWriter` fills one 485-byte buffer again and
  again, `pack5` reads from it directly, and `pacman -R` reads a package's file list once instead of twice. At 137,500 8 of 8 install and are removed at the first try, at 136,000
  4 of 8 install (0 before) and 8 of 8 are removed (0 before). Compare memory changes with several layouts from now on.
- **Work could still be lost at `exit`** when memory is very low (heap 126,000 to 135,750 after installing calc): 8 of 40 sessions with build 1c8323a, 5 of 80 with the smaller writer. The
  calculator was in that range today (128,128 and 123,136 bytes in all). When the save after `end_shell` does not fit either, it is now tried up to five more times
  with a block of another size held each time (`A84NM.save_again`), so that everything lands elsewhere: 0 of 80 lost.
- **Arch84 as packages, step 2: parts can be left out** (`pacman -R gawk`, `pacman -S gawk`). One string in the launcher, `_LEFT = " gawk AK AT ... "`, written by the
  computer and sent last, does all of it: `A84BO.leave` takes the commands out of `A84CD.MODS`, `unknown` says "awk is not installed: pacman -S gawk", the launcher's import
  refuses these modules at once, and pacman reads what is installed from it. A request without a third word means everything, so older versions keep working.
  The core alone is 94 programs, 407 KB (all: 129, 546 KB), and starts, saves and starts again (`emu/parttest.py`), as the backup system too.
  Before the installer runs, pacman now drops the functions it has finished with. 8 of 8 layouts install coreutils-extra at 137,500 at the first try, and 8 of 8 at 136,000 (0 with 1c8323a).
- On the calculator (34ce278): `pacman -R selftest vm` and `pacman -S selftest` (which adds vm) each send only the launcher and are back at the prompt after 1 minute.
  **Then the calculator stopped with "ERROR: UNEXPECTED ... Reset will clear all RAM".** Just before, the launcher had been read over USB while Arch84 was running, and a
  line was typed right after it without looking at the screen. USB transfers close a running Python app, so the keys probably went to another screen. Likely, not proven.
  Read programs only after `exit`, and take a screenshot before typing.
- The "ERROR: UNEXPECTED" screen went away by itself during the USB backup, without pressing Reset: RAM, the launcher and all 36 files were still there. So on that screen: back up
  first (`tools/a84backup.py` works there), then look again before pressing anything. `tools/type.py` now types only when it sees Arch84 on the screen.
- `pacman -Q`, `-Si`, `-Ss` load one program less (5-10 s each on the calculator): `A84PQ` is shipped with the table `A84YS` inside. Putting PM, PD and PX into one
  program as well was dropped: at 137,500 two of 8 layouts then no longer installed coreutils-extra (all 8 at 139,000 and 141,000 did).
- Leaving parts out, made safe for calculators that have only the core: changing the parts of the version that runs no longer goes through the small "update not finished" launcher
  (which needs the backup copies): the old launcher works until the new one replaces it, and comes back when the new one does not start. An update to a version whose parts differ
  no longer fails because of a name it does not know or a part that something needs now (`Release.still`). `pacman -R edit` refuses while a package such as notes needs it;
  notes, files and quest now say what they use, and `test_syspkgs.py` checks that for every package.
- The installer checks dependencies itself and did not know the parts of the system; the planner now tells it (`A84PD.PARTS`), so the table is not in memory while installing.
  Price: coreutils-extra, the largest, still installs in 8 of 8 layouts at 137,500 and 141,000, but 3 of 8 now need the automatic second try (none before). To win back.
- **`archinstall` and `pacstrap`** (`A84IN`, part of the core): menus for the host name and the packages (Minimal, Standard, Full, picked), a summary, "Install? [y/N]"; `pacstrap /mnt base gawk`
  is the same without menus. Both work out the parts to leave out (`A84YS.closed`: with what the parts and the installed packages need) and go the way of `pacman -S`. Files are kept.
  `emu/parttest.py` presses its keys from the core alone, with the real bridge code. Not there: user name, time zone, theme, and the small starter for an empty calculator.
- On the calculator (2dc6045): `pacman -R vm selftest` sent only the launcher, without the in-between one; 35 KB free after it. `pacman -Q | tail -n 3` right after a start: 37.5 s.
- docs/CATALOGUE.md and docs/BIG_PLAN.md: every box compared with what the commands do now.
- On the calculator (da0d5c1): `archinstall` opens, its pages work and leaving it changes nothing, but it took over a minute to open: five programs, one after the other. They are
  one program now (`A84IN` brings TK, PM, PD and YS, 15 KB; the four also stay as they are for the others). Not timed on the calculator yet, and no installation from the menus there yet.
- **The starter** (`tools/a84update.py --starter`, docs/UPDATES.md): the release with nearly all left out, 9 programs, about 115 KB. Prompt `root@archiso ~ #`; other commands answer
  "sort is not installed: archinstall". `emu/parttest.py` goes from an empty calculator through the menus to a Standard system with files kept, the cable pulled five times
  (139,000, 141,000 and 158,500). It carries its channel along. Changing the parts of a calculator without a backup now sends the backup too. Not tried on a calculator: it needs an empty one.
- On the calculator (eaaff27): `archinstall` opens in about 20 s (over a minute before). A real installation from its menus (Pick, without selftest): one program sent, files kept.
- Wish that came out of it: the list shows only the 14 parts of the system, not the 16 packages (snake, notes ...). They come with the system as programs, so archinstall could offer them too.
- `archinstall` has a page "Extras" with the 16 packages. What they need of the system is added to the parts; `/etc/archinstall`, a script that removes itself and installs them, is the
  first command of the new system (`A84BT.login`).
- **Deleting over USB works** (measured with own test items: a list in RAM, an archived list, an archived program): 0.2 s each, Archive space free at once, link fine. From the home
  screen. The older notes ("hangs the link") come from deletes while the Python app was open, in a loop, inside `timeout`: a USB command that is cut off leaves half an answer behind.
- `tools/a84uninstall.py`: takes Arch84 off the calculator, and only Arch84. On this one it finds 251 programs and 114 lists, 1.4 MB.
- neofetch draws the Arch logo as a picture on the color screen: 42 strips of 3 pixels, "84" in the arch (`A84GX.draw_row`). Text screens and pipes keep the letters. It cost 450 bytes of memory for good, and `quest`
  no longer installed at 137,500; drawing and giving back the request screen is now part of the network program (`A84NS.show`), so there is as much memory as before.
- The index of the local repository is a program of its own (`A84PV`): a plain `pacman -Sy` no longer loads the planner. The backup system at 156,880 without a PC failed in about half
  of the layouts, before this day's changes too; now it does not.
- OPEN: `emu/slottest.py` fails at 137,500 with `quest` (the largest package, 9.5 KB). At 138,000, 139,000 (the calculator) and 140,000 all of it passes, 12 of 12 layouts. Since the
  index making was split off (`A84PV`). Before the split 137,500 passed and 136,500 failed too, but `emu/baktest.py` failed (4 of 4 layouts; with the split it passes).
  Not to be merged into main before this is solved; the limit stays where it is.
  Later the same evening: the planner knows the names of the system's parts itself (`A84PB.own`) and never loads `A84YS` for them; it does not run out any more. What is left is
  `A84PI.install`: about 10 KB free when `quest`'s files are written. The version before the split has 800 bytes less there and fails too once a few bytes move, so its passes were luck.
  Without effect: packages in two programs, dropping the checking half of the installer before writing.
- Tried for it, with the same layouts each time: looking up the parts of the system after planning (worse, 4 of 7 fail), packages in several smaller programs (worse), reporting "out of
  memory" instead of downloading (worse), one program for the two halves in the normal build (kept), the file writer loaded before the package's text (kept: `diffutils` passes everywhere).
- How to compare memory: the emulator's addresses are shuffled by Linux at every start, so the same code passes and fails. `PYTHONHASHSEED=0 setarch -R` makes a run repeatable, and the
  length of an environment variable (48 characters more each time) chooses the layout: the same layouts for the old and the new code, several of them.
- The calculator went off at 19:32 on 2026-12-23 while it showed its home screen, 15 s after the bridge's last key press; when it was back it showed a charging battery. Probably
  empty after hours of being kept awake over a USB port; not proven.
- `cp mv rm rmdir mkdir cat nl` take their usual options (`-i -n -u -v -p -d -b -s -E`), an unknown one is an error: `mkdir -v` made a directory `-v`, `cp f nodir/` made a file.
- `tools/a84uninstall.py --delete` on the calculator, 2026-12-23 20:31: 250 programs deleted, no USB error, Archive free 1,086,992 -> 2,418,156 bytes. It found no lists (114 in the
  evening): RAM was empty after the battery had run down.
- The whole way of a new user on the calculator, 2026-12-23 20:31-20:43, build 1798075426.840a7e1 (not published): uninstalled, starter sent (9 programs), `archinstall` with Standard and
  the extra `snake`, 101 programs sent, first start, `snake` installed by the first command. 20:35:36 "y", 20:39:04 the new prompt (50 s of it the calculator defragmenting its Archive),
  20:43 snake there. Found on the way: the starter's screen was not recognised by `a84update` (fixed); a Down key right after the menu opened was missed and an Enter counted twice.
- To do: the first `pacman -Sy` takes 96 s for a list that is the same as the one of the build, then the network screen stays for more than a minute while packages are installed.
- Not saved after archinstall with extras (emulator, 140,000-141,000; not seen on the calculator): "allocating 1280 bytes" is MicroPython's table of names, 1,280 entries, 5,136 bytes in
  one piece. The largest piece was 4,928 of 45 KB free after the extras were installed, so no program loaded any more, the one that saves included. The table now grows before the first
  start does what archinstall left (`A84SH.run`). When a failure says 1280 with much free memory, it is this.
- The package index comes with the build (`index2` in the `A84K` programs): the first `pacman -S` of a new system needs no cable, and archinstall's extras no download. `-Sy` (96 s on
  the calculator, for 2 KB that were the same) then only asks whether there is a newer one.
- `emu/slottest.py` at 137,500 is luck as soon as one step has little room: the same build passed 44 of 44 times in one folder and failed 3 of 6 in others (the folder's path is in memory,
  too), and the build before it failed 10 of 44. Compare versions with 20 runs or more, or over many heap sizes, never with one.
- The table of names again: `A84NM.grow` was started after 14 loaded programs, by guess. When the table had already grown by itself, it did not notice and added 600 made-up names (5 KB,
  until the calculator leaves Python; names survive `reboot`). MicroPython numbers its names, and `id()` of one as a dictionary key is its number: so they are counted now, from the
  launcher's on, and `Kernel.grown` stays true after a reboot. Free after a reboot, worst of five sessions: 43.5 -> 49.8 KB, the same in folders of three path lengths.
- First version of that put one line with a `lambda` and a list comprehension into the launcher, to note the number of its names: 2.3 KB less at the prompt, all session long (the launcher
  is never unloaded), and the backup system ran out of memory in `pacman -Sy`. Now `A84NM` finds the number by itself: asked for the name `_seen` it gets the old one. (On the calculator 926, and 1,884 for a new
  one, 2026-12-23. The first try looked in `dir(builtins)`, which has it in the emulator but not on the calculator.) Nothing goes into the launcher that can
  be elsewhere.
- The shell could hang at the prompt for ever (cmdfuzz 6): with a user who is not root, the prompt reads the host name, which needs `A84UA`; when that did not fit, the prompt was tried
  again and again with the same full memory. It now drops the loaded commands first.
- On the calculator, 2026-12-23 23:40, build 1798086029.1fd3353: the table of names grew by itself between two commands (1,253 names, then 40 more cost 368 bytes instead of 5 KB).
- `sort`, `date`, `uniq`, `cut`, `wc`, `expr`, `seq` were compared with the GNU ones over 30,000 random cases. Left as they are: `sort -k1b` with `b` only on a key's end, `-V` with a
  leading ".", `expr` reports an error behind `|` even when the left side counts, `date -d '... 00:00 -1 day'`.
- `NAME --help` shows the man page of NAME (`A84C2.asked`, as `man` is a package that can be missing; the shell itself only got 54 characters for it: the whole test written into `A84EX` cost 6 KB in one of the five sessions).
  `tr`, `uniq` and `expr :` compared with the GNU ones: 21,600 random cases, no difference. The sessions of `heapcheck` end with `free -l`: when `A84C4` grows, they all look worse.
- The first look at the table of names came after 14 loaded programs, too late: `pacman -S` alone brings 190 names. With the larger `tr`, `uniq` and `free` the table was full at the wrong
  moment, and `exit` could not save (`slottest.saved_at_exit`, 25 heaps of 134,000-140,000 in three folders: 74 of 75 before, 63 with them, 74 with the first look after 8 programs). But
  that look costs a program load or two in sessions without pacman, too: so it is after 14 again, and `pacman` counts as 6 more.
- When tracing at the prompt: a print with a new text as a keyword makes a new name each time, and at a full table that alone looks like an endless loop.
- A prompt that never fits is now a plain `$ `, and when no line can be read either, the shell saves and leaves (it tried for ever, with the unsaved work in it).
- When memory ran out during a request, the bridge kept pressing the keys of its answer, and they landed in the command line (`fx<8 (.-09 *.cto...`). The buffers are made before the
  bridge is asked now, and after any failure the keys that still come are thrown away until a second is quiet (`A84NT.hush`).
- Python's memory is what the files in lists leave: 143,488 bytes with snake, hashsums and the package index, about 159,000 with none. The same files are in the Archive with the build
  (`A84K` programs). To try: installed files that only point there. Not worth it for `remote.db` alone (4 KB, but 5-10 s more for each pacman).
- Measured on the calculator, 2026-12-24: reading a package out of its `A84K` program takes 8.8 s and 11 KB of memory for the moment (43,920 -> 33,072 free), the same file out of lists
  1.4 s. So installed files stay in lists; pointing into the Archive would only pay for something as large as `quest` (9.5 KB, about 17 KB of RAM). Not built.
- Correction: most of the "installs that run out near the limit" and of the keys that landed in the command line were the emulator. Its picture for the bridge changed only when a key was
  asked for and never said that a frame was gone, so the bridge went on typing after a finished download, and the next command was garbled. Now a wiped screen is gone at once
  (`ti_system.wiped`). `pacman -Sy coreutils-extra`, 51 runs: always works from 138,000 bytes, never below 137,000 (the calculator has about 147,000).
  Measured again with it: moving file text away first (28 failures instead of 19) and going on with the old index when memory is short (21) do not help; neither was kept.
  The buffers before the request and `A84NT.hush` stay: a request that fails half way is real, if rare.
- `A84CD.evict`, which makes room when nothing fits any more, ran out of memory itself: `HELPERS.split(" ")` wants 256 bytes in one piece. The session ended with a traceback instead of
  the last save (keyfuzz 201 at 110,000). It cuts the names by position now: 36 fuzz runs from 106,000 to 114,000, none ends badly.
- The first repair (a second function and a try/except) cost 224 bytes for good, and that was enough to make "four in a row" (`emu/slottest.py`) fail at 139,000. Runs of it in folders with
  the same path length, 137,000 to 141,500, 76 each: main 6 fail, the version with the try/except 7 (main 2 in that sweep), the one that is in now 6, with 32 bytes less than main.
  What did not help: a second automatic retry of the line, a small reserved block for the installer, `help` in a module of its own. Near the limit look at `git diff` of the resident modules first.
- A short shell script can be the slow choice: `fortune` with `$((RANDOM ...))`, `head` and `tail` took 36.5 s on the calculator, each of them a program to find. In Python (1.2) it shares
  what `cowsay` has loaded (`cowsay` there: 12.1 s the first time, 0.9 s after that).
- `pacman -S NAME` said "is up to date" for an installed package with a newer version in the index (only `-Su` upgraded). It takes the newest now, as on Arch.
  Three pacman queries in one line took over 3 minutes on the calculator: pacman leaves memory after each command, and the next one finds its programs again.
- `pacman -S` of a small package found 10 programs, one after the other, 5-10 s each; `-R` 5. The undo log (`A84TR`) is in the installer's program and in the remover's now: 8 or 9, and 4.
  78 runs each from 137,000 to 147,000: 6 fail (11 before), none from 139,250 up. The list writer inside `A84PG` as well saved one more, but more installs needed a second try (12 instead of 5): dropped.
  On the calculator: `pacman -S fortune` 85.8 -> 73.4 s, `-R` 42.0 -> 30.0 s.
- "four in a row" at exactly 139,000 bytes, in a folder with the path length of this worktree, is a coin flip: 8 of 16 runs fail with 4fb89da, 6 of 16 with this; at 138,750, 139,250 and
  139,500 none of 96. In the worktree itself: 5 of 10 with the old table, 9 of 10 with the new one, none of 20 each at 138,750 and 139,250. When only this one fails in `run_all.py`, compare with main like that before looking for a cause.
- Timed on the calculator (eb568f6): `pacman -Sy` 57.0 s, `-Qu` 33.2 s, `-Q` 31.1 s, `free` 7.4 s: about 8-11 s for each program that has to be found and compiled. pacman always left memory
  after a command, so the next question paid for its core again. After `-Q...` `A84PX`, `A84PM` and `A84PD` stay now while more than 26 KB are free, and go as
  every other command does (`evict`). Second question: 1 program instead of 3. Below about 141,000 bytes nothing changes: they would only push other commands out.
  The code for that is in `A84PQ`, which only questions load. In `A84PX` a few more bytes were enough to make the last save fail near the limit (11 of 54 runs, 4 before).
  As it is now, 137,000 to 142,000 and 134,500 to 139,000: first install 0 of 80 fail (0 before), four in a row 4 of 52 (4), saved at exit 0 of 40 (2 of 54).
  On the calculator (d5a66b6): the second `pacman -Q` 12.0 s (31 before), `-Qu` after it 14.6 s (33), free memory afterwards 41,600. `pacman -Syu` is at its question after about 90 s; the "3 minutes" noted
  earlier was how long the script waited before it looked.
- The bridge lost an update: Arch84 had closed and said "the computer updates", and nothing came. A key press that the calculator refuses as busy (the keepalive) leaves the link out of step, and
  the next read times out some 5 s later. That was a picture of the screen in the middle of an answer, `deliver` ended with an exception, and the request already counted as seen. Now a failed picture is
  taken again (`see`), keys that time out count as lost, and there is no keepalive while an answer is on its way. Nothing was harmed: programs are only sent after that point.
- More options that Linux has: `seq -f`, `env -i` and `-u`, `alias -p` (and `'` inside an alias is written the way a shell can read it), `history -d` and `-w`, `touch -t`, `ls --color` (taken; the screen has
  no colours inside a line of output). `history -q` and the like are refused now, not read as a number. 29 new lines in `test_text_vs_real.py` compare them with the real commands. Free memory is the same.
- On the calculator: `pacman -S fortune` right after a `pacman -Q` 55 s (73 alone), `-R` 30 s, a whole `pacman -Syu` 133 s from the answer to the new prompt.
- `timeout SECONDS COMMAND` (in `A84SP`): for that long `sh.poll` is a function that also looks at the clock, so it stops where CLEAR does: loops, waiting, between commands. A single long command that
  never polls runs to its end. 13 lines compared with the real one. Not done on purpose: `chgrp` (a group is its user here).
- Safer `rm`: `rm -r` of a folder the system needs (`DEFAULT_DIRS`, $HOME) is refused, also with -f and through `/*`; `--no-preserve-root` does it. Linux protects only `/`, but there /etc belongs to root,
  and here the everyday user may delete it. What is inside them can be deleted as before. New: `rm -I`, `cp` and `mv` with `-t DIR` and `-T`.
- "Did you mean ...?" left out: it needs 300-400 bytes that always stay in memory, or 8 s to load a module after every typing mistake.
- Tab: commands also after `;` `&&` `||` `(` `$(`, after `sudo`, `time`, `timeout 5`, `xargs`, `if`, `while`, `!`, `A=1`; files after every command that has nothing better, after `<file` and `2>file`;
  `./script` and `/path` as a command, `${VAR`, programs on $PATH, package names after `pacman -S` (from the mirror's index) and `-R` `-Q` (installed), verbs and services after `systemctl`.
  All in `A84CP`, which is only loaded at the first Tab.
- `ls` shows folders in blue on the colour screen, and no name is cut at its edge any more (what I wrote above about colours was wrong: a line can have several, `CLR` in A84FS). 32 bytes more in memory.
- `PS1`: the user's own prompt with bash's escapes and colours, in `A84P1`, which is only loaded when PS1 is set. Not in `evict`'s list: it would come back at the next prompt anyway. The first version
  also changed `A84GX` and `A84UI` (the terminal cuts a long line without looking at colour marks): 448 bytes for everybody, and three memory checks failed. Now `A84P1` gives the terminal another
  `echo` instead, and `A84SH` has two lines: 80 bytes. Old and new, 92 runs each near the limit: 2 and 1 fail.
- The starter of an interrupted update (`STUB`) had a message to print. With nearly any text constant in it (12 to 96 characters tried; not at 8 and 56) 4.6 KB of the backup launcher it imports stays in
  memory; with only a comment none does. `emu/updtest.py` at nine sizes from 134,500 to 146,000: broken at 138,500 and below before, good at all nine now. The message is in the greeting of the
  backup copy (`A84NF`, when its name ends in BAK). Found because `ls` and PS1 together used up what was left at 139,000 and 143,500: each alone passed.
- 2026-12-24 06:01: during `selftest 2` (36a332e) the calculator restarted by itself, 10 s after a keep-awake press that it refused as busy, and its RAM was cleared. Cause not known: 149 presses were refused
  in the five days before, with no restart. Put back from the backup of the day before (`a84backup.py after-clear`) and the launcher.
- After a `reboot` some builds have 5 to 9 KB less than others, whatever the size of the memory: a second block of 5,152 bytes, the spare block (`Kernel.hold_spare`) of the session before, held by a stale
  pointer to the block itself. Seen with a memory map (`micropython.mem_info(1)`) from the prompt. Whether a build is hit is chance (other names before the start change it): 23 of 190 sessions on 36a332e, 30 of
  190 with `ls` and PS1. Tried without success and taken out again: taking the old shell, kernel and file tree apart at a reboot (11 of 48 bad, 7 of 48 without), not holding the block again after the last
  save (3 of 48 still have two). What works: the pointer is to the small object that has the block, and `list.clear()` gives a list's block back at once (a bytearray has nothing like it). So the
  spare block is a list now: no second block in 66 layouts, 6 of 66 before. The other 3 of 66 hold the code of one unloaded module (which one is not known; not the saving parts). On the calculator (36a332e): 38 KB free after the start, 36 KB after a `reboot`.
- Compare memory with a second `free` in the same session: it is steady at every size (the first one jitters by 150 bytes). 36a332e 97,936 bytes; with coloured `ls` 98,224; with PS1 and the list 98,304; with `help`
  moved from `A84CD` to `A84C7` 98,080. Merging `Shell.more` and `ask`, and a shorter `show`, both came out larger. `emu/pkgtest.py` at 138,744, 139,000 and 139,256, four times each: 36a332e fails 3 of 12,
  the new version 1 of 12, so its one failure in a full run there is chance.
- The other case after a `reboot` (3 of 66 layouts, 5 KB) is not an old module: it is the source text of `A84BT`, which a reboot loads again as a program of its own (block sizes 1296, 928, 624, 528, 368, 304
  match its `_T`). Tried without success and not kept: `scrub()` in `unload` (4 of 66), and calling `A84BT.login` from a helper instead of from `Shell.run` (5 of 66). Open. The full run of the commit "help is
  loaded when it is typed" has one failure because of it: middle of five sessions 49,216 bytes, limit 50,000; worst 47,648 (36a332e: 47,616). Not pushed.
- Seen, not solved: a script read the memory of the stopped emulator (`/proc/PID/mem`; it is the script's own child) and followed the pointers back from the text of `A84BT`: one slot of the C stack, always in
  the frame of a call that is alive while Arch84 waits for a key, pointed to the constants of `A84BT`. `scrub()` just before `run()` in `boot_once` looked like the answer (18 of 100 bad reboots before, 4 of
  100 with it), but on the next version it made no difference (5 of 60 without, 3 to 5 of 60 with it at four depths) and cost 70 to 464 bytes. Taken out.
- `help` is in `A84C2` now (`man` can be left out, `help` must not go with it). In `A84C7` it made that part larger, which the backup system loads for `uname`: the check of the interrupted update failed at 139,000. Now it is good from 135,000 on.
- 02fc9dc on the calculator: started 53 s after the last program was sent; 38.8 KB free, 37.4 KB after `reboot` (36a332e: 38 and 36). Coloured `ls`, `PS1`, `help cd`, `cowsay` 1.0 to 1.1 all good. On `main`.
- The restart during `selftest 2` (Dec 24, 06:01): not reproduced on the PC. 28 runs of `selftest 2` (14 heap sizes, 36a332e and 02fc9dc): all end, 5 to 8 s. Stack at its deepest (lowest word that is not
  zero in the emulator): `selftest 2` 43 KB, `selftest 3` 49, a function that calls itself 12 times 51, `ls` 32: not the stack either. Left: the bridge's key press, refused five times in a row in those ten
  minutes (every 150 s, mostly with a USB timeout after it), the last one 10 s before the restart. Not proven. For the next try: `--keepalive 0`, and a backup first.
- `selftest 2` does only 30 to 39 of its 61 cases at the calculator's memory size; the others are skipped for low memory.
- `help COMMAND` goes straight to `man` (`run_words`): two programs to load, not three (27.8 s on the calculator before).
- `unset -f NAME` did nothing, without a word. Now as in bash: `-f` a function, `-v` a variable, without them the variable or else the function.
- The full run then failed in two checks that are close to the limit (`quest` at 137,500 and 139,000). `quest` at 28 heap sizes from 137,500: 3 bad in 02fc9dc, 5 with these changes (128 bytes more in
  memory). Memory won back: `Lazy.__iter__` (not used) and `Kernel.fix_system_files` (only `fsck` called it) are gone.
- Undone: one loop for `mkdir` and `touch` (16 bytes less). Four installs in a row at 100 heap sizes (136,016 to 140,768): 8 bad in 02fc9dc, 22 with it, 10 without it. All sizes from 139,300 on are good.
- Tried, no use: `make_room` keeps only the visible lines of the terminal and copies them (16 bad of 100).
- 73f89b1 on the calculator and on `main`: `help ls` 20.4 s (`help cd` was 27.8 s in 02fc9dc), `unset -f` good, 38 KB free after the start.
- After ten commands with unsaved files the shell says "Files not saved yet: type sync" (then every ten). 144 bytes in memory.
- The full run on 4211227 had one failure: `pacman -Sy coreutils-extra` at 139,000 ran out of memory three times. It is chance, and not from the reminder: 60 sizes from 137,000, 20 bad in 73f89b1, 15 in
  4211227; at 139,000 again and again with 12 at a time, more than one try needed in 4 of 24 (73f89b1) and 8 of 48 (4211227), never more than three. The same code at the same size differs from run to run (timing).
- Tried, no use: dropping `take_lock` and `A84NT.call` before the download (17 bad of 60). `requirers` and `db_remove` cannot go: `db_write` and an upgrade need them.
- The next full run failed in "game packages" at 139,000 (snake + cmatrix out of memory). At 23 sizes and 8 times at 139,000: 2 bad of 38 in 73f89b1, 6 of 38 with the reminder. So its 144 bytes were won back:
  `Shell.startup` (only the boot calls it) is in `A84BT` now. In use 98,016 bytes (73f89b1 98,000).
- Undone: `Kernel.pend` replaced by `spin` as well (97,904 bytes). With both, `pacman -S tree` in a session with questions before it failed at 16 of 24 sizes from 142,012 to 144,956 (the calculator's), with
  either one alone at none. The full run found it. Fewer bytes are not always better: measure the tight checks at many sizes.
- The full run on fc4d095 failed in three checks (`quest`, slots, interrupted update). The reminder for unsaved files is taken out (third try); the code is that of 73f89b1 again. If it comes back, then in a part
  that is not always in memory.
- `selftest`: every case made a new system with the boot part (8 KB), and a command whose part does not fit was loaded up to 4 times in each of its cases (8 to 11 s each on the calculator). Now the first tree is
  copied, and a part that did not fit in two cases is not tried again (its cases still count as LOWMEM). Loads over all four quarters 1,374 -> 907, cases passed 92 -> 101 of 243 (four sizes from 142,500 to 145,500).
  By quarter: loads 241/230/404/499 -> 90/158/188/471, passed 26/35/19/12 -> 34/32/25/11.
- `awk` leaves 2 KB in memory after it is unloaded, once (a second and third run add nothing): most likely its names, which MicroPython keeps.
- `selftest 2` on the calculator (73f89b1, Dec 24, 09:26, no key presses): finished after 27 minutes, 41/61 passed, 19 low on memory, `startx` failed. No restart during the test. `startx`: its part (desktop) is not
  installed there; such cases are now shown as SKIP and not counted.
- After it `reboot` did not fit in memory (`A84C5`, 9.6 KB, most of it `date`), and right after the second `reboot` the calculator restarted by itself: RAM cleared. Restored from the backup of 09:17. It is the
  second restart (06:01 was the first), both with memory almost used up. `reboot` and `poweroff` are in the small `A84C2` now. Emulator, 11 sizes from 141,500 to 145,000, after `selftest 2`: `reboot` did not fit
  at 2 or more before, at 0 now; free afterwards 20-28 KB before, 27-33 KB now. Why the calculator restarts instead of giving a MemoryError is not known; the emulator does not show it.
- 4343177 on the calculator: started in 56 s, 38 KB free, `reboot`, `date`, `ntpdate` work.
- The bridge backs up the files (the lists) before each update, while Arch84 is closed: `a84backup.auto`, 7 to 8 s, `~/Arch84Backups/auto-<date>`, not when nothing changed, the last 10 stay, those made by hand are
  never removed. An update goes on when it fails. A RAM clear (two today) takes every list with it.
- `RESTOR84` (`tools/a84rescue.py`): after each backup the bridge sends the files as a program to the Archive, which a RAM clear does not touch. It writes the lists (7 characters per number, 23 KB for 44 lists),
  reads each back and writes the meta list last. Then `ARC84BAK` starts. Emulator (`emu/rescuetest.py`): all lists the same, power cut at any point leaves no half save. Limit 45 KB: 48 KB ran in 136,000 bytes, 52 KB not.
- pacman's loader (`A84PX.mod`) cleans up and loads a part once more when memory runs out: in about half of the cases there was enough (15 to 28 KB) but no 768 bytes in one piece. Installs that needed a second try,
  138,000 to 140,000 bytes, 3 packages: 12 of 51 (1 failed for good) -> 6 of 51 (0). The rest is spread over the download with 15 to 20 KB free.
- `selftest 2` on the calculator with 4343177 (10:15, no key presses): finished after 27 minutes, 34/60 passed, 26 low on memory, 0 failed (73f89b1: 27 minutes, 41/61). Copying the first system and not trying parts
  again did not make it faster there and passed fewer cases (one run each), so both are taken out; cases of parts that are not installed are still skipped. `reboot` right after it worked (this morning the calculator
  restarted there). 26 KB free after that reboot, 35 KB before the self-test: something stays, not looked into yet.
- `RESTOR84` on the calculator: the File Manager does not list archived programs, but the Python App's SHELL imports them, so `import RESTOR84` it is. It starts `ARC84BAK` itself now. As one program it left 26 KB
  in memory (a running program keeps its texts), so the files are a program of their own, `RESTOR8D`, whose lists are dropped as they are written: about 6 KB stay in the emulator.
  Tried with the live save gone (list `A84` deleted; not a real RAM clear): 11:06:29 enter, no question, backup copy at its prompt before 11:12, 31 KB free, then all 44 lists equal to the backup.
- A list transfer that the calculator refuses (INVALID_DATA_PAYLOAD) has already deleted the old list of that name: seen with a wrongly packed `A84`. `a84backup.restore` run again puts it right.
- What stays after `selftest 2` and `reboot` (12 KB on the calculator, 7 to 10 KB in the emulator; a plain `reboot`: 1 KB): the table of names of MicroPython, 14,134 -> 22,982 bytes (949 -> 1,290 names, and its
  next size). It never gets smaller while the Python App is open: only `exit` and a new start give it back. `emu` prints it with `meminfo`.
- Tried, taken out: pacman asking for the 1,300-byte answer buffer right after the network part is loaded (5 of 17 shortages near the limit are that buffer). 49 installs each at 138,060 to 139,935: 15 shortages before,
  20 with it, no install failed in either; the buffer is in the way of the programs loaded after it.
- `head`/`tail` `-q` `-v`; `grep -f FILE`, `--include=GLOB`, `--exclude=GLOB`, `--color` (matches red, only on the colour screen); `history -a`, `-r FILE`.
- dfad831 on the calculator: `grep --color`, `head -v`, `history 2` work, 41.7 KB free; the update sent 6 programs, made the backup and renewed `RESTOR8D` by itself.
- Packages `solve` (equations up to x^2 and systems, exact, with the steps), `stats` (as 1-Var Stats; `-l`: line through points) and `chem` (`element`, `molar`). Atomic weights and electronegativities: PubChem's
  periodic table (public data), the usual IUPAC value where it gives a digit less. Tests with known answers: `test_school.py`; as one package it was 12.5 KB.

### Startup files dropped what the start uses next (2026-12-24)
- With less than 26 KB free, `feed` made room before /etc/profile: neofetch and alias (part of A84B2) went, and both were loaded a
  second time as programs of their own. 3.8 KB less at the prompt. Seen in the emulator at every heap below 137,050 and at a few above.
  Now nothing is dropped while `_starting`. quest after four other packages: failed at 136,900-137,500, now installs from 136,100.
- `quest | head` in the folder ~/quest is at the limit at 139,000 (4-8 KB left while a level is read; `test` and `eval` take turns in
  memory, 13 loads). Tried and taken out: 14,000 / 11,000 / 8,000 instead of 18,000 in load_command (no load less, coreutils-extra
  failed), 16,000 for a feed inside a feed (no load less, one coreutils-extra install failed), level files of three levels (nothing better).

### CAS84 on the calculator (2026-12-24)
- `cas84/`: starter 308 bytes in RAM, program 55 KB in the Archive in 400-character pieces. About 80 s from enter to its screen (81 s measured),
  answers in 1 to 4 s. 50 KB free of 139,000 in the emulator (`emu/castest.py`).
- `ti_draw.fill_rect(x, y, w, h)` leaves out the first row and the first column: (0, 0, 320, 210) paints x 1..319, y 1..209, and a
  line of height 2 is 1 thick. `fill` in `ui.py` asks for one more at the top and left; -1 is accepted.
- The keep-awake key of the bridge (X) types x there. The bridge now looks at the corners of the screen first and presses stat for CAS84.
- x came twice when it was sent while CAS84 calculated. Probably `Calculator.keys`: it repeats a key refused with BUSY that the calculator may
  have taken. Not proven; wait for the answer before the next key.
- One clear too many closed CAS84 (80 s to start again): it asks once now, 2nd quit ends at once.
- Full gate on this version: 196 of 197. `quest > n; cd quest; pwd > here; quest | head -n 1` ran out of memory at 139,000. The shell and
  packages are those of dcd1228. Measured: 3 of 6 fail at 139,000, 0 of 10 at 138,200 to 140,224. So a full gate can fail there by chance: open.

### Network without the FIN, `uninstall`, words that stay whole (2026-12-24)
- A request that gets 19 bytes back: 8.63 s -> 3.37 s (`ping -c 10` on the calculator, before and after, each within 0.02 s). Two causes: the
  FIN and STATUS frames, and 3.6 s in which the bridge waited for a status although the next request was on the screen already.
- The four filler keys after a chunk must not follow the last one: the calculator has stopped listening, they would be typed at the prompt.
- Packages come with the system, so a better compression would hardly help: what is left are small requests. (Estimate over all 19 packages:
  LZSS 37.8 KB, LZMA 27.6 KB; not built.)
- The Python app's list opens at the program that ran last. After CAS84 an update would have started CAS84: the updater now reads the
  list and moves to ARCH84.
- `uninstall` on the calculator: 253 programs and 61 lists, 1,495 KB, gone 2 min 42 s after the confirmation. CAS84 stays.
- Lines break at spaces, in the output, on the line that is typed and in `less`. Costs 160 bytes at the prompt.
- The first version of that raised the memory an update of a core-only system needs from 138,000 to 141,000 (13 heap sizes, the same with and
  without it; dead code of the same size did no harm). Reason: lists made before a line that is kept push that line up, and the kept lines
  split the free memory. A line that fits makes nothing now.
- What failed there was compiling A84PU while archinstall was still loaded. A84YS.later starts the updater at the next prompt, from a function
  with globals of its own, when all of that has gone. 138,150 to 140,850: 10 of 10 with and without the word wrap; below 138,000 archinstall
  itself does not fit, before and after.
- After an uninstall the calculator defragments its Archive for about a minute and refuses everything: deploy.py waits and goes on.
- Full gate: 196 of 197; the last (`quest | tail`, looked for text across the old line break) passes since its check was changed.

### What fills the memory at the prompt, and shorter shared names (2026-12-24)
- Read from a dump of the emulator's heap (96 KB in use; 12 KB of that is the emulator and the launcher): bytecode 39 KB, the table of names 13.5
  (891 names), function objects and constants 9, texts 12, tables 6, the block kept for saving 5. Nothing big is left over from the start.
- `tools/names.txt`: 235 names that several programs share get two letters, the same change in all of them (`tools/bundle.py`, common). Names in
  packages, docs/APPS.md, tools, texts and Python itself stay. The list is kept so that builds agree; `python3 tools/bundle.py --names` updates it.
- Emulator, 137,000 to 143,000: 850 bytes more at the prompt at each size. Calculator, `free` after the start, one run each: 35,456 -> 36,432.
- `pacman -Qk snake` takes 48 s on the calculator, before and after. To do.
- Full gate: 197 of 197.

### The number of programs on the calculator decides how fast everything loads (2026-12-24)
- Calculator, one run each, 254 Arch84 programs (136 and 118 `*BAK`) -> 136 (the `*BAK` deleted): start 67 -> 46 s, `pacman -Q snake`
  46.7 -> 28.3 s, `import A84V1` (two programs) 35.7 -> 21.6 s. Finding a program goes through all of them, archived ones too.
- `pacman -Q` finds three programs (A84PX, A84B7, A84PQ); its own work is a small part. Nothing it looks for is missing.
- So: fewer programs, not smaller ones. The backup copies, and the single modules that are also in a bundle, are the candidates.
- The search goes by name, in alphabetical order. Eight programs, one run each: 44 ms per program before it in the alphabet (r = 0.997; order of
  sending 0.18, size 0.20). The same tiny program: `A0TST` 4.5 and 5.9 s, `A84M0T` 9.0 and 9.3, `ZZTST` 12.1 and 12.7.

### One copy of the launcher instead of a second system (2026-12-24)
- The user agreed to it. `ARC84BAK` is now the launcher itself, in the Archive; `deploy.py` and updates keep it the same as `ARCH84`.
  RAM clear: `import RESTOR84` or `import ARC84BAK` as before.
- Updates: both launchers are a stub that starts nothing until all programs are there, so a pulled cable means no Arch84 until the PC
  is back. Before, the second system started. A version that does not start is replaced by the release before it.
- `emu/baktest.py` is gone; `emu/rescuetest.py` restores and boots with only the Archive's programs, at 139,000 and 143,500.
- `emu/heapcheck.py` failed once: 41,792 bytes free after a reboot. Only with a path of 62 to 69 characters and a real build id; 40 other
  sessions each for the old and the new version: never below 44,000. Another heap size does not change that layout, a longer path does,
  so a low session is repeated with two longer paths. A planted leak of 12 KB still fails.
- Calculator: `import ARC84BAK` from the Python App's shell is at the prompt after 41 s (the second system took about 5 minutes). With the save
  gone (list `A84` deleted; not a real RAM clear) `import RESTOR84` had files and prompt back after 94 s, 30 KB free.

### One program less for every pacman command (2026-12-24)
- A84PM, A84PD and A84PX are one program, `A84PX` (12.6 KB). Calculator: `pacman -Q snake` 28.3 -> 23.4 s (one run each). Emulator, 136,500 to
  146,000: installs, removal and free memory as before.
- Why each load costs 5 to 6 s even for the first name in the alphabet: Python first looks for a folder of that name, through all programs. A
  name that does not exist takes 15.2 s, three searches. So every program less helps every load, about 40 ms.
- Known: `quest` with its output sent to a file runs out of memory now and then at 138,200 to 139,000, before and after this change
  (4 of 22 sessions each). The gate's "programs from packages" can fail because of it.
- Tried and dropped: A84BL in the second start-up program (start 41 -> 37 s). "Saved at exit" at 134,500 then ran out of memory in 6 of 10
  layouts, without it in none. A start 4 s faster is not worth a save that fails.

### The desktop: loaded once, and System as a real program (2026-12-24)
- Every program on the desktop took 10 s or more to open and 10 s to leave, System more than 25 s: each time programs were searched for again. The
  launcher was dropped after every choice, `python` dropped every loaded module (itself too) for any program above 2,000 characters, and System was
  `neofetch; free; df`, four programs. Now loop, launcher and `python` are one program, `A84A0`; the launcher stays while 24,000 bytes are free,
  `python` makes room only when the program needs it (14,000 + 4 x its size), and System is a page of the launcher.
- Early names: A84XS -> A84A0, A84PY -> A84A1, A84XD -> A84A2 (programs are searched in the order of the alphabet, 40 ms each). `AA` would have
  been a short name of the bundles: test_bundle.py finds that. The old names stay on a calculator until they are deleted by hand.
- Calculator, one run each: `startx` 20 -> 10 s, Snake as the first program 12 -> 3.7 s, Matrix after it 10.5 -> 1.7 s, back to the desktop
  10-11 -> 1.8 s, System 25+ -> 1 s.
- The clock stood still: 0 ms since the last key counted as "no timer".
- `evict` leaves a module alone that is part of a larger program: it would stay in memory and be loaded a second time.
- Gate: "programs from packages" (quest) and one install of coreutils-extra at 137,500 ran out of memory. Compared with the version before: 40 installs
  at ten sizes and 20 saves in ten layouts, no difference.

### Key presses over USB: how fast before one is lost (2026-12-24)
- 235 random keys, read by a small Python loop: 40.5 keys/s, all there and in order (three runs). A program that is busy 30, 60 or 200 ms
  between two looks gets 30.6, 15.9 and 4.9 keys/s, and still every key: the calculator answers only when the key before was taken, so the
  computer cannot be too fast. Packets of 4 or 12 keys written ahead: 41.7 and 41.9 keys/s, and one key of 470 lost.
- So a transfer needs no pauses; what limits it is how often the program looks for a key.

### Apps as packages (2026-12-24)
- New: `software` (Store), `write`, `clock`, `settings`, `convert`, `cards`, `calendar`; `chem` has `table`, the periodic table; `solve` and
  `stats` have icons, and `stats` without numbers asks for them. `files` 1.4: find, info, run with words, pick up here and put down there.
- pacman does not fit next to an app: `sh.then` is the next line the shell runs, after the program has left; the desktop adds `startx -k`.
  `startx` in ~/.ashrc uses it too: the desktop opens when the system is up (`settings` writes that line).
- System version 0.0.9: `software`, `clock`, `settings` and `calendar` need it (`sh.then`, `mono_s` under its own name).
- `evict` leaves the desktop's program alone only while the desktop runs.
- The gate found a real one: with 26 packages instead of 19 the first install without a cable ran out of memory in 7 of 20 layouts (136,600 to
  139,500), 0 of 20 before. The index was in one program with other packages and was joined into one text before it went into lists. Now it has a
  program of its own and is stored piece by piece: 0 of 20.
- `tools/mkrepo.py` deletes the package files of older versions; they were shipped with the system as well.
- Installs over the network: 42 of 50 at the first try, the same as before the desktop work.

### pacman: many packages at once, and faster planning (2026-12-24)
- Calculator: `pacman -S` of eight packages looked at the list for about 4 minutes, then "Cannot allocate memory for list" (undone). For every
  package the whole index was read and checked several times; now only the lines of the packages asked for (`remote_rows(vfs, names)`).
- All packages were unpacked before the first was installed. Now as many as fit in 9,000 characters; the prompt goes on with the others by itself
  (`sh.then`), with the memory in one piece again. An installation that ran out of memory is repeated the same way, twice at most, one package at a time.
  Emulator, eight apps in one command: before, one or two arrived; now all eight at 138,300, 138,500 and 140,000, six at 139,000, four to six of
  them at 136,500 to 138,000 (a run at 137,000 hit the time limit).
- After an update of the system, `pacman -S`, `-Ss`, `-Sl` and Store take the index that came with it (`/var/lib/pacman/sync/build`); an updated
  calculator did not know the new packages before.
- Not explained: over the network `coreutils-extra` went in at the first try in 20 of 32 runs, 27 of 32 before the desktop work. Neither the longer index
  nor the check above is the cause; free memory at the prompt is the same (80 bytes less).

### What installed apps cost on the calculator (2026-12-24)
- The emulator was too kind: files in lists share the RAM that Python gets. With eight small packages (18 files, 56 lists, no strays) the heap was 126,592
  bytes instead of 136,576, 25 KB free, largest block 9.5 KB. Installing eight more apps in one command failed there (out of memory, undone), although it
  works in the emulator at 139,000. Until this is solved a calculator holds a few of the apps, not all.
- Next: the packages of a build are programs in the Archive already (A84K*). An installed app should be read from there instead of being copied into lists.
- Works on the calculator: desktop with the new icons (9 to 11 s), Store. The first Store after a system update takes about two minutes (it loads the
  new index first).
- Only an installation is repeated after a shortage, not -Sl, -Ss, -Si.

### Installed apps stay in the Archive; pacman in two halves (2026-12-24)
- A Python program of 1,000 characters or more from a package that came with the system is installed as two lines that say
  where it is in the Archive (`A84PI.stub`, read by `A84A1.archived`); `cat` shows those two lines. An edited program is still
  replaced by an upgrade. Free at the prompt on 7.0 went from 25.5 KB with eight packages to 36.9 KB with twelve apps.
- The index that came with the system is read where it is in the Archive, never copied into lists (`A84PD.index_data`); a
  downloaded one of an older system is deleted. A plan does not even need it: file, size and dependencies of every package are
  in `A84PM.SHIPPED` (1 KB, built by `tools/bundle.py`).
- `A84PH` (`pkginst`): pacman plans, leaves the memory, and the prompt runs the installer by itself (`sh.then`), up to 9,000
  characters of packages at a time, one at a time after a shortage, three tries each. Packages from the network are downloaded
  first (network loaded), then the line runs again and installs them (installer loaded) -- the two never share memory. Not when
  something follows on the line, in a script. With the installer loaded 20.0 KB are free instead of 13.7.
- Emulator: `quest` and `coreutils-extra` (the two largest), 136,600-138,600: 10 of 10 each, before 0 of 10. `-Su` with twelve
  apps, 148,000-152,000: all; it needs a heap that size.
- What a module drops to save room (`lighten`, `A84PH.light`) must not be used by a module loaded later: three such mistakes
  today, found only by the emulator at a small heap, never by a desktop test.

### OS 7.1.0.4421: less RAM, not more (2026-12-24)
- The user flashed the calculator 7.0.0.3996 -> 7.1.0.4421 (to make the EVOKER jailbreak work; it does now). The whole USB
  toolchain, the Archive and the saved filesystem all survived. Arch84 boots on 7.1 in 44 s (45-47 on 7.0).
- **7.1 has a bigger Python library, so the heap is smaller.** With twelve apps: 124,544 total / 20,992 free, against 142,272 /
  36,864 on 7.0 -- about 16 KB less. Every earlier heap figure (the ~136 KB cliff, the fragmentation numbers) is a 7.0 number.
- Because of that, `pacman -Su` of two apps still runs out of memory on the device (the installer alone wants ~20 KB free next to
  twelve apps' lists). The two-halves work above is a real gain everywhere there is room; it does not conjure RAM the 7.1 runtime
  took. Getting RAM back is the next problem -- the native-code region the jailbreak opens is the first real lever (its EVOKER
  resident, though, costs ~41 KB and cannot be in memory beside Arch84: see the memory notes).

### The flash build saves its files (2026-12-26)
- `ti_system.store_list` and the others for MicroPython in flash, over the OS's archive routines. Same lists as with TI's Python,
  but in the Archive, so a RAM clear does not lose them. Details: `docs/NATIVE_PLAN.md`, update 9.
- `history` had been failing without a word there: its marker 8485.5 was changed by the module compiler, and the save refused it.
- `A84SW` deletes the old slot's lists where `ti_system` has `del_list`; TI's has not, and there they are still made short.

### The flash build has 72 KB free (2026-12-26)
- Code and names of all modules are used where they lie in the Archive. 72,768 bytes free at the prompt of 104,448; with TI's
  Python 20,992 of 124,544 (with twelve apps, so not quite the same test). Ten files saved in one session: 65,760 left.
- The prompt is there within 2 seconds of ENTER (44 s with TI's Python).
- Then, the same evening: 30 KB of stack instead of 6, a `time` module, no check screen before Arch84, `df` with the free Archive,
  and 2ND + CLEAR held for a second as a way out. Modules load in 0.0 s by its own count, the prompt comes 1 s after the start.
- Saves are a third faster (21.5 KB: 5.6 to 3.7 s; compressor, unpacker and checksum in C). When the Archive is nearly full the loader
  offers to free the space of old saves.
- From the list of broken things: `wc -c` counts bytes, `ls -a` has `.` and `..`, `whoami` no longer believes $USER, `/tmp` and `/run` are
  empty after a start, `cat f/`, `touch ""`, `cd a b` and `pacman -Qz` are refused, `pacman -Qs` searches. Several others were fixed long ago.
- The calculator's "weird modes" explained (NATIVE_PLAN, update 13): EVOKER's memory block moves when the number of variables changes, its
  copy of TI's texts with it. The script that opens EVOKER notices and repairs it.
- After a restart of the calculator the old date is never taken for valid any more (`date` says so); it needs `date -s` or `ntpdate`.
- More of the broken things: versions sort as with vercmp, pacman -Rc -Rdd --needed and no unknown options, `wc` columns, result numbers of
  cut tr man unalias, s/a/b/ in the editor changes the first match only (/g all). New: `apropos`, `whatis`.
- Jobs in the background (flash build): `COMMAND &`, `jobs`, `fg`, `bg`, `wait`, `kill`, `$!`; `exit` warns once. How: BIG_PLAN F11. A lesson of the tests: a
  picture that an install script had left behind looked like a crash for an hour. `shot` now deletes the old one before it takes a new one.
- Services that stay (`Type=simple`) and the first one, `autosave`: it says nothing about saves that worked, because the journal is a file as well.
- `battery`, `atd` (`at`), `notify-send`, `acpi`. The services share one job. Two traps of the emulator: the date stands still in it, and the battery's level
  changes only with the cable. Both looked like bugs of ours; the second one is the same at TI's home screen, which is how it was told apart.
- The network and pacman work in the background; `timesyncd` and `pacman-update`. Nothing of it reads keys: a job that did would eat what the user types.
- Snapshots (`snapshot`, one before each pacman). No virtual disk was needed for them: the text of files is copy on write already. A review of the plan found what the first
  tests did not: one damaged snapshot would have stopped every save. And nine emulators of earlier tests still ran, which made everything look slow: `evoemu.sh start` ends
  the one before now.
- A third part for C code (`mk_split.py`, `mk_mpimage2.py`, `port/pack.c`). It travels in a pack, because a calculator keeps its loader when it updates, and that one
  stops at an address it does not know. So Arch84 fixes the addresses in RAM that point into it itself, first thing. Its CRC32 is in the RAM image: packs are only
  compared by the names in them. Costs 192 bytes of memory. New native code goes there, unless it runs before `arch84_set_packs`.
