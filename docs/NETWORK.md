# Arch84 networking: the PC bridge

This is for both builds. The native one also gets its updates as files while it runs (`docs/UPDATES.md`): the reason below, that a transfer closes the app, is
about TI's Python App.

The calculator has no network. Arch84 gets internet access through a program on the computer it is
plugged into (`tools/a84bridge.py`, run as a systemd user service). With it:

| command | what it does |
|---|---|
| `wget [-q] [-O FILE] URL` | download a page or file into the filesystem |
| `curl URL` | print a page |
| `ping [-c N]` | test the bridge, show the round trip |
| `nc [-N] HOST PORT` | a TCP connection on the calculator's own network: sends its standard input, prints what comes back |
| `ping [-c N] ADDRESS` | also a name: the bridge's test, but on the calculator's own network (NETWORK_PLAN.md). 10.84.0.1 is the computer; public addresses answer too, no others at home |
| `sudo net pair` | pair with the computer: both show a number, both have to say yes. `net pairs` lists, `sudo net unpair NAME` forgets |
| `net` | bridge status (version, uptime, allowed hosts) |
| `ntpdate` | set the clock (`date`) from the computer's |
| `pacman -Sy` | download the package index from the mirror |
| `pacman -S NAME...` | install packages (and dependencies) from the mirror |

Everything needs the colour terminal, the bridge running, and the calculator on the Arch84 prompt.
CLEAR cancels a request that is waiting.

## Setup

```
tools/install-bridge.sh        # systemd user service: installs, enables, starts
systemctl --user status arch84-bridge
journalctl --user -u arch84-bridge -f
tools/install-bridge.sh --remove
loginctl enable-linger "$USER"   # optional: keep it running when you are logged out
```

Hosts the bridge may fetch from: `doopydoop364.github.io` by default; add more in
`~/.config/arch84/bridge.conf` (`allow = host1 host2`) or with `--allow HOST`, then restart the
service. Only `http(s)` is served, redirects are re-checked against the list, bodies are capped at
2 MB, the bridge listens on no port, and the calculator can ask for nothing but "GET this URL",
"time", "ping", "status" and "echo". The mirror used by pacman is `https://doopydoop364.github.io/arch84/pkgs`
(change it with a one-line file `/etc/pacman.d/mirror` on the calculator; the folder is not there at first: `sudo mkdir -p /etc/pacman.d`).

**Pairing** (for the calculator's own network, NETWORK_PLAN.md): `python3 tools/a84bridge.py --pair` on the computer, then `sudo net pair` on the calculator. **The bar at the top of the question must be violet up to the edge of the screen**: only Arch84 itself can draw that, a program that pretends to be it cannot. The keys are in
`~/.local/share/arch84/pairs`, which only you can read. The way back:
`python3 tools/a84bridge.py --unpair`.

Several programs must never talk to the calculator over USB at the same time; every tool takes the
shared lock `tools/usblock.py` (`/tmp/arch84-usb.lock`). Use `tools/evo` instead of `python3 evo_usb.py`
for ad-hoc commands while the bridge runs (it adds the lock); `deploy.py` and `tools/type.py` already do.
The bridge also presses one harmless key (scancode 0x28, the only key Arch84 ignores everywhere) every
150 s so the calculator does not switch itself off.

## Why the screen and the keys (and not lists or the clipboard)

The obvious channel is calculator lists (`store_list`/`recall_list` on the calculator, variable
transfers on the PC). **It does not work: any variable transfer over USB, in either direction, closes the
running Python app** (measured: a list read or write returns the calculator to the home screen within half
a second, no shutdown; pictures do the same, tried 2026-12-23). The two things that leave the app alone are screenshots and key injection, so:

* **calculator -> PC: the screen.** Arch84 draws its request as rows of characters; the bridge takes a
  screenshot (~0.2 s) every half second and reads them (`tools/a84screen.py`). The font is crisp (no
  anti-aliasing), so each 10x18 cell is matched exactly against glyph shapes learned once from a screenshot
  (`tools/glyphs.json`; `python3 tools/a84screen.py --learn` re-learns them from a screenshot of
  row 0 = `" " + ALPHA[:30]`, row 1 = `" " + ALPHA[2:]`). Text columns 1..30 of rows 1..10 carry
  5 bits per character; row 0 is a banner for humans ("NET ... CLEAR=quit"). 187 bytes fit.
* **PC -> calculator: key presses.** The bridge types the answer with `evo_usb.py --keys`. 32 harmless keys
  carry 5 bits each (no Enter, CLEAR, 2nd, alpha, mode, del). Measured: 300 of 300 random keys arrive in
  order at full speed, 20-70 keys/s depending on what the calculator is doing (40-70 while it only listens).
  Several keys per USB transfer are ignored by the calculator, so it is one transfer per key: 24 ms, 5 bits, about 25 bytes/s.
  Nothing makes that faster (ARCH84_DEVLOG.md, 2026-12-23), so what is large comes with a system update, as files (see Packages).

## Wire format (`A84NT.py` with `A84NS.py` is the reference; `tools/a84bridge.py` is the other end)

Both directions carry the same frame, as a stream of 5-bit symbols (`A84NT.ALPHA` characters on the
screen, `A84NT.KEYS` keys on the keyboard):

```
A8  type  seq(3)  len(2)  payload(len)  checksum(4)       checksum = Adler-32 style (A84ST.adler) of everything before it
type: 1 REQ  2 STATUS  3 DATA  4 FIN
```

A key stream starts every frame with `SYNC` (symbols 31,0 four times). The receiver scans for it, reads the
header, then exactly `len + 11` bytes; a frame that fails its checksum is dropped and the symbols it swallowed
are rescanned for the next `SYNC`.

1. The calculator draws a **REQ** frame (`op` byte + arguments) and waits for keys (polling `get_key(0)` in a loop that allocates nothing per key,
   ignoring anything that is not a symbol key; CLEAR cancels; 40 s without any key, or 20 s of silence after the first, is an error).
2. The bridge sees the new `seq`, does the work and builds the answer: one status byte (0 ok, 1 bad request,
   2 denied, 3 fetch failed, 4 http error, 5 too big, 6 unknown op) followed by the data.
3. The answer is cut into 220 byte pieces, with four filler keys after each (a frame that lost a key takes those, not the start of the next); each goes out as a **DATA** frame `idx(2) flag(1) rawlen(2) data`, LZSS
   compressed (`squeeze` in the bridge, `A84CZ.lz_decompress` on the calculator) when that is smaller: flag 1, or 2 when it
   refers to the 1,000 bytes before it (only for a download whose URL ends in `#+` or `#SUM+`; SUM is the checksum of the
   copy the calculator has, and the answer is then `http error 304` when nothing changed).
   The calculator accepts DATA in order only (go-back-N) and appends each chunk straight to the file. A damaged or missing chunk is
   reported at once, with a STATUS frame of round 0; the bridge looks at the screen between chunks and goes back to that one.
   For the package index `#SUM=+` also says "I can put changes together": when the bridge has kept that version, the answer is
   `ARCH84-DIFF NEWSUM`, then `=FROM COUNT` for lines the calculator has, and new lines as they are (`A84PC.patched`).
4. The bridge ends with a **FIN** frame `total(2) round(1)`. The calculator draws a **STATUS** frame
   `have(2) done(1) round(1)` and, if it has everything, takes the screen down. The bridge matches the round
   number (so it never mistakes an old status for a new one), resends from the first missing chunk if needed
   (a lost key costs one chunk; if the same chunk keeps failing the rest is re-sliced into smaller pieces), checks the
   screen between chunks and stops as soon as the request is gone (the calculator takes it down on any error, so the
   bridge never keeps typing into the prompt), and finishes when the screen shows no request any more.

Short cut, when nothing gets lost: a calculator whose request number is above 16000001 knows flag 64 on the last DATA frame. It clears its
screen and is done, without FIN and STATUS; the bridge sees that the frame is gone. No filler keys follow that frame (nobody listens any
more: they would be typed into the command line). If the frame stays, the bridge asks with a FIN as before. Updates and `uninstall` (`OP_UPDATE`, `OP_UNINSTALL`) always use
the FIN, because there a cancelled request must not look like a delivered one.

Operations (`A84NT.OP_*`): 1 PING, 2 TIME (epoch, UTC offset, zone), 3 GET url (the whole body; the calculator
enforces its own size limit), 4 ECHO, 5 STAT.

Measured on a real TI-84 Evo: ping 3-5 s, a 642 byte page 31 s, `pacman -S cowfortune` (two dependencies, three
downloads, one chunk resent after a dropped key) 74 s. Throughput is the key rate: ~25-45 bytes/s of compressed data.

## Packages

`repo/src/<name>/PKGINFO` (`version = 1.0`, `desc = ...`, `depends = a b`) and `repo/src/<name>/root/...` (the files as
they appear on the calculator, e.g. `usr/bin/hello`). `python3 tools/mkrepo.py` builds `repo/pkgs/` with the
calculator's own makepkg code (`A84PB.build`) and writes `index`:

```
ARCH84-REPO 1
name  version  name-version.ar84  size(characters)  checksum  depends  escaped description      (tab separated)
```

`python3 tools/mkrepo.py --publish` copies `repo/pkgs` into `arch84/pkgs` of a clone of `doopydoop364.github.io`
(`~/.cache/arch84/site`), commits and pushes.

On the calculator `pacman -Sy` downloads `index` into `/var/lib/pacman/sync/remote.db` (`A84PN.refresh`) and rebuilds the
local index, in which packages that only the mirror has appear with the file `net:<file>`. `pacman -S` resolves
dependencies exactly as for local packages; before installing a `net:` package it downloads it into
`/var/cache/pacman/pkg` (`A84PN.fetch`, kept in lists, see docs/FILES_IN_LISTS.md), refuses it unless size and checksum
match the index, installs everything, and deletes the downloaded copy again (the mirror has it). A local file in the
cache (for example from `makepkg`) wins over the mirror at the same version and is left alone. Offline (no bridge, or a text terminal), `-Sy` only syncs the local
repository, with a warning when the bridge did not answer.

Every build also brings the packages of `repo/pkgs` as programs, `A84K0`, `A84K1`, ... (`bundle.shipped`; which file is in which is in
`A84PM.SHIPPED`). `pacman -S` takes a package from there when size and checksum match the index, without the cable
(`A84PG.shipped`), and downloads only what is newer than the build. The names are the same for every build, because Python cannot
delete programs and each one on the calculator seems to slow every import.

## Tests

`python3 test_net.py` runs the calculator code and the real bridge against a simulated calculator (screen frame,
key queue with optional key loss), a local web server and a repository built by `mkrepo`; `ScreenTests` read a real
screenshot (`tools/fixtures/glyphs.rgb.gz`). No hardware needed.

## In the background

A job (`COMMAND &`, a service) uses the network the fast way only. It draws the strip with `ti_system.bar(bytes)`, which does nothing when something else is drawn there, and
once a second again, because a `clear` takes it away. It never asks for keys. The prompt or the program in front does, and that is when the calculator takes a message.
Each message presses the key 0x28; `t_key` (arch84_gfx.c) swallows it when the message is new and gives the job its turn before the next one can come.
Only one request at a time: `A84NT.request` waits while "net" is in `A84CD.BUSY`.

## git
`git` on the calculator speaks the protocol of git over HTTP itself (version 2 for reading, `lib/git/net` in the package `git-http`): it asks for the branches, for a pack with a depth and
without large files (`filter blob:limit`), unpacks it (`ti_system.inflate`, deltas, `time.sha1`) and makes packs of its own for a push. The bridge is only the cable: operation 8
(`op_http` in `tools/a84bridge.py`) takes a request in pieces of up to 459 bytes (`N`, `D`, `G`), sends it, and hands the answer back as it is.
- Only to github.com, gitlab.com and codeberg.org (more: `git_hosts = HOST...` in `~/.config/arch84/bridge.conf`), only over https, only the paths and headers that git needs, no redirects.
  It keeps nothing and writes neither the request nor the key into its log.
- The key (a token) is in `~/.config/git-key` on the calculator, locked: PBKDF2-HMAC-SHA256 of the passphrase, a new salt each time, a check that notices changes. It passes through the
  computer when it is used, because https begins there. With TLS on the calculator it would not.
- `git login` is GitHub's device flow (RFC 8628). The client id of the OAuth app Arch84 (registered by the owner, 2026-12-30) is in `lib/git/key`; it is public. With a token made by hand: `git login --token`.
- `test_git_net.py` runs all of it against the real `git-http-backend`.

## Web pages
Operation 9 (`op_web`, `tools/a84web.py`) gets a page for `lynx`: from any public address, by http or https, up to 1.5 MB. The name is looked up on the computer, all of its addresses have to be public,
and the connection goes to the one that was checked; the same for each redirect. So a page cannot send the browser into the network at home. What may be opened there:
`web_home = nas.lan 10.0.0.68` in `~/.config/arch84/bridge.conf`. No cookies, no passwords, nothing is kept. Styles, scripts and most attributes are left out on the way (`slim`).

## Paired calculators
A calculator that is paired with this computer (`sudo net pair`) sends all of this over its own signed network instead, to port 84 of 10.84.0.1. Any other calculator, or a paired one on another
computer, still works as described above. The prompt then says, after the first request and at most once an hour, that pairing would be better.

Once the plugged-in calculator has signed something, the computer refuses downloads, updates, git, web pages and `uninstall` that are only drawn: that would be a program that goes round the
calculator's firewall. After `net unpair` on the calculator: unplug it for a moment.
