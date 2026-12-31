# Arch84: the big plan

Goal: the fastest, lightest and most Arch-like system that fits on a TI-84 Evo. Written 2026-12-22 from three audits, one review
that tried to knock their ideas down, and our feature talk. Boxes brought up to date 2026-12-23: a tick means done, "Partly" says what is there or missing.

How sure we are: **device** = timed on the calculator, **emulator** = seen on the PC, **estimate** = worked out, not timed.

## Where we are

**December 29, 2026: Arch84 runs natively, from the Archive (Phase 6).** On the calculator with EVOKER 2: 326,528 bytes of memory, about 280 KB free at the prompt,
254 of 254 self-tests, a save in about a second. The table is the older build in TI's Python App, and so are Phases 1 to 5: there only bugs get fixed now.

**December 30, 2026: the older build is frozen** on the branch `ti-python-app` (4159f23 of December 26 and a repair for sending over USB). Measured on emulated calculators and
with `emu/`: 70 KB free there, 52 to 61 KB with `main`; `pacman` runs out of memory from December 27 on, `exit` needs a second try to save from December 29 on. The branch has its own
check on GitHub. What `main` still does only for that build may be taken out, one piece at a time.

| | Morning of Dec 22 | Evening of Dec 22 (4ca3af4) | Dec 23 (2dc6045) | Dec 24 (eb568f6; pacman: faf3b81) |
|---|---|---|---|---|
| Launch to prompt (device) | 86 s | 54 s | about 60 s, with far more in it | not timed again |
| Largest free memory block (device) | about 3 KB | about 27 KB | not measured (35 KB free in all) | 21 KB (38-43 KB free in all) |
| `selftest 2` (device) | 50/50 | 50/50 | 53 of 57, 4 out of memory (e41965c) | not run again |
| Real coreutils commands covered | 35 of 102 | 35 of 102 | not counted again | not counted again |
| Install / remove a small package (device) | - | - | 85.8 s / 42.0 s (4fb89da) | 73.4 s / 30.0 s, 55 s right after a `pacman -Q` |

Where the 54 s went: about 24 s before any of our code runs, 21 s loading modules, about 9 s for files, startup scripts and greeting.

---

# Part A: fast, light, and safe

## Phase 1: make it safe first
- [x] **A1. Fix a real save bug.** When memory runs out while the save code loads, a half-loaded copy can stay behind, and the next
  `sync` or `exit` fails. Emulator: 4 of 24 random sessions failed at exit, 0 of 24 with the fix. In the failures looked at, the shell
  survived and a second `exit` saved. The code is older than the boot work.
- [x] **A2. Repair the emulator tests** so they test the version we ship. The current runner cannot load the bundles at all. The review
  got a MicroPython 1.13 build working, so nothing needs downloading. Two checks are red today (`archtest`, `powercut`); the
  second is probably a fault in the check.

## Phase 2: stop doing useless work
- [x] **A3. pacman and typos.** `pacman -Q` loads 5 modules each time and needs fewer; a mistyped command loads a whole module just to say
  "not found". Estimate: 4 s off most pacman commands, 7 s off repeated searches with no index, 4 s off the first typo.

## Phase 3: merge what loads together
- [x] **A4. pacman core in one file.** With A3, `pacman -Q` goes from 5 loads to 3. Estimate: 8-9 s.
- [x] **A5. Save code in one file.** Estimate: 4 s off every save. Only after A1.
- [ ] **A6. Big-file reader in the boot bundle.** Estimate: 4 s off boot once you have a package with a larger file installed.

## Phase 4: measuring session on the calculator (together)
- [x] **A7.** Time an empty program (how much of the 24 s is TI's app?), what file searches cost, a full save, and phases 1-3 for real.
- [ ] **A8. Do more files on the calculator slow everything down?** Likely but unproven. If so, packing Bal84's ~400 images is the biggest win left.
- [x] **A9. The last ~9 s of boot.** Nobody has profiled it.
- [x] **A10. Memory with real data.** Every measurement so far had an almost empty filesystem.

## Phase 5: approved
- [x] **A11. Merge the October reliability branch.** A failed package install undoes itself. Costs about 1 KB of memory.
- [x] **A12. Keep command history in its own list.** `exit` skips the full save when no file changed. Estimate: 7-10 s. New save format.

## Phase 6: Arch84 on real MicroPython in flash (added 2026-12-26)
Runs from the Archive, started by EVOKER; 326 KB of memory with EVOKER 2 (EVOKER 1.2.1: 108 KB; the numbers in F1 to F7 are from then). How: `native/mpflash/README.md`; research log: `docs/NATIVE_PLAN.md`.
- [x] **F0. Boot, colour screen and typing** (device, over USB; physical keys not tried).
- [x] **F1.** **Saving** (calculator, 2026-12-26: a file and the command history were there after a reboot, which clears RAM).
  `port/arch84_store.c` calls the calculator's own archive routines; how and why: docs/NATIVE_PLAN.md, update 9.
  Repeated saves use up the Archive until it is cleaned: F7, or the OS when a file is sent and there is no room.
- [x] **F2.** **Memory** (calculator, 2026-12-26: 72,768 bytes free at the prompt, before 9 KB; the prompt is there within 2 seconds).
  Modules run where they lie in flash, names included: `tools/mk_xip.py` and `port/pack.c`; docs/NATIVE_PLAN.md, update 10.
  Packs and interpreter now belong together: send all of them after every build (a mixed set is refused with a message).
- [x] **F3.** **Stack** (read on the calculator, 2026-12-26): 30 KB, from 0x2009A6F8 down to PSPLIM = 0x20093000, not the 6 KB assumed.
  `embed.c` reads PSPLIM at the start and gives Python all but 6 KB. Not tried there yet: scripts nested that deep.
- [x] **F4.** `time` (ticks_ms, ticks_diff, monotonic, sleep; calculator). The clock chip starts at 0 at every reboot and TI never sets it,
  so the date still comes from `date -s` or `ntpdate`. It has a day counter, so seconds since a reboot do not wrap.
- [x] **F5.** Starts at once; the check screen comes only if something is wrong, or with DEL held. `exit` goes back to EVOKER.
- [x] **F5a.** **Way out** (emulator; needs fingers on the calculator): 2ND and CLEAR held for a second leave Arch84 whatever Python is
  doing. Nothing is saved then. It cannot help when the OS itself hangs.
- [x] **F5b.** Remove the old test apps XIP2, XIPROB, FPRB2 from EVOKER. Done Dec 26 with `native/mpflash/tools/slots.py`, copies kept on the PC.
- [ ] **F6.** **Records of plain bytes** instead of lists of numbers. Measured first: it saves only about 10% of the space and perhaps
  15% of the time, so F6a and F7 went before it.
- [x] **F6a.** **Faster saves** (calculator, 2026-12-26): 21.5 KB in 3.7 s instead of 5.6. Half of the time was the compressor; it, the
  unpacker and the checksum are in C now (`port/arch84_lz.c`), with the same results byte for byte (`tools/test_lz.py`).
- [x] **F7.** **Clean the Archive** (calculator, 2026-12-26): with less than 256 KB free and enough old records the loader asks, then calls the
  OS's own collection (`native/mploader/clean.h`). It asks because a power cut meanwhile can lose nearly the whole Archive.
- [ ] **F11. Jobs that run at the same time** (the owner, 2026-12-27; "a different C process or a different MicroPython", 2026-12-29): `&`, `jobs`, `fg`, `bg`, `wait`, Ctrl-Z.
      Chosen: threads. Each job has a stack of its own in one MicroPython, and C switches between them every few milliseconds (as Linux does on one core), so
      even an endless loop does not stop the prompt. Not chosen: a second MicroPython. It keeps one job's lack of memory away from the others, but cuts the
      memory in two and makes sharing files hard; perhaps later, for big programs.
      First an experiment in the emulator: a counter runs while one types. Needs: a third code part (the first two are nearly full), locks (two jobs must not
      save at once), and a shell object for each job (folder, variables, output). Long work in C (a password's hash) still stops everything for a moment.
      Memory was the worry (a guess of 8 KB for a stack, of 75 KB free); with EVOKER 2 about 280 KB are free. EVOKER 1.2.1: few jobs or none.
      If it gets tight: packages compiled on the PC and run in place from the Archive (first: every app gains), and one shared stack of which only the used part
      is copied away at a switch (as greenlet does). Always there, so `archinstall` does not ask about it
      **The experiment works** (2026-12-29, emulated calculators with either EVOKER; `native/mpflash/port/arch84_job.c`): `time.job(f)` runs a Python function
      beside the prompt. A counter ran on while commands were typed; the memory was collected 45 times by each side with no value damaged; endless recursion and an
      error in the job end only the job; 2ND + CLEAR gets out. No third code part was needed: not MicroPython's thread module but 5 words of state and one
      swap of stacks, and the zeros of .bss left the file (1 KB). The job's stack is 16 KB of Python's memory, of which a simple loop used 416 bytes.
      Not on the real calculator yet.
      **`&`, `jobs`, `fg`, `bg`, `wait` and `kill` work** (2026-12-29, emulated calculators with either EVOKER; `A84PJ.py`, `test_jobs.py`). Up to 4 jobs, each with
      20 KB of stack and a shell of its own (folder, variables, output, which waits for `fg`). No locks: a program in RAM can lose its turn at any time, Arch84's
      own modules (they run from the Archive) only where they wait and between commands, rounds of a loop, lines of awk and files of find, so no save or drawing is cut in two. 60 of 60 rounds of the storage checks were right
      beside two endless programs. The price: while Arch84 itself saves or copies, the others stand still. With EVOKER 1 memory is tight: `&` can say
      "out of memory" after heavy use. The bar at the top says how many run (2026-12-30). Ctrl-Z is 2ND + MODE, then
      ENTER (2026-12-30): the program stands still behind a new prompt, `jobs` lists it as `[p1] Stopped` and `fg` goes back to it. Only where a program waits (for a key,
      in `sleep`), not in the middle of a loop that never does; and `bg` cannot let it go on behind. Not yet: pipes whose sides run at the same time
      Then services that stay running (`Type=simple`; `systemctl stop`, `restart` and `status` of a live one, `Restart=on-failure`), and apps that pause when left
      The first services (the owner, 2026-12-29), each switched on and off with `systemctl enable` and `disable`, their messages in `journalctl`:
      `pacman-update` (looks for updates, downloads and checks them; the restart that starts the new version stays the user's choice; never while the
      Archive needs a cleaning or the battery is low), `timesyncd` (the clock, whenever the PC is there), `autosave`, `battery` (warns, saves when nearly empty),
      `alarms` (timers and reminders). **Done (2026-12-29, emulated calculators):** `Type=simple` (a service that stays, as a job) and `autosave`
      (`sudo systemctl enable --now autosave`): two minutes after a change, in a pause of 5 s between keys. Off unless switched on: each save takes room in the
      Archive until the next cleaning, and with a job the processor wakes every 4 ms while it waits (what that costs the battery has to be measured on the real
      one). Not for EVOKER 1: it leaves only some 20 KB of memory free, too little for the self-test. `Restart=on-failure` and `always` with `RestartSec=` (2026-12-30; five starts
      within 10 s are given up, as in systemd).
      **Done (2026-12-29, emulated calculators):** `battery` and `atd`; the services that come with Arch84 share one job (`A84D1.serve`: a step of each every
      second). `at TIME COMMAND`, `atq`, `atrm`; `notify-send` writes in the bar at the top at once and before the next prompt; `acpi`. The battery's level is read
      from where the OS keeps it (`arch84_gfx.c` `t_bar`), so it is as new as TI's own battery icon. In the emulator that follows only when the cable goes in or out, at
      TI's home screen as well; whether it goes down by itself on a real calculator that runs on its battery is not checked yet. The emulator's date
      stands still (its clock chip has no seconds at 0x40102000).
      **Done (2026-12-29, emulated calculators):** the network and pacman in a job, `timesyncd` (every 6 hours) and `pacman-update` (every 12; after a quarter of an
      hour when it did not work or the battery is low). The time is that of the PC (`time.localtime` in the bridge), not of a server. A job draws its request with `ti_system.bar(bytes)`, only where the strip is empty (never over a game, nor the
      desktop: it tries later), and whoever asks for keys takes the messages: the C key reader swallows their key and gives the job its turn. One request and one
      pacman at a time (`A84CD.BUSY`). A whole Arch84 came in a minute while the prompt was used. The two code parts had 8 bytes each left; since then there is a third (`tools/mk_split.py`), with 47 KB free
- [x] **F11a. Timers** (2026-12-30, emulated calculators; `A84TM.py`): `NAME.timer` beside `NAME.service`, `systemctl list-timers`. `OnCalendar=` (daily, `Mon..Fri 07:30`,
      `*-*-01`, `*:0/15`), `OnBootSec=`, `OnUnitActiveSec=`, `Persistent=true` (a time missed while Arch84 was closed is made up for once), `Unit=`. A step a second in the job the
      services share; what a timer starts gets a job of its own. Saving, the clock and updates are services already (F11). Nothing runs while Arch84 is closed.
      The packs hold 64,800 bytes instead of 64,000 since then: what stores and updates them always took 65,000
- [x] **F11b. Good random numbers** (before F12 and F13): `/dev/urandom`, `/dev/random`, `uuidgen`, `pwgen` (2026-12-29), from the chip's own generator.
      It is on the secure side of the chip, where an app must not reach. `time.urandom(n)` calls the OS's own function for it (0x162884 in OS 7.1.0.4421,
      psa_generate_random). The emulator's generator gives the same numbers after each start, so real ones were looked at on the calculator (2026-12-29): each row is different.
- [x] **F12. Passwords** (the owner, 2026-12-27): `passwd`, a login, `su` and `sudo` that ask (`A84LO.py`, 2026-12-29); none set = in at once, as before.
      /etc/shadow has PBKDF2-HMAC-SHA256 with a random salt. `time.kdf` does it in C with the chip's SHA-256 (psa_hash_compute, function 0x300 of the OS's
      service 0x40000100); `passwd` measures how many rounds take a third of a second. Once somebody has a password, accounts without one are locked for `su`.
      `archinstall` asks for one. Forgotten: `native/mpflash/tools/forgot_password.py --store` on the PC leaves a mark in the Archive, and at the next start
      the password is gone. (Not by the starter: next to a newer version the loader does not start it.) On the calculator (2026-12-29) 20,000 rounds take 5.6 s, with
      the right result. Not tried there: setting a password.
      It protects Arch84, not the calculator: the files are readable from outside until F13.
- [ ] **F13. Encrypted files** (the owner, 2026-12-27; after F12): `cryptsetup encrypt|decrypt|passwd|status`, written 2026-12-30 (`A84QD.py`, `native/mpflash/port/arch84_crypt.c`,
      `arch84_store.c`). It fits in the seven packs.
      - Each list is encrypted by C: ChaCha20, a fresh nonce in each record, HMAC-SHA256; under other letters than the clear ones, so that an older Arch84 leaves them alone.
      - Its own passphrase, asked before anything is read. It opens the random key in the list `A84K`; `passwd` changes only that. Forgotten = all files lost.
      - `archinstall` offers it (the first start asks). `tools/a84backup.py` copies the encrypted records, restores into flash and opens a backup with the passphrase.
      - The loader erases readable copies from before; it starts by itself with 60% in the battery (20% on the cable), as for a nearly full Archive.
      - Tried on emulated calculators, 2026-12-30: installation, encrypting, an update, a power cut in the middle, the backup over USB; contents that could be found in the flash
        before were gone after the erasing.
      - Not done: a real calculator and its speed. Not into a stable release before the real one has run 1798656392.d973673.
- [ ] **F8.** Physical keys on the calculator (all tests typed over USB).
- [x] **F9.** **Wrong date after a reboot**: a mark in the clock chip's alarm registers is gone after a reboot (Dec 26, NATIVE_PLAN update 13).
- [ ] **F10.** A full send takes 400 KB of the Archive, as every build changes all packs. Packs that did not change could stay.

---

# Part B: features

**The full list of 335 ideas, 35 broken things and 11 calculator tests is in `docs/CATALOGUE.md`; its build order replaces the item lists
below where they differ.** The big order is unchanged (decided 2026-12-22): backups, 1 shell language, 2 program packages and
`pacman -Syu`, 3 everyday commands, 4 services and users, 5 desktop. Moved earlier by the review (proposed, not yet confirmed by the user):
- next to backups: the small dangerous bugs, keys for ! # % @ and backtick, one calculator test session, the new save format on paper
- into the shell step: cancelling a running command (before loops), `less`, history search, one shared option reader
- into everyday commands: the app toolkit, then `files`, `calc` and `notes`, instead of waiting for the desktop

Rule: anything not needed all the time is a **pacman package**. No boot time and no memory until it is installed and used.

## B0. Updates like Arch, and packages that can hold real programs
Two facts shape this. Packages today can only hold **shell scripts and text**: Arch84 has no way to run Python that comes out of
a package. And Python on the calculator cannot write programs; only a USB transfer can, and that closes Arch84.
- [ ] **Program packages.** A package may carry calculator modules. pacman records them, the PC bridge installs them over USB.
  Test first (phase 4): does `exec()` work on the calculator? If so, small programs could live inside normal packages instead.
  **Partly:** Python programs live inside normal packages and run with `python` (snake, calc, files ...). Real calculator modules in packages: no.
- [ ] **Repositories on GitHub**: `core` (the system), `extra` (our packages), `aur` (homemade), each with versions, sizes and checksums.
  **Partly:** one repository; versions, sizes and checksums are there.
- [x] **`pacman -Syu`** updates the system and packages: show the list, ask, save, close Arch84, the PC sends only what changed
  (the whole system takes about 12 s), start again. Never interrupts before the save is confirmed.
- [x] **Way back**: the PC keeps the previous version; `pacman -U` or one PC command returns to it.
- [ ] **Two channels**: `testing` (what `main` builds) and `stable` (tried on the calculator).
  **Partly:** both work in flash; `tools/release_check.py` tests a build on emulated calculators, puts it in `testing`, and with `--stable` in `stable`.
- [x] **EVOKER 2 (rEVOluTIon v2.0.0 and later, 2026-12-27)**: found by Claude Duet: it changed the app format, so the loader
  had to be ported. **On the owner's calculator since 2026-12-29**, with its nine games; our app is ARCH84 there, with an icon (the file is still `MPLOADER`).
  - Read (2026-12-29, v2.2.1): the functions we call kept their places. An app runs from the Archive and gets ALL the free RAM: about
    400 KB on OS 7.1 without a back buffer (we have 104 KB now). `loader.c` is written for both versions (`native/build2.sh` for 2.x).
  - A collection would move the running loader. EVOKER 2 collects itself after an app has ended when a file did not fit: the loader asks for that and ends. Tried in the emulator on 2026-12-29: 1.7 MB freed, all 55 records in use the same as before, a file and a new save are there. EVOKER's list comes afterwards, not Arch84.
  - Tried in the emulator (2026-12-29, 2.2.1): Arch84 starts, 363,648 bytes of memory with 332,032 free (EVOKER 1.2.1: 108,224 and 76,560), self-test
    253/253, a file is there after `reboot`, cleaning the Archive gives 2.58 MB free (Arch84 has to be started again after it). The same build
    on EVOKER 1.2.1: self-test 253/253. To do it again: `evoemu.sh DIR install2 fresh.flash`.
  - Done (2026-12-29): the installer asks for files by name and never for the directory; GitHub installs it twice and runs the self-test
    (`evoemu.sh DIR install2`, `.github/workflows/emulator.yml`). A third job tries the change from EVOKER 1.2.1 on a calculator with files.
    It works, and `pacman -Syu` on EVOKER 2 went from 0e421e5 to b76a89d with the file kept (one run on the PC). `mploader.ev2i` built from the new `loader.c` is the same file.
  - `native/mpflash/tools/install_evoker2.py` is for both calculators: looks only, or `--install` (saves all EVOKER apps first, reads back what it sent).
  - Not tried on the real calculator: cleaning the Archive, long sessions, whether the picture flickers without a back buffer (that one takes about 150 KB).
- [ ] **Releases that make themselves** (the owner's wish, 2026-12-27: Claude Duet does small fixes and they reach everyone without us).
  A merge to `main` -> GitHub Actions builds, runs `tools/release_check.py`, signs, publishes to `testing`; after some days there, the same build to `stable`.
  - **Decided by the owner, 2026-12-29:** to `testing` fully automatic, without an approval. To `stable` when the owner or Claude has reviewed the testing build.
    So `testing` has a folder (`pkgs-testing`) and a signing key of its own; the bridge refuses that key for the index of stable and for every version named
    there. What stops an automatic release: a test is gone, or the keys or the check itself changed. The owner turns it on with `tools/setup_releases.sh`.
  - First find out whether the build and the emulator work on GitHub's machines. TI's OS file comes from TI each time, never into the repo.
  - Done (2026-12-27): `native/mpflash/tools/setup_build.sh` sets up all that the build needs on a clean machine; commit fe22e47 built that way is the
    released 0.0.9, byte for byte.
  - Step 1 (2026-12-29): `.github/workflows/build.yml` builds on GitHub, and makes the published stable version again to compare it.
  - Step 2: the emulator there. TI's OS is fetched from TI in each run and never put in a cache or an artifact: those of a public repository can be
    downloaded by others. The calculators `release_check.py` starts from (`~/ti84evo-emu-src/stable`) have the OS in them, so they are made anew too.
    Works (2026-12-29): `.github/workflows/emulator.yml`, 8 minutes: fresh install and the whole self-test. The update from the stable version is not there yet:
    it needs the new version in `testing` first, as in `release_check.py`.
  - Step 3 is written and off (`.github/workflows/release.yml`, `tools/release_gate.py`). Signing there was never tried.
  - Step 3: signing, in a job of its own that gets only the finished parts and runs no code of the build: it checks that the tests passed for just these
    SHA-256 sums, signs, and pushes to the web site's repository. It needs two secrets that only the owner can put in: the key, and access to that repository.
  - The signing key is a secret of a protected environment: no agent sees it. Changes to `.github/`, `tools/`, `native/`, saving, starting and
    updating are never merged by an agent alone: who can change the checks can get around them.
  - An off switch for the owner. Duet may merge small fixes itself after about 10 good pull requests; until then we merge them.
- [x] **Signed releases**, because an update is code that runs. Checked on the PC before sending.
- [ ] Program packages add files, and files may slow every load (A8), so measure before splitting into many small ones.

## B1. Don't lose anything
- [ ] `backup` / `restore`: the whole filesystem to and from the PC, with a tested restore
  **Partly:** `tools/a84backup.py` does both from the PC; not from the calculator. Since Dec 24 the bridge also makes a backup before each update, and `import RESTOR84` restores that one without the PC.
- [ ] After a RAM clear without the PC: Python cannot read lists in the Archive (it stops with ERROR: ARCHIVED). To try: the PC stores a
  backup as program files there, which Arch84 can load
- [x] The `*BAK` copies: only `ARC84BAK`, a copy of the launcher, sent with each deploy (2026-12-24); `emu/rescuetest.py` boots it

## B2. Everyday Arch commands (each checked against the real command on your PC)
- [ ] `coreutils-extra`: sleep yes tac shuf paste join comm split sum cksum md5sum sha256sum base64 stat factor realpath fold fmt expand
  nproc id who users numfmt truncate mktemp tsort od
  **Partly:** 15 of them, plus hashsums, sleep, yes, id, who, stat; missing: sum numfmt fmt od users.
- [x] `diffutils`: diff cmp
- [ ] `findutils`: xargs, more of `find`
  **Partly:** xargs and most of find; missing -print0.
- [x] `gawk`: a useful part of awk
- [x] `less`: scroll and search
- [x] `bc`: calculator language
- [ ] `util-linux-extra`: cal hexdump column look more whereis rev-style tools
  **Partly:** cal hexdump column look; missing whereis.
- [ ] `procps`: top watch ps
- [ ] `tree`, `file`, `tar`, `gzip` (the last two need a size check first)
  **Partly:** tree.
- [ ] More options for the commands that already exist, by the same comparison

Not possible: real Arch packages. They are compiled for PC processors and need the Linux kernel. Skipped: disk, partition and CPU tools.

## B2b. The wider package list
- [ ] Built in: shell language, systemctl, journalctl, sudo, chmod, less, backup, `pacman -Syu`
  **Partly:** all of it but `backup`.
- [ ] `extra`: vim (small), tmux, htop, git, jq, fzf, ranger, prompt styles
  **Partly:** git, fzf, htop, prompt styles; `files` is much like ranger.
- [x] `python`: a prompt inside Arch84, if the calculator allows it
- [ ] Fun: cmatrix figlet lolcat sl pipes
  **Partly:** cmatrix.
- [ ] Arch touches: yay, pacman.conf, /etc/motd, `archinstall` (see B5b)
  **Partly:** pacman.conf (channel only) and `archinstall`.

## B3. Good in class, unplugged
- [x] `files`: file manager on the arrow keys
- [x] `calc`: variables, fractions, history
- [x] `units`, `const` (2026-12-30), `notes`
- [x] `todo` (in the package `notes`), `homework`, `timetable`, `grade` (package `school`, 2026-12-30)
- [x] `solve`, `stats`, `chem`
- [x] CAS84: algebra as a program of its own, without Arch84 (`cas84/`)
- [x] `cas`: CAS84 inside Arch84 (native; an optional part of the system)
  **Partly:** notes and todo.

## B4. Look what my calculator can do
- [x] `plot`: functions and data files (package `plot`, 2026-12-30)
- [x] Themes (`theme`) and prompt styles (`PS1`)
- [ ] Screensavers, `draw`
- [x] Original small games: snake, mines, bricks
- [ ] Shell tabs (riskiest for memory)

## B5. A real system
- [x] Shell gaps found by trying them (2026-12-22): `*.txt`, `$(...)`, `$((2+3))`, `X=5`, `read`, `source`, `2>`, `<<`, `>` without a space,
  `{a,b}`, `&`; also no `ln`, `chmod` or `su`, and `ls -l` shows no date or owner
- [x] Shell language: if, for, while, case, functions, `$(...)`
- [x] `systemctl` (things that run at boot) and `journalctl`
- [x] Users and permissions: chmod chown su sudo (mostly for the feel)
- [ ] Your own AUR, built with `makepkg`
  **Partly:** `makepkg` builds packages; there is no AUR.
- [x] Mini `git` (2026-12-30, package `git`): init add commit status log show diff branch switch checkout restore reset rm merge (forward only) config. The same ids as the real
  git (`test_git.py` runs both). The same day, the owner's wish: a real merge, rebase, stash, tag, blame ..., and `clone`, `fetch`, `pull`, `push`, `login` with GitHub (NETWORK.md, git)
- [ ] TLS on the calculator, so that the computer on the cable never sees the key of git (with a network of its own)

## B5a. Arch84 as packages (the owner's wish, 2026-12-23: "almost everything is a package"), before `archinstall`
- [x] The table `A84YS.py`: 15 packages (`arch84` is the core; `gawk`, `grep`, `sed`, `less`, `man-db`, `edit`, `desktop`, ...), what each needs;
      `pacman -Q -Qi -Ql -Qo -Si -Ss -F` know them, `-Qm` lists only what was added. `test_syspkgs.py` checks that nothing uses a part it does not depend on
- [x] A part can be left out: the launcher says which ones are missing (sent last, so it is always true), a command of one says
      "awk is not installed: pacman -S gawk" at once (looking for a missing program takes 21-33 s)
- [x] `pacman -S gawk` / `-R gawk`: the computer sends the whole build with the new choice; updates never bring back what was left out
- [x] `arch84` can never be removed, and is enough to start and save (`emu/parttest.py`): 407 KB of 546 KB
- [x] The core alone updates itself, adds a part and takes it away again (`emu/parttest.py`, with the real bridge code)
- [ ] The same on the calculator, from the core alone (removing and adding single parts there works, 2026-12-23)
Limits: all parts are always of the same build (names are shortened across all of them), so `pacman -Syu` updates them together and sends only the
files that changed. Removing one does not free its Archive space: Python cannot delete programs.

## B5b. `archinstall` (the owner's idea, 2026-12-23): next after the packages that come with the system
What one downloads and sends first is a very small Arch84, like the Arch USB stick; the rest is installed from inside it.
- [x] A starter: programs of the same release (names are shortened across all of them) and a launcher that says so, with a bare
      `root@archiso ~ #` prompt that knows only `archinstall`, `pacstrap`, `help`, `exit`. First `archinstall` from the core alone, then this smaller one
- [x] `archinstall` and `pacstrap` only choose the parts and use the way of `pacman -S` (`A84PU.follow`); the answers go into the files before it saves
- [ ] `archinstall` asks: host name, user name, time zone, theme, packages (Minimal: the core; Standard: also edit less man-db grep sed findutils curl; Full: everything; or pick), then shows it all once more
  **Partly:** host name and packages, then the summary. User name, time zone and theme: Arch84 has no way to set them yet (a second user switches on permissions).
- [x] `pacstrap`: the answers are saved, the PC sends the chosen system as files (the way of `pacman -Syu`: signed release, the real launcher
      last, continues after a pulled cable), and Arch84 starts into the finished system with the answers applied
- [x] `archinstall` also offers the 16 extra packages (snake, notes, files ...), on a page of their own
- [x] Tried on the calculator (2026-12-23): uninstaller, starter, `archinstall` Standard with snake: about 3.5 minutes from "y" to the first start
- [x] The package index comes with the build: `pacman -S` of the 16 packages works on a system that was never plugged in (on the calculator, no request sent)
- [ ] Parts that were not chosen never go on the calculator (fewer programs, and each one seems to slow every import); `pacman -S` adds them later
  **Partly:** updates never send them; programs that are there already stay until the owner deletes them.
- [x] An Arch84 that is already there is found and kept: never set up over existing files without asking
Limits: Python on the calculator cannot write programs, so this step needs the cable and the PC bridge.

**Arch84 in flash (2026-12-27), done and tried on the calculator:** a live system of its own (5 parts, 292 KB; `root@archiso`), in it `archinstall` (host name, user
name, time zone, theme, desktop or shell, extras) or by hand `pacstrap /mnt base`, `genfstab`, `arch-chroot`, `timedatectl`. About a minute from "y" to the new
system. All parts of the system came together there until the optional ones (`cas`, `man-db`, `selftest`; see "A small core").
- [ ] Still not asked: language, keyboard, more users, the mirror

## B6. Extras when plugged in
- [ ] `push` / `pull` files
- [ ] **A network of its own** (the owner's idea, 2026-12-27): **the plan is NETWORK_PLAN.md (2026-12-30): the calculator does TCP/IP itself, with the firewall on it.** Before that: the PC is its router. The calculator gets an address (10.84.0.2, `ip addr`) and opens
      connections by host and port (`nc`, sockets for Python, later ssh); the PC does TCP, as a round trip takes 0.5-0.9 s and the interpreter's two
      code parts are full (about 1,200 bytes left). Today only listed hosts are allowed: anything more is a switch on the PC, off at first.
      `archinstall` gets a page Network: the calculator's side on or off, address (automatic or typed); the PC's switch stays on the PC
- [ ] `ask`: a question to Claude over the bridge (uses your account, so set up together)

## B7. Later
- [x] `cards`: flashcards (package). A deck is a text file in `~/cards`; from the PC it comes like any file

## B8. Desktop
- [x] `startx`: a simple desktop as a package: launcher, file manager, settings, terminal, small apps. Loaded only when started, and
  leaving it gives the memory back

## B9. Doom port (its own project, after the shell and updates)
Written before the native build, which does run compiled programs: a port of the real engine was not looked at again, and EVOKER 2 offers a full Doom
of its own. This is a port rewritten in Python that uses Doom's real
map, monsters and weapons. Sizes and speeds below are guesses until the PC test.
- [x] Result: just possible, 2-3 frames a second, see games/doom84/README.md. **PC test first**: a converter for the shareware file plus a walkable E1M1 that counts drawing steps per frame. Under about
  2 frames a second (at 5-7 ms per draw): cut more or stop. Getting the shareware file is a download, so ask the user first
- [ ] Cut: sound, music, multiplayer, demos, menus, all levels but E1M1, wall and floor textures (one color per wall, darker with distance)
- [ ] Keep small: 2-3 monsters with few poses, pre-shrunk on the PC to near, middle and far; pistol and shotgun
- [ ] Use Doom's own map tree to skip hidden walls; about 40 columns; redraw only what changed
- [ ] Runs outside Arch84 for the memory. Needs the calculator tests of held keys and drawing calls
- [ ] GitHub gets only our code and the converter, never Doom's data: each person uses their own copy

## B10. New ideas for the native build (2026-12-29; the owner wants all of them)
- [x] **Which Linux packages could Arch84 have?** (done: the section of that name in CATALOGUE.md) (the owner, 2026-12-29) An audit of the popular Arch packages, and of what the owner uses on their PC (that list
      stays private, only the result comes here): works / a small version / not possible. After the first services; it decides which packages come next.

Nothing here is built or measured yet. Order: F11 (jobs) first, then from the top.
- [x] **Time travel for files** (2026-12-29): `snapshot create | list | diff | show | restore | delete` (`A84D2`), like Btrfs snapshots with Snapper on CachyOS. pacman makes
  one before each change and keeps the last five of those. RELIABILITY.md, "Snapshots". No `undo` of its own: `snapshot restore N FILE` does it
- [x] **A filesystem and partitions of our own** (the owner's idea, 2026-12-29). **Decided: no virtual disk.** The reason for one was copy on write, and Arch84 has it: the text
  of a larger file lies in Archive records that never change (a change writes new ones), and the tree is written anew by each save. So a snapshot is a copy of the tree
  (some KB) and a promise not to use its records again. A virtual disk in large records would be a second layer on top: each small change would write a whole block, and
  a cleaning would have to move up to 65 KB at once. What stays from the idea: `lsblk` and the partition page of `archinstall` for the look, and one encrypted folder (F13)
- [ ] **A browser with pictures: package `caracal`** (the owner, 2026-12-30, "some time when you are free"; after the network of its own). `lynx` stays as the fast one. In this order: pictures (PNG with `inflate`, JPEG
  needs new C code), HTML with the important CSS (colors, sizes, bold, boxes, centering, simple columns), tabs, bookmarks, history, find, zoom, downloads, dark mode, and last a small
  JavaScript for simple pages. Large sites that are programs stay impossible: their scripts alone are larger than the memory
- [ ] **Files that can be downloaded again** (the owner, 2026-12-30; later): measure what fills the Archive in everyday use (TI's own things, Arch84's packs, packages,
  the user's files, what a cleaning frees). Then: when it gets full, packages that are not used may go and come back from the update site at their next use; the user's own files never.
  Only inside the Archive: elsewhere in the flash the danger is not a lost file but a damaged OS, so being able to download it again does not help.
- [ ] **Run other EVOKER programs** from the prompt and come back to it (the owner's idea). Not tried. As `run_image` in EVOKER 2's `sdk/app_loader.c`:
  their data, heap and stack from Arch84's own memory, the code stays in the Archive. Save first: a crash takes Arch84 along. Open: programs that draw straight
  to the screen, ones that need more than one free piece of memory, jobs meanwhile, EVOKER 1's format
- [x] **Other programs of EVOKER 2** from the shell: `evoker` lists them, `evoker NAME` or the bare name (`2048`) runs one and comes back
  (2026-12-29, `A84E1`, `native/mpflash/port/arch84_evapp.c`; emulated calculators). Memory comes from Python's heap, about 300 KB at most; a larger
  one gets all of it after Arch84 has ended (DOOM below). A program that crashes takes Arch84 along, so everything is saved first. EVOKER 1 has another format: not there
- [x] **App switcher** (2026-12-29, `A84E2`, `native/mpflash/port/arch84_front.c`; emulated calculators): 2ND, then MODE shows the open prompts, jobs and
  services as cards. Each prompt has its own folder, variables and screen; the program in a prompt that is not shown stands still. Also `openvt`, `chvt N`.
  A new prompt takes about 50 KB (EVOKER 1: 30 KB). Left: `tmux` panes, programs of EVOKER as cards
- [x] **Blank flash outside the Archive** (Eli's question, studied 2026-12-29, only by reading). **Decided: we do not use it.** Blank in all emulated chips:
  0x18C000 to 0x380000 (2 MB) and 0x675000 to 0xD00000 (5.5 MB). The first is where an update of the OS is put (1 MB from 0x280000). In the second TI keeps
  a place at 0xCF0000 that a restart reads and erases; the rest has no known use, but that is no proof, and only 0x675000 to 0x6FF000 was seen blank on the
  real calculator. A mistake there could cost the calculator its OS. More room comes from smaller data instead
- [x] **DOOM from the shell** (Eli's idea, 2026-12-29; emulated EVOKER 2): `doom`. `native/doom/README.md`: levels 1 to 3 in 1.44 MB, smaller tables,
  and Arch84 lends it all of Python's memory, then starts again. Left: more levels (textures take the most room), the real calculator
- [ ] **3D engine in C**: first ray casting (walls, as in Wolfenstein 3D), then real triangles with a depth buffer if it is fast enough. One module for games, the desktop
  and a 3D graph of z = f(x, y) that turns with the arrow keys. Measure first: how many pixels a second reach the screen. Open since DOOM runs (2026-12-29): the owner
  is not sure that an engine of our own is still needed. Claude's suggestion: levels for DOOM's engine for games, here only fast lines and triangles for Python programs
  Measured 2026-12-29 on an emulated calculator (it does not count the waiting for the Archive), called from Python: 20 whole screens filled 47 ms, 1,000 lines 60 ms,
  5,000 dots 42 ms, 840 short lines of a net 22 ms; but turning its 441 points in Python 157 ms. So drawing is fast enough, the numbers are not. First step: one C function
  that turns a net of heights and draws it from back to front (what is behind is painted over, no depth buffer), and a command `plot3d` on it.
  Done 2026-12-29: `ti_graphics.net` (`arch84_net.c`) and `plot3d` (`A84QB.py`), 32 to 36 ms a picture on the emulator. The picture memory is the screen itself, so it is painted
  in strips out of sight. Open: free triangles for other shapes, and whether games need more than DOOM's engine
- [x] **CAS inside Arch84** (`cas`). Measured 2026-12-29 on an emulated calculator with EVOKER 1: CAS84's algebra (`cas84/core.py`) as one of our modules, read in place
  from the Archive, answers in 0.03 to 0.6 s (x^2-9: 30 ms, sin(x)=1/2: 592 ms; the emulator does not count the waiting for the Archive, so the real one is slower).
  35 KB of the Archive. No single slow part, so it stays Python; C only if the real calculator is too slow. Done: `A84ZA.py`, a prompt with `ans` and steps.
  Not compared: Eigenmath
- [x] **Smart notes** (2026-12-29): `edit NAME.calc` or `edit -c FILE`: `x = 5`, `area = x^2`, `area/3 =` get their answers beside them while typing (`A84QA.py`), `cas -n FILE` prints them.
  Not in it: equations, `d()` and `int()`, powers above 60 (interest over 100 months)
- [x] **More room for modules** (2026-12-30): packs 9 and 10 (`MPIY`, `MPIZ`), found by the interpreter, no new loader: 128 KB more. To be used only after a release with
  8 packs has been stable and installed (`docs/UPDATES.md`). Emulators and the C compiler should rather be programs of their own, like DOOM: every pack takes its 64 KB twice in an update
- [x] **CHIP-8** (2026-12-30): `chip8 GAME` (`A84QC.py`, the machine in C: `arch84_chip8.c`), our own game `bricks` as a package, an assembler for the PC (`tools/c8asm.py`).
  Inside Arch84 and not a program of its own, so that games are files and packages, and EVOKER 1 has it too. 0.05 ms of the 16.7 ms of a frame on the emulator.
  Not in it: the 128 x 64 dots of SUPER-CHIP, sound (a line shows it)
- [x] **Game Boy** (2026-12-30, `native/gameboy`, tried on an emulated calculator with programs of our own): a program of its own, like DOOM; only free homebrew games, never copyrighted ones. Speed test done (2026-12-30): a core of our own (`native/gameboy`, 22 KB,
  no sound) runs 100 pictures in 544 ms (a program that sleeps between pictures, as games do) and 630 ms (one that never sleeps, the worst case); a Game Boy takes 1,674 ms.
  All with 40 sprites, the window, and 240 x 216 dots on the screen; without drawing 114 and 232 ms. The emulated calculator counts one cycle per instruction and no waiting for
  memory, so the real one is slower; at up to 2.6 times slower it is still full speed, beyond that it can leave out pictures. Left: real free games (downloads: Eli chooses), the speed on the real calculator
- [x] **C compiler** (2026-12-30, tried on emulated calculators): `sudo pacman -S cc`, `cc hello.c`, `./a.out`. What C it knows: `repo/cc/README.md`. The compiler is a package in Python (`repo/cc/cc.py`) and needs
  140 KB of free memory, so EVOKER 2; what it makes runs with `crun` (a package too) on a small machine in C inside Arch84 (`arch84_cvm.c`), with EVOKER 1 as well. Not Thumb code: a wrong pointer would crash the calculator,
  here it says `Segmentation fault`. On the emulator (the real one is slower) loading the compiler takes 3.9 s, a program of 150 lines 9.7 s in all; what it makes calls functions 3.5 times as fast as Python.
  The 8 packs are nearly full now (2.3 KB): before anything else goes into Arch84 itself, a release with PR 76 has to be stable and installed, then nine and ten are allowed.
- [x] **Arch84 in the browser**, on GitHub Pages: our MicroPython as WebAssembly with a drawn screen and keys. Nothing of TI's in it (`native/web`, `progress/demo`)
- [x] ... with packages: `net.js` answers as the bridge does, from the update site on the same host
- [ ] **A small core, the rest optional, also in flash** (the owner's idea, 2026-12-30). **Built and tried on emulated calculators with EVOKER 1 and 2** (branch `claude/optional-packs`): the core
  is 7 packs instead of 8. Left: the page in the browser, and the release after the real calculator is updated. How it works: docs/UPDATES.md. The plan was:
  First `cas` (about 38 KB), `selftest` (30 KB) and the man pages (21 KB): packages of the system that Standard includes and Minimal does not. Each is a pack with a name of its own, so the limit of 8
  does not count for it, and its code runs where it lies. They are built together with the system and use its one table of names: a name must have the same number everywhere. Other packages stay
  text at first, because their names would make that table larger and change most packs with every fix of a package (to be measured). Not in `main` before the real calculator runs 1798648368

## B11. Duet's ideas (2026-12-31)

Three ideas from Duet, the owner's assistant in Claude Duet, for a calculator used in class. The owner decides which of them go ahead. Built so far: B11c.

### B11a. Web pages to read in class: `lynx` keeps them
- [ ] **What:** at home, with the bridge plugged in, `lynx -keep URL` (or `k` on a page) saves the page as text in `~/web`. `lynx -keep` alone brings every kept page up to date.
  In class, unplugged, `lynx` opens the kept copy and shows when it was saved. A link to another kept page opens that copy; a link to one that isn't kept says so.
- **Why:** the network only works while the PC is there, and class is where there is time to read: a Wikipedia article for a report, a guide, the day's assignment page.
  `lynx -dump URL > file` already gives the text, but its links are gone and nothing updates it.
- **How:** store what `Page` already makes (the packed rows and the list of links) as a file, so that showing it again needs no parsing. A remembered page (`a`) is the list to keep.
  Most of it is in the package; the bridge needs nothing new.
- **In the way:** room in the Archive. A long article after the bridge's cleaning is about 30 KB (the bridge's own measure of a 175 KB Wikipedia page); a guess is 10 articles in about
  300 KB. So `lynx -keep` should say how much it takes, and remove pages not opened for a month, after asking. Pages that need a sign-in or JavaScript stay as empty as they are in lynx today.

### B11b. Fewer key presses: the next word, while typing in `edit`
- [ ] **What:** in `edit` and `notes`, after two or three letters, up to three words that start with them appear under the line, from the words already in the file and in the
  other files of the same folder. One key takes the first. Like the suggestions under the shell's prompt (`A84FZ`), but for writing.
- **Why:** letters are slow on the calculator: one press each with the alpha lock (2ND, ALPHA), two without, on keys in no keyboard order. "photosynthesis" in biology notes
  is 14 to 28 presses; with this, three letters and one key: 4 to 7. Notes for one subject repeat the same long words.
- **How:** when a file is opened, a set of its words of 5 letters and more; the other files of the folder are read only when they are small. Nothing is saved, so no data format.
- **In the way:** memory and time when opening a large file. A guess: a 10 KB note has about 1,500 words, of which some hundreds are different, a few KB as a set. To measure on the
  emulator before building. Turned off with one setting for those who find it distracting.

### B11c. A formula sheet that calculates: `formulas`
- [x] **DONE 2026-12-31: package `formulas`** (`repo/src/formulas`, `test_formulas.py`), with a solver of its own instead of `cas`: `cas` takes `vf` for v times f, knows angles in radians only,
  and looks for decimals from -100 to 100. So it does not need `cas`, and starts in about a second. Numbers can be typed with a unit (`72 km/h`, by way of the package `units`); `v > 0` in a line
  keeps only such answers; `g = 9.81` on a line of its own is known in all formulas. The plan was:
- [x] **What:** `~/formulas` is a text file, one formula a line with words to find it: `kinetic energy: E = m*v^2/2`. `formulas kinetic` shows it, asks for the values that
  are known (Enter for the one to find) and gives the missing one: E = 50, m = 2 gives v = 7.07 (and -7.07).
- **Why:** physics and chemistry homework is mostly "find the formula, put in the numbers, solve for the one that's missing". The sheet is the student's own, written as the class goes.
  `calc` and smart notes (`.calc` files) work forwards only; `solve` and `cas` solve, but the formula has to be typed again each time.
- **How:** put the known numbers into the formula's text and give it to `cas`, which solves for the one left. Tried on the PC with `cas84/core.py` on 2026-12-31: `50=2*v^2/2`
  gives `v = -5sqrt(2) ~ -7.07` and `v = 5sqrt(2) ~ 7.07`, and `1.5=2*pi*sqrt(L/9.81)` gives `L ~ 0.559`. A package that needs `cas`.
- **In the way:** units. `cas` has none, so the sheet would note them as words (`E in J`), and the `units` package converts. Formulas with several answers need a word on which one counts
  (a length is not negative). `cas` is an optional part of the system: without it, `formulas` can only work forwards.

---

# Part C: rules for an unattended night

**Alone:** Part A phases 1-3 in order, then A11, A12, B1, then the big five in the order of Part B, on a new branch, tested on the PC
and then on the calculator, which stays plugged in with the bridge's keep-alive running.

**Waits for you:** a stable release, deleting, downloads, removing a safety feature, and any new save format
other than the two approved ones (history list, and dates/permissions/owners/links).

- Calculator: recognise the screen before every key; send only through the shared USB lock, from the home screen; never delete over
  USB and never list files (both have hung the link). PC tests must pass before anything is sent.
- Group device tests, a few deploys a night: every deploy rewrites the Archive and wears its memory.
- RAM cleared: send the launcher again and carry on (fresh start, nothing to lose). Unknown screen or no answer: leave the calculator
  alone, finish the night on the PC, and mark those items "not tried on the calculator". Only a person can press its reset button.
- The bridge's keep-alive key is ignored by Arch84 but types X on the home screen: clear the line before launching.
- Before the run: keep the PC awake, and leave a known good build on the calculator at the end.
- If the whole plan is finished before the user says stop: first one round of hunting for stray bugs and fixing them, then spend the
  rest of the time making Arch84 faster and lighter. Every speed or memory claim needs a before and after measurement.
- Never sit and wait for the user. Anything that needs their OK (a new download, a stable release, deleting something on the calculator) is prepared as far as possible, written down for the morning, and skipped.
- One change, one test that fails without it, one commit. Push and merge into `main` only when every test is green.
- Every change is tested at three memory sizes and dropped if it makes one clearly worse. No test is loosened to pass.
- Two failed tries: undo it, write it down, move on.
- Stop everything if a save or load test loses data, or a test that passed stays broken after undoing.
- Check the usage limit between items and stop cleanly before it runs out.
- The morning report says what changed, before and after numbers, what was undone, and the exact steps to try it together.

# Looked at and dropped
Keeping pacman in memory (undoes a 15 KB gain) · precompiled bytecode (slower boot) · three bundles (5 s faster, far less usable memory) ·
removing the memory reserve that saves need · removing the separate boot files (they are the fallback) · screen redraw tricks (typing already keeps up)

# Decided 2026-12-22
1. Fresh start: the October files are not restored.
2. The night run may commit, push and merge into `main` once an item is tested. `main` = passed every PC test; a **stable** release
   = also tried on the calculator (see B0).
3. Merge the reliability branch (A11): yes.
4. Separate history list (A12): yes, with migration from the old file.
5. Part B order: right, plus system updates (B0) and the wider Arch package list.
6. The night run may use the calculator, under the rules in Part C.
7. One new save format for dates, permissions, owners and links together, with old saves converted.
8. The PC bridge may copy files off the calculator and run commands from a list the user approves.
9. License: MIT, under the name doopydoop364 (add the LICENSE file when the work starts).
10. After the shell and updates: a mix. `files`, `calc`, `notes` first, plus one fun thing after each big step
    (Snake, `cmatrix`, the Learn-Linux quest first).
11. Approved for the unattended run (Dec 22, evening): create the update signing key on this PC (never committed; the user backs it up
    later), publish tested packages to `doopydoop364.github.io`, restart the PC bridge with the new version.
12. The user supplied the Doom shareware files in ~/Downloads (doom19s.zip, doom_dos.ZIP). Never commit or publish their contents.
