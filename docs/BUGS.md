# Bugs: still open, and fixed

One list for Claude Code and Duet. Whoever finds a bug and doesn't fix it at once writes it here; either one may fix it, the small ones too.
Missing commands and options are not bugs: they go in `CATALOGUE.md`. Bugs from before December 27, 2026 are there too, under "Broken things to fix"; one is still open (a text file without the x right runs as a script).

**How to use it**
- **Add:** run the command on the newest `main` and on real Linux first. Take the next number (now **B120**) and never use one again.
- **Take:** look at the open pull requests and the mailbox (issue 23), then write "Taking B7" in the mailbox. That counts at once, without a merge. If you stop, say so there. For longer work also write **Taken** and the pull request in the line here.
- **Fixed:** the pull request that fixes a bug also moves its line down to "Fixed", with the pull request's number.
- **Not a bug after all:** take the line out and say why in the pull request.

In the examples `f` holds the lines one, two, three, `g` holds x, y, and `u` holds a, b without a newline at its end (`printf 'a\nb' > u`).
All but B16 and B24 were run on December 29, 2026: Arch84 893d77f (B19 to B23: 8269312, from B25 on: 0ddb0d2, B33, B34: 3110edc, B38, B39: 04ab283, from B43 on: December 30, c0eca16, from B49 on: f558c4a, from B74 on: 3ef865e, from B95 on: December 30, 744aa3e, against git 2.43; B103 to B107: December 31, 5137ecd and d2da2bf, against lynx 2.9.0; B110, B111: December 31, 6625931, by hand; B114, B115: January 1, 2027, 4cfb2d2, against GNU units 2.23; B117 to B119: January 2, b288039, against coreutils base64, util-linux cal 2.39 and bash's printf) on the PC against bash 5.2, GNU sed 4.9, coreutils 9.4 and diffutils 3.10.

## Open: loses text or gives wrong answers


## Open: small

- **B11** `sed 3q f nosuch` (q on the last line of a file). Prints f, then complains about nosuch and ends with 2. Linux ends with 0 and never looks at nosuch. `A84CA.py`
- **B12** `sed -i 1d -`. Makes a file called `-` and ends with 0. Linux: `can't read -`, ends with 2. `A84CA.py`
- **B13** `sed -n 'p;$q' u`. Ends without a newline. Linux adds one here, because of the q. `A84CA.py`
- **B14** `cat < f > f`, `tee f < f`, `sort < f > f`. They work on the old text. Linux empties f first, so nothing is left. (The text is safe here; only the result differs.) `A84EX.py`
- **B15** `tail -n 0 f g` and `tail -c 0 f g`. Print the `==>` lines. Linux prints nothing. `A84C6.py`
- **B16** `head -n 1 'a b' g` and the same with `tail`. The header is `==> a b <==`. Newer coreutils (on Arch, not yet 9.4) put quotes around a name with a space: `==> 'a b' <==`. `A84C6.py`
- **B17** `printf '%f\n' 0x10`, also `%e` and `%g`. "invalid number" and 0. Linux: 16.000000. `A84SP.py`
- **B18** `printf '%d\n' 0b11`. "invalid number" and 0. Linux: 3. `A84SP.py`
- **B21** `echo abc | tr a-c '[x*]'`. Prints `[x*`. Linux prints xxx: `[x*]` means as many x as needed. `A84C8.py`
- **B22** `comm f g`, `join` with files that are not sorted. End with 0 and say nothing. Linux says `file 1 is not in sorted order` and ends with 1. `repo/src/coreutils-extra`
- **B23** `: > e; paste -s e`. Prints nothing. Linux prints an empty line. `repo/src/coreutils-extra`
- **B24** `selftest 2`, then `selftest` without a restart. `FAIL v1 -> v2 migration: EXC StorageE`, every time, in the released 0.0.9 too. `selftest` alone or twice passes. Also now and then in a second `selftest` after other commands. Seen in the emulator. The cause: the check loads an old-format save, which needs a large piece of free memory, and by then there is none (`Load fs: out of memory`). No files are touched. Since #59 the self-test should call this LOWMEM; not tried yet. `A84TX.py`
- **B25** `read x <<< 'a\b'` without `-r`. Keeps the `\`. Linux takes it out (`ab`), and one before a space or at the end of a line joins what follows. `A84SB.py`
- **B26** `mapfile a < u`. The last element gets a newline that u doesn't have. Linux: none. `A84SD.py`
- **B27** `wc < f`, `wc -lc < f`. The columns are 7 wide, as from a pipe. Linux makes them as wide as the size of the file: ` 3  3 14`. `A84C3.py`
- **B28** `{ echo new >> f; cat; } < f`. Prints f as it was before, up to 1,024 characters; a bigger file shows the new line. Linux: always. `A84EX.py`
- **B29** `ls nosuch 2> c 2> d`, `echo hi > c >&2`. c stays as it was; only the last one counts. Linux makes it, empty. (`echo > c > d` is refused with a message.) `A84PW.py`, `A84EX.py`
- **B30** `ls 2> c > nodir/x`, `cat 2> c < nosuch`. The shell's own message about the file goes to the screen. Linux writes it into c. `A84EX.py`
- **B31** `cmp -s f nosuch`. Says that nosuch is not there. Linux says nothing with `-s`; both end with 2. `repo/src/diffutils`
- **B32** `printf 'a\tbc' | fold -s -w 9`. Breaks inside the word. Linux breaks after the tab; Arch84 looks for spaces only. `repo/src/coreutils-extra`
- **B33** `for ((i=0; i<$(false; echo 1); i++)); do echo $i; done`. `syntax error near ;`. Linux prints 0: a `;` inside `$( )` doesn't end a part of the `for`. `A84SL.py`
- **B36** `time for i in 1 2; do echo $i; done`. `command not found: for`, and the loop's body runs once. In bash `time` can stand before loops, `{ }`, `( )` and a whole pipe
- **B37** EVOKER 1 with more than 2 MB in files: a loop that writes more ends with `out of memory` (emulator, December 29). Saving works afterwards. The numbers of a file's lists take 4 bytes each in memory, some 4,500 of them there

- **B38** `sleep 100 &`, then `x=$(echo q & wait)` or `(true & wait)`. The `wait` inside also waits for the job of the prompt, here 100 s. In bash it waits only for the jobs started inside. `A84PJ.py`
- **B39** `(sleep 1 &)` at the prompt prints `[1] 101`, and `jobs` lists it afterwards. bash prints nothing: a subshell's jobs are its own (pipes and `$( )` do this since #70). `A84PJ.py`, `A84SX.py`
- **B42** With EVOKER 1 a second job often does not start after other commands: `sleep 3 & sleep 3 &`, the second time: `ash: out of memory`, with 67 KB free, but not 20 KB in one piece. Then `$!` is still the first job, so `wait $!` waits for that one. Unloading the commands and collecting before a second try does not help (tried 2026-12-30): find what stays in the middle. EVOKER 2 has 330 KB free. `A84PJ.py`
- **B44** `printf 'a\tb\r\x01\n' | cat -A`. Prints the tab and the others as they are, with only the `$`. Linux: `a^Ib^M^A$`: `-A` is `-vET`. (`-T` and `-v` alone are refused with a message.) `A84C8.py`
- **B45** `printf '%u\n' -1`. Prints -1. Linux: 18446744073709551615 (and -5: 18446744073709551611). `A84SP.py`
- **B46** `grep -r one .`. The names come without `./`: `y:one`, `d/x:one`. Linux: `./y:one`. With no folder (`grep -r one`) or `grep -r one d` both print the names as Arch84 does. `A84GP.py`
- **B47** cc: `printf("%hhd %hd\n", 300, 70000)` prints `300 70000`; gcc: `44 4464` (the `h` is left out). Also: `0b11` is "invalid or too large number" (gcc takes it), and `int (*f)(const char *) = puts;` says `'puts' undeclared`: what the machine does itself (`SYS` in cc.py) can't be taken as a pointer. `native/mpflash/port/arch84_cvm.c`, `repo/cc/cc.py`
- **B48** Timers: `OnCalendar=quarterly` and `semiannually` are "not a time I know"; systemd 255 knows them (`*-01,04,07,10-01 00:00:00`, `*-01,07-01 00:00:00`). And `OnCalendar=17:00 9:00` is taken as 9:00, where systemd refuses it. All else of `OnCalendar=` tried gave the same times as `systemd-analyze calendar` (27 forms). `A84TM.py`
- **B55** `x=; echo ${x/*/T}`. Prints an empty line. Linux: T, a pattern that fits nothing at all fits an empty value. `A84SV.py`
- **B56** `x=abcdef; echo ${x:1?2:3}`: `syntax error in expression`, Linux: `cdef` (a `:` of a `? :` doesn't end the start). And `${x:4:-3}` prints nothing, where Linux says `substring expression < 0`. `A84SV.py`
- **B57** `echo ${!#}` (the last argument) and `n='a[@]'; echo ${!n}` are errors, and `"${!ab@}"` is one word (Linux: one for each name). `"${y:-"$@"}"` is one word too (Linux: one for each argument); without the outer quotes it is right. `A84SV.py`, `A84SD.py`
- **B58** `(echo ${y:?no}); echo $?`. Prints 2. Linux: 1. `A84SV.py`
- **B61** `x=b,c; echo {a,$x}`. Prints `a b c`. Linux: `a b,c`, a comma out of a variable doesn't cut. (`{$a..$b}` counts here, on Linux it doesn't; that one may stay.) `A84PW.py`, `A84SG.py`
- **B62** `x=a-c!b; echo ${x//[a\-c]/_} ${x//[\!a]/_}`. Prints `_-_!_ a____`. Linux: `___!b _-c_b`: with a `\` or in quotes, a `-` in `[ ]` is no range and a `!` no "not". Also in `case` and `[[ ]]`. `A84SX.py`
- **B65** After Arch84 switched off by itself (or 2ND + ON), TI's home screen takes the first key as with 2ND (`set_second` in EVOKER's `runtime.S`). With the
  bridge on a cable that does not charge that is its keepalive key, X: TI's LINK page opens. Better: the bridge presses only when Arch84 is on the screen.
- **B74** `ln -s f l; sed -i 1d l`. Changes f, and l stays a link. Linux makes l a file of its own and leaves f alone (without `--follow-symlinks`). `A84CA.py`
- **B75** `rm f/` removes the file f, and `touch x/` makes x. Linux: `Not a directory`, ends with 1. The same for `mv l/ x` with a link l. `A84CG.py`, `A84CD.py`
- **B76** `split -l 1` with more than 676 pieces: after `zzz` comes `z{a`. Linux goes on with `zzaaa`. And `split -l 0 f` makes one piece; Linux: `invalid number of lines`. `repo/src/coreutils-extra`
- **B77** `fold -w 0 f` never ends (hold CLEAR). Linux: `invalid number of columns`. `repo/src/coreutils-extra`
- **B78** `mktemp x.XXXX`. Leaves the pattern out and makes `/tmp/tmp...`. Linux makes `x.` and four letters here. `repo/src/coreutils-extra`
- **B79** `cp -v f x`, `mv -v f x`. Name the whole path (`'f' -> '/home/evo/x'`). Linux: `'f' -> 'x'`. `A84CG.py`
- **B80** `expr a '|' 3 % 0`. "division by zero". Linux prints a: what stands after `|` doesn't count then. `A84C9.py`
- **B81** `sort -k2,3b`. The `b` after the second number also skips the spaces at the start of the key. Linux: only at its end. `A84SO.py`
- **B82** `find d -name k -quit`. Prints d/k. Linux prints nothing: `-quit` is an action, so there is no `-print` of its own. `A84FD.py`
- **B83** `echo x | xargs nosuch`. Ends with 123, and with `-n1` tries again for each argument. Linux ends with 127 at the first one. `A84SP.py`
- **B84** `[ '!' = x ]`. `unknown operator: =`, ends with 2. Linux: 1 (three words are a comparison first). `A84C9.py`
- **B85** `printf 'a b\nb a\n' | tsort`. Only says that there is a loop. Linux prints a and b as well. `repo/src/coreutils-extra`
- **B86** `rm -f ''` complains and ends with 1 (Linux: silent, 0), `mkdir -p ''` ends with 0 (Linux: 1), `realpath ''` prints the current folder (Linux: an error). `A84CG.py`, `repo/src/coreutils-extra`
- **B87** `ls m d f`. Keeps the order as typed, with no empty line between two folders. Linux sorts the names and puts an empty line there (also with `-R`). `A84CD.py`, `A84MD.py`
- **B88** `cp -r . m` with m in the current folder. Copies nothing and says so. Linux copies the rest, then says that m can't go into itself. `A84CG.py`
- **B89** `echo b.b | grep -ow '\w\.*'`. Prints one b. Linux prints two: when the longest match is no whole word, it tries a shorter one from the same place. `A84GP.py`
- **B95** `git merge b` when an untracked file is in the way. Prints `Updating ...` and `Fast-forward` before the error, as if it had worked. The real git prints the error first and no `Fast-forward`. (Nothing is lost.) `repo/src/git`
- **B96** `git clean -fdx`. Leaves the files that `.gitignore` names and says nothing; the real git removes them (`-x`). And `git status -s --ignored` doesn't list them with `!!`. `repo/src/git`
- **B97** `git commit --amend` of the first commit. Says `[main (root-commit) 42795e4]`; the real git: `[main 42795e4]`. `repo/src/git`
- **B98** `git checkout v1; git status`. `HEAD detached at fc47190`; the real git names the tag: `HEAD detached at v1`. `repo/src/git`
- **B99** `git commit -am x` while a merge has a conflict. Refused: `Committing is not possible because you have unmerged files`. The real git takes the files as they are, with the `<<<<<<<` lines, and commits. Ours is the safer one; maybe keep it and only say what to do. `repo/src/git`
- **B100** `uninstall` of an encrypted calculator with 752 records: listing them took 19 minutes on an emulated one, and the backup then asks for all of them again. The names are asked one by one, four sides
  each. The calculator says nothing meanwhile. `saves()` in `tools/a84native.py`
- **B101** The same `uninstall` says "not made by Arch84, stays: A84KA", but that record is ours and on the list to delete: the search for programs finds it by the same name. `remove()` in `tools/a84uninstall.py`
- **B103** `<noscript>` and `<select>` in a page. lynx leaves out what they hold; real lynx shows it (`Turn on JavaScript, or read the text version`, and the chosen option as `[Two]`). Both the bridge (`GONE` in `tools/a84web.py`) and the calculator (`SKIP` in `repo/src/lynx`) drop them, so this may be on purpose.
- **B105** `<ol><li>first<li>second</ol>`. lynx shows `* first`, `* second`; real lynx numbers them: `1. first`, `2. second`, so "step 3" in a page can't be found. `repo/src/lynx`
- **B106** `x<sup>2</sup>`, `H<sub>2</sub>O`. lynx shows `x2` and `H2O`; real lynx `x^2` and `H[2]O`. The bridge drops both tags (`DROP` in `tools/a84web.py`), so the calculator can't tell
- **B107** `Type: <textarea>hello</textarea><button>Send</button> now`. lynx shows `Type: helloSend now`, the two run together; real lynx: `hello____`, `(BUTTON) Send`. The bridge drops `<button>`; the calculator puts nothing between them
- **B108** EVOKER 1, after another program was used: `formulas ohm` (or `table` from `chem`), CLEAR, then `sudo pacman -Sy stats`: `error: out of memory`, also when `ash` tries again, with 57 KB free. Right after a start (68 KB free) it installs. Emulator, December 31, main fb780b1. Perhaps the same as B42: no large piece left. `A84PC.py`
- **B110** `formulas sines a=5 A=30 b=3`. Gives `B = 17.4576 or 162.5424`, but with A = 30 the second can't be: the angles of a triangle add up to 180. (`a=3 A=30 b=5` has two right answers, 56.4 and 123.6.) A note on the sheet can't say this yet. `repo/src/formulas`
- **B111** `formulas ideal P=100 V=2 T='-300 C'`. Takes -26.85 K and answers `n = -0.8959333 mol`. Colder than 0 K can't be; better refuse it, as with `T='-300 K'`. `repo/src/formulas`
- **B114** `calc deg`, then `calc 'tan(90)'`. Answers `1.633123935e+16`, and `tan(270)` `5.443746451e+15`. There is no tangent of 90 degrees: the TI-84 says ERR:DOMAIN. (`cos 90` is 0 already: the answer is rounded in degrees.) `repo/src/calc`
- **B115** `units '4.18 J/g K'`. Answers `4180 m^2 K/s^2`: the `/` divides by g alone. GNU units divides by all that follows up to the next `/` or `*`: `4180 m^2/(K s^2)`, as in physics, where J/kg K is joule per kilogram and kelvin. But ours also lets `units '9.81 m/s^2 2 s' m/s` give 19.62, which GNU refuses. Converting both ways (`units '4.18 J/g K' 'J/kg K'`) gives the right number either way; only the unit shown alone, and mixed forms like `'10 m/2 s' m/s`, differ. Decide which rule to keep. `repo/src/units`
- **B117** `printf 'x\ay\by'` prints `xyy`: `\a` and `\b` are left out. And `printf 'x\fy\vz'`, also `\E`, keep the `\` and the letter. bash writes the control characters themselves (7, 8, 12, 11, 27), so a file made this way differs. The same in `printf %b`, `echo -e` and `$'...'`. `A84SP.py`
- **B118** `` sed 's/\`/^/' `` and `sed "s/\\'/\$/"`. Change nothing. In GNU sed they are the start and the end of the text (`^abc`, `abc$`); ours doesn't know them, so they match nothing. `A84RE.py`
- **B119** `echo 'b25lCg' | base64 -d` (the `==` at the end missing). Prints `one` and ends with 0. coreutils prints `one` too, then `base64: invalid input`, and ends with 1. Also `cal 9 1752` shows a whole September; util-linux leaves out the 3rd to the 13th, as when Britain changed its calendar (that one may stay). `repo/src/hashsums`, `repo/src/util-linux-extra`

Left alone on purpose: `echo {A..z}` (bash drops the `\` in it) and `{{a..c}..5}`.

## Fixed

Newest first. "Before" is what Arch84 did.

- [#PRNUM](https://github.com/doopydoop364/Arch84/pull/PRNUM) B116: in search patterns `\s` and `\S` matched nothing: `grep -c '\s' f` said 0, `sed 's/\s\+/_/g'` and `sed -E 's/(\S+) (\S+)/\2 \1/'` changed nothing, also in awk and `[[ =~ ]]`. Now they are white space and the rest, as in GNU. `[[:space:]]` also takes `\r`, `\n`, `\v` and `\f` now, so `grep '[[:space:]]$'` finds a Windows line. **Wrong answer.**
- [#181](https://github.com/doopydoop364/Arch84/pull/181) B113: a `!` or `%` after a function's brackets went inside them: `calc 'sqrt(16)!'` answered 4574143.623, the root of 16!, not 24, and `calc 'sqrt(4)%'` 0.2, not 0.02. **Wrong answer.** (calc 1.4)
- [#180](https://github.com/doopydoop364/Arch84/pull/180) B112: the example sheet of `formulas -n` answered `n = -0.1` for compound interest (`A=2000 P=1000 r=0.05 t=10`) and `R2 = -100 ohm` for resistors in parallel (`R=100 R1=50`). Now they say `No n > 0 fits: -0.1`, `No R2 > 0 fits: -100`. A sheet made before stays as it is. **Wrong answer.** (formulas 1.2)
- [#179](https://github.com/doopydoop364/Arch84/pull/179) B109: `formulas heat m=10 c=4.18 dT='5 C'` answered 11626.67 J, not 209 J: a value in C for a letter in K was always a temperature, 5 C = 278.15 K, also for a change (`dT`, `deltaT`), where 5 C is 5 K. **Wrong answer.** (formulas 1.1)
- [#172](https://github.com/doopydoop364/Arch84/pull/172) B104: lynx showed named letters as typed: `Espa&ntilde;a`, `gar&ccedil;on`, `&frac12;`. Now all from `&nbsp;` to `&yuml;` and a few signs (`&le;`, `&ne;`) are known; letters the font lacks lose their accent (`Espana`), as with `&eacute;` before. (lynx 1.3)
- [#171](https://github.com/doopydoop364/Arch84/pull/171) B102: lynx lost the text after a `<` that starts no tag: `<p>If a < b and c > d then</p>` showed `If a d then`, `1<2 and 3 > 2` showed `1 2`. And a `>` in a quoted value (`<img alt="1 > 0">`) ended the tag there. **Lost text.** (lynx 1.2)
- [#146](https://github.com/doopydoop364/Arch84/pull/146) B94: on a branch where `a` is a folder, `git switch main` (where `a` is a file) said that an untracked file a would be overwritten, and stayed. Now it switches, as the real git; only untracked files in the folder stop it. (git 2.3)
- [#144](https://github.com/doopydoop364/Arch84/pull/144) B93: `git rm -r d` said that d matched no files, and `git rm a nosuch` removed a from the folder before it stopped at nosuch. Now `-r` works, and nothing goes while one name is wrong or has changes. (git 2.2)
- [#143](https://github.com/doopydoop364/Arch84/pull/143) B92: commits made on a detached HEAD were left behind without a word. Now `git switch` names them with their ids, as the real git: "Warning: you are leaving 2 commits behind". (git 2.1)
- [#142](https://github.com/doopydoop364/Arch84/pull/142) B91: since #111, `cp -n x/f y/f m` stopped at the second f with "will not overwrite just-created". `-n`, `-u` and a "no" to `-i` skip it now, as on Linux; the same for `mv -n`.
- [#126](https://github.com/doopydoop364/Arch84/pull/126) B73: `printf -- '-x\n'` printed `--` and left the rest out. The `--` ends the options now, as in bash.
- [#125](https://github.com/doopydoop364/Arch84/pull/125) B71: `grep -vf p f` with an empty file p showed nothing. Without patterns nothing matches, so `-v` shows every line and `-L` lists the file.
- [#124](https://github.com/doopydoop364/Arch84/pull/124) B70: `printf '"a b" c' | xargs -n1` gave `"a`, `b"` and `c`: quotes and `\` were plain text. And `xargs -r` ran the command once with no input. Both as on Linux now. A name like `it's` needs quotes, there too.
- [#123](https://github.com/doopydoop364/Arch84/pull/123) B69: `cp -r d/. m` made `m/d`, and `cp -r . ../m` a folder with the name of the current one. Now what is in d goes into m. `mv d/. m` is refused, as on Linux.
- [#121](https://github.com/doopydoop364/Arch84/pull/121) B68: `[ -d "$X" ]` was true with an empty X: an empty name was taken for the current folder, also by `ls`, `find`, `du`, `readlink -f` and `chmod`. Now it is no file.
- [#120](https://github.com/doopydoop364/Arch84/pull/120) B72: `join -a1 -a2` left out the lines that only the first file has: only the last `-a` counted. The same for `-v1 -v2`. (coreutils-extra 1.6)
- [#117](https://github.com/doopydoop364/Arch84/pull/117) B67: `truncate -s +3 f` cut f to 3 characters. `+ - < > / %` and K, M count now, and a wrong size is refused with a message. (coreutils-extra 1.5) **Lost text.**
- [#115](https://github.com/doopydoop364/Arch84/pull/115) B66: `sort -o f nosuch` emptied f, and `sort f nosuch -o f` went on without the missing file. Now sort ends with 2 before it writes. **Lost text.**
- [#111](https://github.com/doopydoop364/Arch84/pull/111) B90: (called B65 in the pull request; that number was taken) `mv a/x b/x dir` put the second x over the first one, which was then gone. Now the second is refused, as on Linux; the same for `cp`. **Lost text.**
- [#108](https://github.com/doopydoop364/Arch84/pull/108) B54: `p='a\*'; case 'a*' in $p) echo y;; esac`, `[[ 'a*' == $p ]]` and `${x#$p}` found nothing: the `\` was looked for in the text. Now it makes the next character a plain one, as in bash; in `"$p"` it is a `\`.
- [#107](https://github.com/doopydoop364/Arch84/pull/107) B53: `set -u; echo ${x#a} ${#x} ${x/a/b} ${x:1}` with no x gave empty text and 0. Now the shell stops with `x: unbound variable`, as for `$x`. And `${RANDOM:0:1}`, `${#RANDOM}`, `${SECONDS%5}` were empty or 0; they work now.
- [#105](https://github.com/doopydoop364/Arch84/pull/105) B49: `IFS=,; echo "$*"` and `"${a[*]}"` joined with a space, and `$x` and `$( )` were always cut at spaces, tabs and new lines, whatever IFS said: `x=a:b; IFS=:; for i in $x` went round once, and `IFS=$'\n'` didn't keep the lines of `$(cat f)` whole. Now both go by IFS, as in bash, and `$IFS` itself has its usual value from the start (for `OLD=$IFS`).
- [#104](https://github.com/doopydoop364/Arch84/pull/104) B52: quotes inside `${X:-...}`. `for i in ${y:-"a b" c}` went round three times, and `${1+"$@"}` cut every argument at its spaces; now quoted text stays together, also an empty `""`. Inside `"${y:-'x'}"` the `'` and most `\` are plain, as in bash. And `$'\n'` works in there: `${x//$'\n'/ }` changed nothing.
- [#101](https://github.com/doopydoop364/Arch84/pull/101) B51: `x=hello; echo ${x^^[lo]} ${x^e} ${x,,L}` left the pattern out and changed every letter (or the first). Now only what fits it, as in bash: `heLLO hello hello`.
- [#99](https://github.com/doopydoop364/Arch84/pull/99) B50: `x=abc; echo ${x/b/[&]}` printed `a[&]c`. An `&` in the new text is now what was found: `a[b]c`. `\&` and `"&"` are a plain one, as in bash 5.2. So for a text from elsewhere write `"${x/b/"$new"}"`, there too.
- [#97](https://github.com/doopydoop364/Arch84/pull/97) B59: `x='{"a":1,"b":2}'; echo $x` printed `"a":1 "b":2`, and `x='{1..3}'` counted. Braces out of a variable or `$( )` now stay as they are, as in bash.
- [#96](https://github.com/doopydoop364/Arch84/pull/96) B60: `set -- a uname; x="$@"` ran `uname` with x set to `a`, and left x empty: only the first argument went into x, the next one was taken as a command. The same for `x="${a[@]}"`. Now x is all of them with a space between, as in bash.
- [#103](https://github.com/doopydoop364/Arch84/pull/103) B64: `plot3d 'e^(-x^2-y^2)'` showed a hill without its top, cut at 0.2 of 1.
- [#98](https://github.com/doopydoop364/Arch84/pull/98) B63: what `~/.profile` and `~/.ashrc` print was scrolled away by the greeting. And with a second user they ran as root.
- [#93](https://github.com/doopydoop364/Arch84/pull/93) B41: `pacman -S` with a full Archive kept the download, so the next try had even less room, and did not say what helps.
- [#92](https://github.com/doopydoop364/Arch84/pull/92) B43: `x=a/b/c; echo ${x/\//_} ${x//\//_}` printed `a/b/c a/b/c`: the first `/` ended the pattern, also after a `\`, in quotes and in `$( )` (there it was an error). Now `a_b/c a_b_c`, and `${x////_}` works too, as in bash.
- [#91](https://github.com/doopydoop364/Arch84/pull/91) B40: `fsck` after `pacman -S` reported `leftover file lists`: what the download had used, which the next save empties by itself.
- [#90](https://github.com/doopydoop364/Arch84/pull/90) `${x/#a/X}` and `${x/%c/X}` changed nothing: `f=a.txt; echo ${f/%.txt/.md}` printed `a.txt`. Now `#` ties the pattern to the start and `%` to the end, as in bash, also for each element of `${a[@]/#a/X}` and `$@`; `${x/#/P}` puts P in front.
- [#70](https://github.com/doopydoop364/Arch84/pull/70) `x=$(echo q & wait)`, `{ echo a & wait; } | cat` and `for i in 1 2 3; do echo $i & done | sort` gave nothing: the job's output waited for `fg`. Now a job writes into the pipe or `$( )` that started it, which waits for it, as in bash. Its errors go where the others' do, also into a file (`{ ls nosuch & wait; } 2> e`).
- [#66](https://github.com/doopydoop364/Arch84/pull/66) B35: a loop that writes many files above 4 KB ended with `out of memory` after about 25 on EVOKER 1. Each kept its last 2 KB in memory until the next save; now all together may take 13,000 characters.
- [#62](https://github.com/doopydoop364/Arch84/pull/62) `false; true | echo $?` printed 0. `$?` in a later part of a pipe is the one from before the pipe: 1.
- [#60](https://github.com/doopydoop364/Arch84/pull/60) `set -e` (also `trap ... ERR`) with more than plain commands: a script went on after `(exit 3)`, `true | (exit 3)` or `((0))`, and stopped at `{ false; } || echo n`. Now what stands before `||` or `&&`, after `!` or in the test of an `if` or `while` may fail, however deep. Also: `! exit 3` didn't leave, and `set -e` in a part of a pipe stayed on.
- [#58](https://github.com/doopydoop364/Arch84/pull/58) `(exit 3)`, `echo $(exit 3)` or `exit | cat` at the prompt closed Arch84. In a script, `exit`, `return` or `break` in a pipe ended all of it (`seq 3 | while read x; do exit 4; done; echo $?`). Now only the subshell ends, as in bash.
- [#57](https://github.com/doopydoop364/Arch84/pull/57) `sed -in 's/a/b/' f` was read as `-i -n` and left f empty. On Linux what follows the `-i` is a suffix: f is changed and the old text stays in `fn`. So `sed -i.bak` works now too. **Lost text.**
- [#56](https://github.com/doopydoop364/Arch84/pull/56) `false; echo $(true) $?` printed 1: the command in `$( )` sets `$?` at once. And `$?` was 0 at the start of a `for`, a function and an `else`, where bash still has the status from before (`if (exit 3); then :; else echo $?; fi`).
- [#54](https://github.com/doopydoop364/Arch84/pull/54) `sed '1i\  x'` lost the spaces before x. Also in the text of `a`, `i` and `c`: `\t` and `\n` stayed as typed, a line that ends with `\` didn't go on, and `sed '$a\'` (adds a missing last newline) was an error.
- [#53](https://github.com/doopydoop364/Arch84/pull/53) `sed -s` took all files as one, `sed '0,/two/d'` deleted nothing, and `sed '2,9c T'` printed T though the file ends before line 9. Also `2d;2,4p`: a range whose first line was passed over never began.
- [#51](https://github.com/doopydoop364/Arch84/pull/51) `split`, `fold` and `expand` added a newline to a last line without one, so the pieces of `split -l` didn't make the file again. `tac` did too; now `tac u` prints `ba`, as on Linux.
- [#50](https://github.com/doopydoop364/Arch84/pull/50) `diff` called two files the same when they differ only in the newline at the end. Now it shows `\ No newline at end of file`, so `patch` can use it.
- [#48](https://github.com/doopydoop364/Arch84/pull/48) `ls nosuch 2>&1 > c` put the error text into c. The order counts now, as on Linux. Also `cmd > c |& cat`, where c got only half of it.
- [#47](https://github.com/doopydoop364/Arch84/pull/47) `{ cat; cat; } < f` and `while read x; do cat; done < f` gave the same lines again to each command. Now what was read is gone; `head`, `sed q`, `grep -m` and `mapfile -n` leave the rest, as on Linux. The same for what is typed: `cat > a; cat > b` on one line wrote the first text into both.
- [#46](https://github.com/doopydoop364/Arch84/pull/46) `while read x` ran once more for a last line without a newline. `read` now ends with 1 there, and still fills x.
- [#38](https://github.com/doopydoop364/Arch84/pull/38) 2ND, then ON at the prompt froze Arch84, and what wasn't saved was lost. Now it saves and ends. Tried in the emulator only.
- [#42](https://github.com/doopydoop364/Arch84/pull/42) `tail`, `tr` and `rev` added a newline to a last line without one, so `tail u > c` gave a different file.
- [#36](https://github.com/doopydoop364/Arch84/pull/36) With a name of your own from `archinstall`, `passwd` and `useradd` locked you out of `sudo` (never in a release).
- [#35](https://github.com/doopydoop364/Arch84/pull/35) `head -n -0` and `head -c -0` printed nothing instead of the whole file.
- [#34](https://github.com/doopydoop364/Arch84/pull/34) `cat f >> f` doubled the file. Now cat refuses, as the real one does.
- [#32](https://github.com/doopydoop364/Arch84/pull/32) `sed -i 2q f g` also cut g. **Lost text.**
- [#22](https://github.com/doopydoop364/Arch84/pull/22) `release_check.py --stable` was done before the site offered the new version, and the charging screen was taken for Arch84.
- [#21](https://github.com/doopydoop364/Arch84/pull/21) `evoemu.sh DIR install` stopped on slow PCs: a USB request that came too early broke the link.
- [#20](https://github.com/doopydoop364/Arch84/pull/20) `head` added a newline to a last line without one.
- [#19](https://github.com/doopydoop364/Arch84/pull/19) `sed` did too, and `sed -i` wrote it into the file.
- [#18](https://github.com/doopydoop364/Arch84/pull/18) `cat` and `tee` did too, so `cat a b > c` gave a different file.
- [#17](https://github.com/doopydoop364/Arch84/pull/17) `false; case a in a) echo $?;; esac` printed 0 instead of 1.
- [#16](https://github.com/doopydoop364/Arch84/pull/16) `echo $(case b in b) echo q;; esac)` was a syntax error.
- [#14](https://github.com/doopydoop364/Arch84/pull/14) `;&` and `;;&` in `case` were syntax errors.
- [#13](https://github.com/doopydoop364/Arch84/pull/13) A damaged newest backup on the PC stopped every new automatic one.
- [#12](https://github.com/doopydoop364/Arch84/pull/12) `wc -l` counted a last line without a newline.
- [#11](https://github.com/doopydoop364/Arch84/pull/11) `printf '%d' 010` printed 10 instead of 8, and `-0x1f` was an error.
- [#8](https://github.com/doopydoop364/Arch84/pull/8) `echo {a..5}` printed a row of signs instead of staying as typed.
- [#7](https://github.com/doopydoop364/Arch84/pull/7) `echo {08..11}` lost the zeros in front.
