# A network of its own: the plan

Written 2026-12-30 from a talk with the owner. **Nothing here is built or measured unless it says so.** It continues "A network of its own" (BIG_PLAN.md, B6)
and changes one thing there: the calculator does TCP/IP itself, not the PC. How the bridge works today: NETWORK.md.

## What the owner decided
- The calculator does the networking; the PC is only its router.
- Any public website, not a list of hosts.
- A real ssh client on the calculator.
- The firewall is on the calculator, not a list of rules on the PC.
- No package checker, because packages are signed. A `clamscan` is welcome, just in case. (Found while writing this: the signature does not reach
  the packages yet, see 4.)

Everything else here is a proposal and may be changed for a good reason.

## The link today
| Way | Room | Speed |
|---|---|---|
| PC to calculator | 1,200 bytes a frame, in a USB message | 65 KB/s (comment in `arch84_usb.c`) |
| Calculator to PC | 12 lines of 40 bytes of dots = 480, 469 without the frame's own 11 | about 0.5 to 2 KB/s: an **estimate**, one screenshot takes about 0.2 s |

A round trip takes 0.5 to 0.9 s (BIG_PLAN.md). The PC only learns that the calculator has something to say by taking a screenshot.
Only the native build has this link. The frozen one (TI's Python App) is not part of this plan.

## The layers
```
ssh, https, nc, curl, git, pacman      programs
sockets for Python                     small C interface
TCP, UDP, DNS (lwIP or similar)        C
FIREWALL                               C, sees every packet
SIGNED LINK                            C, the only way out
------------------------------------   dots / USB messages
bridge: checks the signature, NAT      PC
```

## 1. Signed link
**Why:** a request is only dots on the screen. Any program that can draw could draw one and go around a firewall. So the PC must be able to tell who drew it.

- Each frame carries a counter and an HMAC-SHA256 tag (it may be cut to 16 bytes). The PC drops frames with a wrong tag or an old counter.
  The PC gives a new random number for each session, so that old frames are worthless after a restart too.
- `arch84_crypt.c` has HMAC and ChaCha20 already, and its keys never become a Python object. Keep it so: no function that signs bytes a program chose.
- **Pairing**, once for each PC: started on both sides, by a command on the PC and one on the calculator. X25519, then the same short code on both screens,
  compared by the user. Do not send the key itself: Python can read USB frames (`usb_frame`), and it draws the dots.
- The stored key must be in a record that Python's functions refuse to read, write or delete.
- **The old ways** (Eli's decision, 2026-12-30): without a pairing between this calculator and this computer everything works as before, with a hint at the prompt now and then.
  Refused is only what is drawn by a calculator that has signed since it was plugged in: GET, UPDATE, UNINSTALL, HTTP, WEB. What stays open: a bad program that draws before the first
  signed request after plugging in.

## 2. IP and router
- Address 10.84.0.2, the PC is 10.84.0.1. `ip addr`, `ping`, DNS.
- Proposed: lwIP. To be measured first: its size in code and memory.
- PC side: NAT in user space (became `tools/a84nat.py`), so that the service needs no root. **Its shortcut to the PC's own localhost must be off**: with it, the
  calculator would reach every program that listens only on the PC.
- Several small packets go into one USB message. Upwards about 440 bytes are left after the tag. TCP's timers have to expect a round trip of a second.
- Few ACKs: each one costs a screenshot.

## 3. Firewall
- In C, between IP and the signed link. It sees addresses, not names, so a name that changes its address (DNS rebinding) or a redirect does not get around it.
- At first: out to public addresses yes; private, link-local and loopback addresses no, except those the user lists; in from outside no.
- IPv6 either gets the same rules or stays off.
- Example (`ufw` style): `sudo ufw allow out to 10.0.0.5 port 22`
- Changing rules needs the password, **asked and checked in C**: C draws the question, reads the keys, and lets no other job run meanwhile. Python's `sudo` is not enough, because
  a program in the same interpreter can replace its functions.
- Rules are for addresses and ports, not for programs: all Python programs share one interpreter, so "which program is this" cannot be trusted.

**There since 2026-12-30** (`native/netmod/wall.c`), the fixed part, on emulated calculators: out only to public addresses and to the computer (ping, names on UDP 53, the bridge's services on
TCP 84); in only answers to what went out. IPv6 is off. The two addresses of the link are fixed in C. The computer's side has the same list (`a84link.public`). Still to do: the user's own rules,
with the password asked in C.

**What it does not stop**
- Native programs (EVOKER apps): they can read all memory, the key too.
- Bugs in the interpreter or our C. `MICROPY_PERSISTENT_CODE_LOAD` is on: check whether a program can load bytecode of its own, as made-up bytecode can break out.
- A program that draws a false password question. An idea: a key combination that only C answers.
- Sending data to a public address that is allowed.
- Without a password (none is set by default) anybody at the keys can change the rules.

Looked for and not found on 2026-12-30: `machine.mem32`, `uctypes`, native code from Python. Look again before relying on it.

## 4. Signatures checked on the calculator
Today **the PC** checks the Ed25519 signatures of the package index and of updates; the calculator compares only sizes and its own sums (UPDATES.md). When the PC is only a router,
or somebody else's, nobody trustworthy checks. So before pacman uses the new network:
- Ed25519 checking in C, with `repo/arch84.pub` built in. The files are in the format of `ssh-keygen -Y sign`.
- **A gap that is there today, and can be closed before all the rest:** `index2` is signed, but it names each `.ar84` only by its size and a 32-bit Adler sum
  (`A84ST.adler`), which is made against accidents and easy to forge. The bridge checks SHA-256 for the parts of the system (`check_part`), not for packages (`op_get`).
  So somebody who can change files on the web site, but does not have the key, could swap a package. Fix: SHA-256 of each package as one more field at the end of its
  row (older readers ignore those, UPDATES.md), checked by the bridge now and by the calculator later. Test: a changed package with the same size and Adler sum is refused.
- The same for the parts of an update, before the new set is made whole.
- `testing` keeps its own key.

**Done on 2026-12-31 for the list and the packages** (`A84PN.signed`, `digest`, `A84PC.check`; `NET_SUM` and `NET_SIGNED` in C). The calculator checks the whole list after it is put
together, also the one that is there when the computer says "nothing new" (304), and the SHA-256 of each package. A missing signature, a 404 for `index2`, or too little memory: refused.
The key stands in `A84PN.py`. Mirrors of one's own are not signed and work as before; without the network part only the computer checks, and pacman says so.
The same for updates of Arch84 (`A84SF.lists`, `good`, `fetch_`): the signature of each list of parts, the SHA-256 of each part as it lies in flash, and the time in the header, so that an
old version cannot be passed off as the new one. The first 2 KB of a part are written after that; without them nobody takes it for one.
Open: (1) the optional parts do not say which version they belong to: old ones, rightly signed, would be taken. (2) An old list with its right signature can be shown again, so that a calculator does not hear
of a newer version; that needs a date or a number in the list. (3) When `repo/arch84-testing.pub` comes, `A84PN` has to know that key, for `pkgs-testing` only (a test fails until then).

## 5. Programs
- **`nc`** first: the test of everything below it.
- **`ssh`**: curve25519-sha256, ssh-ed25519, chacha20-poly1305@openssh.com. There already: ChaCha20, SHA-256, random numbers. New: X25519, Ed25519 (with SHA-512), Poly1305.
  `~/.ssh/known_hosts` with a question at the first connection and a refusal when a key changed. The private key is locked with a passphrase.
  Type a line on the calculator and send it whole; a mode for single keys for full-screen programs, which will be slow. Password questions of the server must not be shown.
- **HTTPS**: TLS on the calculator (BearSSL or similar), so the PC no longer sees the GitHub key. Needs a list of root certificates and a right clock. Without a check of the
  certificate it is worth nothing: no quiet fallback.
- **`lynx`** (done 2026-12-30, over the bridge) moves over as well, and then needs HTTPS and gzip here (`inflate` is there). The owner also wants TLS 1.3, for more sites.
- Then `git`, `curl` and `pacman` move over. git's protocol is on the calculator already (`claude/git2`), only its transport changes.

## 6. `clamscan` (a package, any time)
- SHA-256 or SHA-1 of files against a list that comes with the package, so it is signed and updated like one.
- Hints for scripts: `rm -rf /`, loops that start jobs without end, use of `~/.ssh` or `~/.config/git-key`. Say "suspicious", not "virus".
- Installed files that differ from their package (as `pacman -Qk`). Edited settings are normal.
- Finds the EICAR test file. Never deletes by itself.
- It finds only what it knows. The help page should say so.

## Order
0. **Done 2026-12-30:** SHA-256 of the packages in the signed index, checked by the bridge (`check_package`); it works once the bridge on the PC is installed again
1. Measure: size and memory of lwIP, bytes per second upwards, screenshots per second
2. **Done 2026-12-30, on emulated calculators:** signed link and pairing, with the old requests closed for a paired PC
3. IP, router and firewall together: no version with the first two and without the third
4. Signatures on the calculator
5. `nc`, `ssh`, HTTPS; then git, curl and pacman move over

## Measured (2026-12-30, emulated calculator)
- **Room for C:** the third code part uses 31,484 of 64,000 bytes: about 32 KB free. The first has 600 bytes left, the second 10 KB. Python modules: about 200 KB, the limit on packs is gone.
- **Upwards:** 440 bytes took 0.9 s of the calculator's time; 0.4 s since the bridge does not wait and photograph twice (2026-12-30). Six bits in a dot: 5 times 2,560 bytes in 2.6 s, so 4.9 KB/s.
- **Memory** that EVOKER 2 lends on emulated calculators: 317, 336 or 361 KB in all, depending on what the OS did before (the same calculator had 361 before a restart and 336 after it).
- **lwIP 2.2.1**, only IPv4, TCP, UDP, DNS, ICMP and its raw interface, built as our own code is (Cortex-M33, `-Os`, position independent): **19 KB of code**, 16 KB of RAM with four
  connections and a window of 4,640 bytes. Not run yet, only built.
- **BearSSL 0.6** (TLS 1.2) as a client that checks certificates (RSA, ECDSA with P-256 and P-384, SHA-256 and SHA-384), X25519 and P-256 for the exchange: **41 KB** with only
  ChaCha20-Poly1305, 44 KB with AES-GCM too (the `i31` variants; `i15`, meant for small processors, came out at 54 KB). 23 KB of RAM, 16 of them for one record. Not run yet.
- So both together are about 60 KB: more than the 32 KB in part three. They need a **fourth part of C code**, best as an optional pack like `cas`, so that nobody has to have it.
- With TLS 1.2 and ChaCha20 github.com, gitlab.com, *.github.io and wikipedia.org answer (tried with `openssl s_client`); codeberg.org and archlinux.org do not: they want TLS 1.3 or another
  cipher. BearSSL has no TLS 1.3. For "any public website" that has to be solved: AES-GCM first, then see how many are left.
- GitHub's certificates lead to ISRG Root X2 (ECDSA) and Sectigo R46 (RSA): a short list of roots is enough for git.

## Where the C code goes (decided 2026-12-30)
Not a fourth part of the interpreter: the three parts are linked as one program (`mk_mpimage2.py`), so every build would need the network's code, and it could not be left out.
Instead **a native module of its own**, as `arch84_evapp.c` runs programs of EVOKER, but as a library:

- **The file**: optional part `N` (`MPIN`, beside C, H and K): a header (magic, version, sizes of code, data and zeros, entry, number of places to correct), the places, the code. Linked on
  its own, position independent, with r9 as its own base. Below 64 KB, or two parts.
- **It runs where it lies** in the Archive. Its data are in one block from Python's heap. That block is held by a root pointer in C and never becomes a Python object, so a program cannot
  read the keys in it. It is taken at the first use of the network and given back when the network goes down.
- **One door in**: `int entry(const api *, void *data, int what, void *arg)`, called by a small function in part three that switches r9 and back. **One way out**: a table of our functions
  (random numbers, the clock, SHA-256 by the hardware, drawing the strip, reading a USB frame, a look at CLEAR). The module calls nothing else.
- **Only our own module.** Part three has the size and the SHA-256 of `N` built in, and compares before each start of the network. Otherwise the door would run any bytes that Python
  can write into an Archive record, and then the firewall is worth nothing. So `N` is built first, and belongs to one build.
- **Its stack is that of the caller.** BearSSL needs some KB: measure it, before a job with 20 KB runs it.
- Python never calls it from two jobs at once (`BUSY`, as today).

**Step 1 is done** (2026-12-30): `native/netmod/` (the module, its linker script, `mk_mod.py`, and `mod.h`, which both sides include), `port/arch84_mod.c` (loads, checks, calls: `time.net(what,
bytearray)` in Python; `time.net()` forgets it), `native/mpflash/tools/test_mod.py` (in an emulated processor). On an emulated calculator with EVOKER 2 it calculates, keeps its data, and calls
Arch84 for the time, random numbers and SHA-256. The door takes 600 bytes of the third code part. Two things that came up:
- **After the check nobody may write to `N`.** Python can write to bytes of an optional part that are still 0xFF, and so it could have changed the module after its check. Now a loaded one is locked
  (`arch84_mod_busy`).
- **The list of optional parts of an update must not name `N`:** versions until 2026-12-30 refuse the whole list when it has a letter they do not know. It needs a signed list of its own
  (`net/parts` beside `opt/parts`): **done**, the package `network`.

**Step 2 is done** (2026-12-30): `native/netmod/net.c` with lwIP 2.2.1 (`native/netmod/lwip`, unchanged, only the files in use): 19 KB, 17 KB of memory while it is up, 616 bytes of stack. On an
emulated calculator it pings itself (100 times in 17 ms), and its packet for the router comes out. In the emulated processor also: answers to pings from far away, refused connections, 3,000
packets of rubbish. One finding: **the SHA-256 of the chip refuses 19 KB at once**, so the fingerprint is a chain over blocks of 480 bytes (`chain` in arch84_mod.c and mk_mod.py).

TLS gets **a second module** (the owner asked, 2026-12-30): with 41 to 44 KB it does not fit beside this one below 64 KB. The same check, the same lock.

Steps, each with its test: (1) a module that only adds two numbers and reads its own data, on the PC in an emulated processor (as `test_clean.py`) and on an emulated calculator; a changed byte is
refused. (2) lwIP in it, with a wire that only loops back: `ping 10.84.0.2` answers itself. (3) the signed link and the router on the PC.

**Step 3, first half** (branch `claude/net-link`): the frames, carried both ways, and a router that answers pings (`tools/a84link.py`). No signature and no way out of the PC yet.
On an emulated calculator: `ping 10.84.0.1` is answered in 0.3 to 0.7 s, the first one in 1.7 s (the bridge looks less often when nothing happens); 8.8.8.8 is not.

## The frames
The C part makes and reads the **whole** frame (`native/netmod/link.c`); Python (`A84IP.py`) only carries it: `NET_OUT` gives what `TI.bar` draws, `usb_frame` what `NET_IN` reads. So the
firewall and the tag go in behind these two, and there is never a function that signs what a program made up.

A frame of `A84NS` with type 6 (a bridge from before does not know it and does nothing). Its payload, high byte first:

| Bytes | What |
|---|---|
| 1 | version, 1 |
| 1 | mask: every byte behind it is changed by it |
| 8 + 8 | the calculator's session, the bridge's: random numbers of this time |
| 4 | counter, one more in each frame |
| 2 | number of the first packet in here |
| 2 | number of the packet that is wanted next (confirms all before it) |
| 2 + n | a packet, and so on |

- **Upwards the strip is a letter box for one frame**, and the calculator does not learn when it was emptied. So each frame holds all packets that are not confirmed: a new one never loses what was
  in the old one. If nobody confirms it, it is drawn again after a second.
- **Downwards** up to 8 frames follow each other; what is not confirmed after 0.5 s is sent again from there.
- **Mask:** a USB message doubles bytes below 32, 126 and 127, so a packet of 1,200 zeros would need 2,400 characters where 1,786 fit, and it would never arrive. 34 of 256 bytes are doubled on
  average over all masks, so the best one always gets 1,500 bytes through.
- Packets in the first frames do not count before both know the session of the other. The signature will need that: an old frame from another time is worth nothing.

For the signature: `arch84_hmac` takes 544 bytes at most, and the chip not much more at once. So the tag is an HMAC over the direction, the head of the frame, its length and the chained fingerprint
of the rest (`chain`), and its key comes from the pairing and both sessions.

## Signed frames and pairing (`link.c`, `pair.c`, `arch84_keys.c`; on the PC `a84link.py`, `a84pair.py`)
| Kind | Up or down | What |
|---|---|---|
| 2 DATA | both | packets, with a tag of 16 bytes |
| 3 HELLO | up | the calculator's name. Not signed: it only asks for a session |
| 4 WELCOME | down | the bridge's name, signed: from here on both know the session |
| 5 NO | down | 1 not paired, 2 unknown session, 3 nobody started `--pair`. Not signed, so it changes nothing that is connected for good |
| 6 PAIR | both | the steps of pair.c, not signed |

The tag is looked at before anything else changes. It covers the direction, so a frame cannot be sent back to where it came from.

- **The number** depends on both keys and both random values, and the calculator first sends only a fingerprint of its key. Whoever sits in between has to choose before seeing the rest.
- **The record** NETKEYE / NETKEYF in the Archive holds up to 8 computers. Python gets names, never keys. It is encrypted when the files are; `cryptsetup` changes it over with them, before its "Done".
- **C draws the question and reads the key**; not beside a job.

**Tries:** the number protects one try, with one chance in a million. So the calculator begins at most 10 pairings until it is restarted (or somebody says yes), one `--pair` takes 3, and its question ends
after 3 minutes.

## ssh (decided 2026-12-31)
**Where:** all of the protocol in C, in the module `N`: Python gets no keys, no secret of a session and no password. It only draws the text, asks and sends key presses. No second module: with the
new functions `N` has 38 KB, all of Monocypher that ssh needs brings it to about 43 KB, the protocol itself is thought to need 6 to 8 KB; the limit is 64.

**The functions** are Monocypher 4.0.3 (`native/netmod/monocypher`, unchanged): X25519 (instead of the one from BearSSL), Ed25519 with SHA-512, ChaCha20, Poly1305. Not our own: 4.0.3 closed a leak
through the time that signing takes, which no test of ours would have found. One check of a signature: 1.9 million instructions and 1.7 KB of stack. SHA-256 is the chip's.

**Only one of each**, no old ones to fall back to: `curve25519-sha256`, `ssh-ed25519`, `chacha20-poly1305@openssh.com`, no compression, and the strict key exchange against Terrapin
(`kex-strict-c-v00@openssh.com`). A server that has none of them gets a clear message.

**What it asks, in C with the violet bar:** an unknown server (its name and the SHA-256 fingerprint as `ssh-keygen -l` shows it), and the password or passphrase. A changed key is refused, with no
way past it but `ssh-keygen -R NAME`. The known servers are an own record, signed as the pairs are, not `~/.ssh/known_hosts`: a program can write to files, and could put its own key there.

**Done of it** (2026-12-31): both questions and the record of the known servers NETSSHE / NETSSHF (`arch84_keys.c`; up to 8, the oldest goes; encrypted and changed over as NETKEY is). A password
shows only stars; a server's name that does not fit on the screen gets a no. `native/netmod/remote.c` joins ssh.c to a TCP connection: Python opens it and hands its number over (NET_SSH, SSH_BEGIN),
and from then on `talk.c` refuses to read or write it for Python. `A84SS.py` is `ssh [-p PORT] [USER@]HOST COMMAND` (package `openssh`): password only, output, errors, a pipe to the command, its number.
A server whose key has changed is refused until
`ssh-keygen -R HOST` (asked in C too: a program must not make the calculator forget a server). Without a command it is a shell in a
"dumb" terminal, a line at a time (`A84SS.Live`): the line editor stays as it is and only the keyboard under it is another one, which carries the network on while it waits for a key. CLEAR sends
Ctrl+C, `~.` hangs up. A question with "assword" or "assphrase" in it hides what is typed, but that line does pass through Python, unlike the password of ssh itself. No vim or htop: they need single
keys and a whole terminal. After 15 minutes without a key it
hangs up. A server that asks itself
(`keyboard-interactive`: PAM, verification codes) has its question shown under the violet bar, with its name. OpenSSH 10 writes a warning to its log that curve25519 alone is not safe against quantum computers (it wants mlkem768x25519): for later, with TLS 1.3.
In the emulator: `uname -a` 8.4 s with the typing of the password, 3,000 lines 12.7 s.

**The user's key** (2026-12-31): `ssh-keygen` makes it in C, in a third record NETOWNE / NETOWNF; Python gets the public half. Each use is a question under the violet bar, or any program could
sign in with it unseen. No passphrase, other than first planned: typed each time it would be no better than a password. It is encrypted with the files (`cryptsetup`); without that a hint says that whoever
has the calculator has the key. `ssh-copy-id` signs in with the password and adds it to `authorized_keys`. A server that refuses the key is asked for the password.

**A server at home:** private addresses stay closed, as for everything (`wall.c`). The computer that is paired is the exception that exists already.

Steps, each with its test: (1) the functions, and signatures are checked (`NET_SIGNED`): **done**. (2) Key exchange and the check of the server's key, against the real `sshd` of the PC: **done** (`native/netmod/ssh.c`, 4.1 KB with a SHA-256 of our own, as the chip's cannot go on
after a pause; `test_ssh.py`: 1,500 connections, each byte of the server changed once). (3) Sign in: password, key, then one
command or a shell in a terminal, and keys that change meanwhile: **done** in the same file (6.2 KB in all), with the same `sshd`. Not reachable from the calculator yet: that needs a door in `mod.h`, and
a question for passwords in C (`arch84_keys.c`). (4) `ssh NAME COMMAND`, then a terminal line by line. (5) Single keys for full-screen programs.

**The same function for packages** (section 4): `NET_SIGNED` checks the signature of `index2` and of an update on the calculator; it comes after ssh.

## Before a release has the network, and before the real calculator is paired (all done 2026-12-30)
- (done 2026-12-30) **A fake calculator side.** A bad Python program can do all of the pairing itself and draw the same question. The computer then trusts the program's key. The number does not help
  here: it shows that nobody sits in between, not who drew it. **The cure: a violet bar that only C can draw.** In the bar, the first 30 rows of the screen, Python only gets shades of grey (`arch84_top` in
  `arch84_gfx.c`; also for a screen that is put back with `time.screen`), and the real question colors the whole bar (`arch84_asks`). The computer says what to look for, as it is the side that a program on the
  calculator cannot change. Not "all but violet": red and blue dots by turns look violet too. What stays: somebody who does not look at the bar; and programs of EVOKER, which are native and can do anything.
- (done 2026-12-30) pacman, updates, git, curl and lynx use the signed link when the calculator is paired: the bridge's old operations as a service inside it, TCP port 84 of 10.84.0.1
  (`a84bridge.serve`, `A84IP.ask`). Each request begins the network anew: about 2.5 s more. To do: keep it for the next request of the same command (several packages, a large git push).
- (done 2026-12-30) N needs its own signed list for updates.

## Through the computer (`tools/a84nat.py`, 2026-12-30)
The bridge ends the calculator's TCP itself and opens an ordinary connection for each; the same with UDP and ping. Names (UDP 53 of 10.84.0.1) are asked with the computer's own means.
- **Not libslirp**, as this plan said before: it would have to be installed on every computer, is C code that reads what the internet sends with the user's rights, needs Ethernet and ARP, and its
  own addresses are in the way of ours. This is Python's own library only, 350 lines, on every system. Price: a TCP of our own. It can be simple, because the cable keeps the order.
- **One place decides**: `allowed()`. The same closed list as the firewall, and no address of this computer: if a socket can be bound to it, it is one (right after a VPN came or went, too).
- A name gets only addresses that may be reached. A new session of the calculator, or `--unpair`, ends all connections.
- At most 16 connections and 16 others. 10.84.0.1 offers no TCP service yet.

## Names and TCP for programs (`native/netmod/talk.c`, `A84IP.Talk`, 2026-12-30)
- `net.find(name)` asks 10.84.0.1; `Talk(net, address, port)` is a connection with `write`, `read` (`b""`: that was all, `None`: nothing now), `end` (we send nothing more) and `close`. Three at once.
- What came and is not read yet lies in 4,640 bytes for each connection, not in lwIP's six packet buffers: a program that does not read stops only itself.
- `nc` is the first program. It ends its side only with `-N`: Cloudflare takes that for hanging up and sends nothing.
- Emulated calculator: 73,860 bytes of a web page in 15.6 s, the start of the connection included.

## Open questions
- **Room.** The 8 packs have about 1.5 KB left (UPDATES.md). Packs 9 and 10 are allowed only after a release with 8 is stable and installed. Can C code live in an optional part?
- **More upwards:** several shades instead of black and nearly black would carry more in a picture. Does the screenshot keep them exactly?
- **Full-screen programs** cover the strip; in a job the network then fails today (`A84NU.show`).
- **Without a PC:** the bridge should also run on a small computer with a battery, such as a Raspberry Pi with USB host. Not tried. An argument for a small bridge without root.

## Tests that must exist
- A changed frame, and an old frame sent again: refused by a paired PC
- Every old request without a signature: refused once the calculator that is plugged in has signed
- 127.0.0.1, 10.x, 172.16.x, 192.168.x, 169.254.x and the router's own address: refused, also through a name and a redirect
- A Python program that replaces functions of `sudo` or the firewall command: the rules stay
- A wrong signature on index, package and update part: nothing is installed
- ssh: a changed host key is refused

## TLS: decided 2026-12-31
**Only TLS 1.3, one cipher (ChaCha20-Poly1305 with SHA-256), one exchange (X25519).** No TLS 1.2, so not the TLS part of BearSSL. Of 32 sites tried with `openssl s_client`:

| | sites that answer |
|---|---|
| TLS 1.2 with ChaCha20 (what was planned first) | 21 |
| TLS 1.2 with AES-GCM | 26 |
| **TLS 1.3 with ChaCha20 and X25519** | **31** |

The one that did not answer (gnu.org) did not answer to anything. archlinux.org, codeberg.org and stackoverflow.com take 1.3 only. It is also the smaller job: one way through the handshake.

- **The protocol** is a file of ours, as `ssh.c` is: a state machine, bytes in, bytes out, no memory but its own. **The encryption is not ours**: X25519, ChaCha20 and Poly1305 from Monocypher,
  the check of certificates from BearSSL 0.6 (`x509_minimal`, ECDSA with P-256 and P-384, RSA, SHA-256 to SHA-512). Measured, built for the calculator: **20 KB, 3.6 KB of RAM**.
  BearSSL 0.6 has no RSA-PSS, and TLS 1.3 wants it: about half of the sites sign with it. That check has to be written on top of `br_rsa_i31_public` (RFC 8017, 9.1.2), with the test vectors of others.
- **A module of its own, `T`**, about 35 to 40 KB with a second copy of Monocypher's parts. `N` has 12 KB left. It does not know the network: Python carries the encrypted bytes between
  `N` and `T`. What TLS protects is the way through the computer and the internet, not one program on the calculator from another.
- **RAM:** a record can have 16 KB, so about 21 KB while a page loads.
- **Roots:** ISRG X1 and X2, GlobalSign, DigiCert Global G2, USERTrust and Sectigo cover the sites above (check each chain again when the list is made). In the module, so that they are signed and updated with it.
- **The name and the time are checked**, and a wrong clock says that it is the clock. No "continue anyway" at first.
- **Not in it:** client certificates, session tickets, 0-RTT, compression. A HelloRetryRequest is refused with its own message (X25519 is what everybody takes).
- **Steps 1 and 2 are done** (2026-12-31, `native/tlsmod/tls.c`, 4.3 KB of code, 19.2 KB of RAM; `test_tls.py`): the values of RFC 8448, `openssl s_server` with an ECDSA and an RSA certificate, new keys
  in between, 700 KB, changed bits, 30,000 messages against the rules. From the PC, 30 of 30 real sites of the list above answered to it. The certificate is NOT checked yet (`cert.c` is missing), and nothing of
  it is on the calculator.
- **Step 3 is done** (2026-12-31, `cert.c`, `roots.pem` with 16 roots, `bearssl/`; `test_cert.py`): BearSSL not as 0.6 but its commit 7bea48e, because RSA-PSS came after 0.6 (so no check of our own had
  to be written). Wrong name, expired, not valid yet, no clock, unknown root, a false root with a true name, a leaf that signs, short keys, SHA-1, every byte changed: all refused. Wycheproof: 785 RSA-PSS
  vectors all as they should be; of 988 for ECDSA, 8 signatures were taken whose numbers are right but written in an unusual way (harmless here). 38 of 40 real sites are believed; the other two (microsoft.com,
  bing.com) give OpenSSL no answer with this encryption either. **Not checked:** certificates that were called back, and what a certificate is for ("extended key usage").
- **Step 4, the first half, is done** (2026-12-31): the module, letter **L** (T is a pack), `native/tlsmod/tmod.c` and `build.sh`; `time.tls(what, bytearray)` beside `time.net` (`arch84_mod.c` now knows two
  modules); `native/mpflash/tools/test_tlsmod.py`. 40.5 KB in the Archive, 24 KB of memory while it is loaded, 4.6 KB of stack: before each call the interpreter looks whether 5.5 KB are left.
  Tried on an emulated calculator over its own network (a test program, 38 lines): github.com, certificate checked with the real roots, open 2.2 s after the connection, then about 7 KB a second (stopped after 300 KB). The same server under another
  name is refused after a second; en.wikipedia.org opens too, and ends properly. (After a refusal SEC_IN takes nothing any more: whoever carries the bytes has to look at the state, else it never ends.)
  **Missing:** the part in updates and as a package (put it into `net/` with N: updaters that read that list pass over letters they do not know), and a module of Python for the programs.
- The time that certificates are checked with comes from the calculator's clock, and that can come from the computer: a computer that lies about it can only bring back a certificate that has run out.
- **Steps, each with its test:** (1) key schedule and records against the traces of RFC 8448; (2) handshake against `openssl s_server` on the PC, then broken and changed messages by the thousand, with
  the sanitizers; (3) certificates: wrong name, expired, unknown root, wrong signature, each refused; (4) the module `T` and its place in updates (a signed list of its own, as `net/`); (5) curl, then
  lynx, git and pacman.
- Later, for both ssh and TLS: X25519 together with ML-KEM-768, against quantum computers.
