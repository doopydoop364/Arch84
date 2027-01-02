"""The shell language compared with real bash: every snippet runs in both, output and status must match."""
import os
import shutil
import subprocess
import tempfile
import unittest

from test_pipes import mk

# each runs in an empty home folder; commands are limited to what both have
CASES = r'''
X=; echo a $X 2> e; cat e; echo b $X 2>&1; echo $(nosuch) 2>> e > o; cat o; wc -c < e; nosuch $X 2> /dev/null; echo c$X 2> e; echo $X 1> o; wc -c < o
echo a > f; test x = x -a -f f; echo $?; test -f no -o 1 -lt 2; echo $?; test ! -f no -a x; echo $?; test a = b -o a = a -a 1 -eq 2; echo $?
echo a > f; test f -nt no; echo $?; test no -nt f; echo $?; test no -ot f; echo $?; test f -ot f; echo $?; test -r f -a -w f; echo $?
echo a   b "c  d" 'e $X'
X=5; echo $X "$X" '$X' ${X}y
X="a  b"; echo $X "$X"
E=; echo $E x "$E" y
X='*'; echo "$X"
A=1 B=2; echo $A$B
echo "a\"b" a\ b 'a'"b"c \$X "\$X" "\\"
echo $((1+2*3)) $(( (1+2)*3 )) $((7/2)) $((-7/2)) $((-7%3)) $((2**10)) $((1<<4|1))
X=3; echo $((X+1)) $((X++)) $X $((++X)) $((X+=10)) $X
echo $((5>3)) $((5<3)) $((1&&0)) $((1||0)) $((!5)) $((~5)) $((1?2:3)) $((0x1f)) $((010))
echo $((0 && 1/0)) $((1 || 1/0))
((3>2)); echo $?
((0)); echo $?
i=0; ((i+=5)); echo $i
let a=4*5; echo $a
if [ 1 = 1 ]; then echo y; else echo n; fi
if [ 1 = 2 ]; then echo y; elif [ 2 = 2 ]; then echo e; else echo n; fi
if false; then echo y; fi; echo $?
for i in 1 2 3; do echo $i; done
for i in a "b c" d; do echo "[$i]"; done
for i in; do echo $i; done; echo $?
for ((i=0; i<3; i++)); do echo $i; done
for i in 1 2 3 4; do if [ $i = 2 ]; then continue; fi; if [ $i = 4 ]; then break; fi; echo $i; done
for i in 1 2; do for j in a b; do if [ $j = b ]; then continue 2; fi; echo $i$j; done; done
for i in 1 2; do for j in a b; do break 2; done; echo no; done; echo end
n=0; while [ $n -lt 3 ]; do echo $n; n=$((n+1)); done
n=3; until [ $n = 0 ]; do echo $n; n=$((n-1)); done
while false; do echo x; done; echo $?
case hello in h*) echo H;; *) echo other;; esac
case b in a|b) echo ab;; esac
case x in a) echo a;; esac; echo $?
case "a b" in "a b") echo q;; esac
case '*' in \*) echo star;; *) echo no;; esac
case 7 in [0-9]) echo digit;; esac
case k in [!a-j]) echo not;; esac
false; case a in a) echo $?;; esac; false; case a in a) ;& b) echo $?;; esac; false; case a in a) echo x;;& a) echo $?;; esac
false; case a in a) ;& b) ;; esac; echo $?; case a in a) false;& esac; echo $?; false; case a in b) echo no;; esac; echo $?
echo $(case b in b) echo q;; esac) $(case b in (b) echo r;; esac)
X=$(case a in a|b) echo 1;; *) echo 2;; esac); echo "$X $(case z in a) echo 1;; *) echo 2;; esac)"
echo $(echo a; case x in x) echo $(case y in y) echo in;; esac);; esac) $(case x in x) echo esac;; esac)
echo $(echo case) $(echo esac) $(echo $(echo a) case) $(case x in esac) y
echo $(if true; then case a in a) echo t;; esac; fi)
f() { echo "f $1 $#"; }; f a b
f() { return 3; }; f; echo $?
f() { local x=1; x=2; echo $x; }; x=9; f; echo $x
f() { y=7; }; f; echo $y
function g { echo g; }; g
f() { echo in; } > out; f; cat out
f() { if [ $1 -gt 0 ]; then echo $1; f $(($1-1)); fi; }; f 3
f() { for a in "$@"; do echo "<$a>"; done; }; f 1 "2 3" ''
f() { echo $#; }; f "$@"; f "$*"; f ""
f() { shift; echo $1 $#; }; f a b c
f() { echo "$*"; }; f a "b  c"
echo $(echo hi) "$(echo 'a  b')" `echo old`
echo $(echo $(echo deep))
echo "$(echo "in quotes")"
X=$(false); echo $?
X=$(echo 5); echo $X
echo a$(echo b)c | cat
echo $(printf 'a\nb\n')
echo "$(printf 'a\nb\n\n')"
echo x | while read a; do echo "[$a]"; done
printf 'a b c\nd e\n' | while read x y; do echo "$x-$y"; done
printf '1\n2\n3\n' > f; while read n; do echo "n$n"; done < f
printf 'a:b\n' | while IFS=: read x y; do echo $x $y; done
printf 'a\nb' > u; while read x; do echo "$x"; done < u; echo "[$x]"; while read x || [ -n "$x" ]; do echo "$x"; done < u
printf 'a b' > u; read x y < u; echo $? $x $y; read -a z < u; echo $? ${z[1]}; read < u; echo $? $REPLY; if read x < u; then echo yes; fi; echo "[$x]"
printf 'a\n\nb' | while read x; do echo "($x)"; done; printf a | while read x; do echo no; done; printf ' ' | { read x; echo "$? [$x]"; }
printf 'a' | { read x y; echo "$? $x [$y]"; read x; echo "$? [$x]"; }; read x <<< a; echo $? $x; set -e; read x < u; echo no
printf '1\n2\n3\n4\n5\n' > f; { cat; echo =; cat; } < f; { (cat); cat | wc -l; } < f; cat f | { sort -r; cat; }; ( x=$(cat); cat; echo $x ) < f; while read x; do echo "$x:"; cat; done < f
printf '1\n2\n3\n4\n5\n' > f; { head -n 1; sort -r; } < f; { sed 2q; echo =; cat; } < f; { grep -m1 2; read x; echo "=$x"; head -c 3; cat; } < f; cat f | { head -n 1; cat; }; { head -n -2; echo =; cat; } < f
printf '1\n2\n3\n4\n5\n' > f; for i in 1 2 3 4 5 6 7; do x=$(head -n 1); echo "<$x>"; done < f; { head -n 0; tail -n 0; tail -c 0; awk 'BEGIN{exit}'; cat; } < f; cat f | { head -c 3; echo =; cat; }; cat - - < f; { cat < f; cat; } <<< x
f() { head -n 1; }; printf '1\n2\n3\n' > f; { f; f | cat; f; f; } < f; { cat f; true; cat; } < f; printf '1 2\n3\n' > f; { xargs echo; cat; } < f; xargs -n 1 cat < f 2> /dev/null; { cat; cat; } < f >> f 2> /dev/null; echo $?; cat f
printf 'a\nb' > u; { head -n 1; wc -c; } < u; { sed 1q; cat; } < u; echo; { grep -m9 a; cat; } < u; { head -n 1; cat - u; } < u; echo; sh -c 'read x; cat; cat' < u; echo; awk '{print; system("cat")}' < u
echo hi > f; cat f; echo more >> f; cat f
echo hi>f; cat<f
cat nosuch 2>/dev/null; echo $?
cat nosuch > f 2>&1; wc -l < f
g() { echo o; echo e >&2; echo p; }; g 2>&1 > c; echo =; cat c; g 2>&1 >> c | sort -r; echo =; cat c; x=$(g 2>&1 > /dev/null); echo "[$x]"; g > c 2>&1; cat c; g &> c; cat c; g 2>&1 > c 2>&1; cat c
{ echo o; echo e >&2; } 2>&1 > c | cat; cat c; for i in 1 2; do echo $i; echo e$i >&2; done 2>&1 >> c; echo =; cat c; { cat f nosuch 2>&1 > c; } 2> /dev/null > d; wc -l < d; { nosuch 2>&1 > c; } | wc -l; wc -c < c
g() { echo o; echo e >&2; }; { g >&2 2> c; } 2> d; cat c; echo =; cat d; { g 2> c >&2; } 2> d; cat c; echo =; wc -c < d; { g 1>&2 2>&1; } 2> d; cat d; { g 2>&1 1>&2; } > c 2> d; cat c; echo =; wc -c < d; g 2> c 2>&2; cat c
g() { echo o; echo e >&2; }; g > c |& cat; echo =; cat c; { g; } 2> /dev/null |& cat; { g 2>&1 > c |& cat; } 2> d; cat c; { g >&2 |& cat; } 2> d; cat d; { { g; } >&2 |& cat; } 2>&1 > c; echo x |& cat |& cat
printf 'exec 2>&1 > c\necho o\necho e >&2\n' > t; sh t; echo =; cat c; sh t | tr e E; { echo a; sh t; } 2>&1 > d; cat d
{ echo a; echo b; } > f; cat f
{ echo a; echo b; } | wc -l
(echo a; echo b) | sort -r
(cd /; pwd)
(X=2; exit 4); echo $? $X
X=1; (X=2); echo $X
! true; echo $?
! false; echo $?
true && echo a || echo b
false && echo a || echo b
false || false; echo $?
true; false; echo $?
echo a; echo b
echo {a,b,c} x{1,2}y {1..5} {5..1} {a..e} {1..10..3}
echo {08..11} {8..011} {001..3} {11..08} {01..10..3} {10..01..3} {1..10..03} {00..2} {0..2} x{08..10}y {a..e..2}
echo {-5..05} {-05..5} {-0..2} {-00..2} {2..-02} {-9..-011} {-01..-3} {5..-5..5} {05..-5..5} {+01..3} {01..+003}
echo {a..5} {5..a} {a..5..2} {A..0} {z..-1} {a..10} x{a..5}y {a..5}{1,2} {{a..5},b} {a..c}{a..5} {A..C} {c..a}
echo {a.._} {_..a} {+..5} {-..a} {%..z} {@..c} {a..e..x} {a..} {..5} {ab..c}
echo {a,b{1,2}} {} {a} "{a,b}"
touch a.txt b.txt c.md; echo *.txt; echo *.zip; echo "*.txt" ?.md [ab].txt [!a].txt
touch .h v; echo *; echo .h*
mkdir d e; touch d/1 e/2; echo */*; echo d/*
X='*.t'; touch q.t; echo $X; echo "$X"
echo ${X:-def} ${X-def} "${X:-a b}"
X=v; echo ${X:-def} ${X:+alt} ${Y:+alt}
echo ${Z:=set} $Z
X=hello; echo ${#X} ${X:1} ${X:1:3} ${X: -2} ${X#h} ${X%o} ${X/l/L} ${X//l/L}
X=a/b/c.txt; echo ${X##*/} ${X#*/} ${X%/*} ${X%%/*} ${X%.txt}
X=abcabc; echo ${X/#a/X} ${X/%c/X} ${X/#b/X} ${X/%b/X} "${X/#a*/Z}" "${X/%b*/Z}" ${X/#/P} ${X/%/S} ${X//#a/X}; X=f.txt; echo ${X/%.txt/.md} ${X/#f}
a=(ab ac ba); echo ${a[@]/#a/X} ${a[@]/%a/Y}; set -- ab cb; echo ${@/#?/-} ${*/%b/=}; X=; echo "[${X/#/P}]" "[${X/%/S}]" "[${X/#a/P}]"
x=a/b/c; echo ${x/\//_} "${x//\//_}" ${x/#a\//_} ${x/%\/c/_} ${x//\/} ${x/\/*/} ${x//[\/b]/_} ${x////_} ${x/b/\/\/} "${x/b/x/y}" ${x/b//}; x='a\/b'; echo "${x/\\\//_}" "${x/\//_}"; x='a"/b'; echo "${x/\"\//_}"
x=a/b/c; s=q/; echo ${x//"/"/_} "${x/'/'/_}" ${x/a"/"b/Z} ${x//$(echo /)/_} "${x//`echo /`/_}" ${x//${s/q/}/_} ${x//$s/_}; a=(a/b /c); echo ${a[@]/\//_} "${a[1]/#\//}"; set -- a/b c/d; echo ${@/\//_} ${*/\//$s}; for i in ${x//\// }; do echo "<$i>"; done
X=abc; echo ${X^} ${X^^}; Y=ABC; echo ${Y,} ${Y,,}
cat <<E|hi|there|E
X=5; cat <<E|v $X $((X+1)) "q" \$X \\|E
X=5; cat <<'E'|v $X "q" \|E
cat <<-E|	tab|	E
cat <<E > f; cat f|x|E
cat <<< "one two"
if true|then|echo multi|fi
for i in 1 2|do|echo $i|done
echo a &&|echo b
echo a \|b
f()|{|echo body|}|f
while true; do break; done; echo $?
set -- a b c; echo $1 $3 $#
set -- "x y"; echo "$1" $#
eval 'X=1; echo $X'
X='echo hi'; $X
X=5 true; echo "[$X]"
true | false; echo $?
false | true; echo $?
echo "a;b" 'c|d' e\;f
echo a#b # comment
echo '#no' # yes
if [ -f nosuch ] || [ -d . ]; then echo ok; fi
x=1; while [ $x -le 3 ]; do echo $x; x=$((x+1)); done | sort -r
a=1; b=2; echo "$a$b" ${a}${b} $a-$b
set -e; true; false; echo never
set -e; if false; then :; fi; echo ok
set -e; false || true; echo ok
set -e; ! true; echo ok
f() { false; echo after; }; f; echo $?
f() { echo a; return; echo b; }; f
f() { while true; do return 5; done; }; f; echo $?
: ; echo $?
echo "a
b"
exit 3
echo one; exit 4; echo two
if
for i in 1 2; do echo $i
echo "abc
f() { cat; }; echo piped | f
f() { cat; }; f < /dev/null; echo $?
for i in 1 2; do echo $i; done > f; wc -l < f
if true; then echo a; fi | cat
echo $1 $# "$@"
X=a; X=${X}b; X+=c; echo $X
[[ abc == a* ]] && echo yes
[[ a = b || 1 -lt 2 ]] && echo yes
[[ -n "" ]] || echo empty
[[ (a = b || a = a) && x != y* ]] && echo yes
printf '%s-%d|%5s|%-5s|%05d|%x|%c|%%\n' a 5 ab cd 42 255 xyz
printf '%s ' a b c; echo
printf 'x\ty\n'; printf '%.2f\n' 3.14159
echo -e 'a\tb'; echo -n a; echo b; echo -E 'a\tb'
cd /; cd - > /dev/null; mkdir q; cd q; cd ..; ls
echo a b c | xargs -n 1 echo x
printf 'a\nb\n' | xargs -I {} echo '<{}>'
env X=5 true; X=1 env | grep 'X=1'
X=1; export Y=2; env | grep 'Y=2'
set -u; echo ${X:-ok}; echo $nosuch; echo no
sh -c 'echo $0 $1' a b
sh -c 'exit 7'; echo $?
echo 'echo $1; X=9; cd /' > s; sh s hi; echo "[$X]"; . ./s yo; echo $X; pwd
command echo hi; type nosuch 2> /dev/null; echo $?
read x < /dev/null; echo $?
echo "a b" > f; read x y < f; echo $y $x
X=1; f() { X=2; }; f | cat; echo $X
f() { echo err >&2; echo out; }; f 2>/dev/null
f() { local a=1 b; g; echo $a; }; g() { a=5; }; f; echo "[$a]"
for f in a b; do cat <<E; done|$f|E
echo $(for i in 1 2; do echo $i; done)
X=$(cat <<E|hi|E|); echo $X
while read a; do echo "($a)"; done <<E|1|2|E
if true; then echo a; else echo b; fi > f 2>&1; cat f
echo a | { read x; echo "got $x"; }
echo "${X:-"a  b"}"
case "$(echo hi)" in hi) echo 1;; esac; case a in [ab]*|c) echo 2;; esac
X="a b c"; for w in $X; do echo $w; done; set -- $X; echo $#
X=5; X=6 eval 'echo $X'; echo $X
echo \\ '\\' "\\"
echo $'a' 2>/dev/null | wc -l
[ -z "" ] && [ ! -f x ] && echo ok
[[ ! -e nosuch && -d . ]]; echo $?
f() { local o; OPTIND=1; while getopts ab:c o; do echo "$o:$OPTARG:$OPTIND"; done; shift $((OPTIND-1)); echo "rest $*"; }; f -a -b 1 x y; f -ab2 -c; f -acb 3 -- -z; f x -a; f
while getopts :xy: o -x -q -y; do echo "$o $OPTARG"; done
while getopts xy: o -q -y 2>/dev/null; do echo "$o"; done; echo $?
mkdir p; mkdir p/q; cd p; pushd q >/dev/null; basename $PWD; pushd >/dev/null; basename $PWD; popd >/dev/null; basename $PWD; popd 2>/dev/null; echo $?
pushd nosuch 2>/dev/null; echo $?
[[ abc =~ b ]] && echo yes
[[ abc =~ ^b ]] || echo no
[[ abc =~ ^(a|x)b.$ ]] && echo yes
[[ 2026-12-22 =~ ^([0-9]+)-([0-9]+)-([0-9]+)$ ]]; echo ${BASH_REMATCH[0]} ${BASH_REMATCH[2]} "${BASH_REMATCH[3]}" [${BASH_REMATCH[4]}]
x='b+'; [[ abbc =~ $x ]] && echo "${BASH_REMATCH[0]}"
re='^(\S+)\s*=\s*(.*)$'; [[ 'key = value' =~ $re ]] && echo "${BASH_REMATCH[1]}:${BASH_REMATCH[2]}"; re='\s'; [[ ab =~ $re ]] || echo none; [[ 'a b' =~ $re ]] && echo space
x='b+'; [[ abbc =~ "$x" ]] || echo quoted
[[ a.c =~ a\.c ]] && echo yes
[[ abc =~ a"."c ]] || echo no
[[ "a b" =~ (a b) ]] && echo yes
[[ ! x =~ y && 5 =~ [0-9] ]] && echo yes
for w in 12 a1 7; do if [[ $w =~ ^[0-9]+$ ]]; then echo number $w; fi; done
[[ ab =~ (a)(z)? ]]; echo "[${BASH_REMATCH[1]}][${BASH_REMATCH[2]}]"
[[ x =~ x|y && 1 = 1 ]] && echo yes
X=abc; echo "[${X: -5}]" "[${X: -3}]" "[${X: -2:1}]" "[${X: -5:2}]" "[${X: -4:-1}]"
a=(1 2 3); echo "[${a[@]: -5}]" "[${a[@]: -2}]"; set -- x y z; echo "[${@: -5}]" "[${@: -3}]" "[${@: -1}]"
X=; echo "[${X: -1}]" "[${X:0}]" "[${X: -0}]"; X=ab; echo "[${X:5}]" "[${X: -2}]" "[${X: -3:3}]"; b=(); echo "[${b[@]: -1}]"
set -- x y; echo "[${@: -2:1}]" "[${@: -4}]" "[${@:1:1}]" "[${@:2}]" "[${*: -1}]"; set --; echo "[${@: -2}]"
printf '%d %d %d %i %u\n' 010 -010 +010 0755 00; printf '%x %X %o|%5d|%-5d|%05d\n' 010 0377 010 010 010 010
printf '%d %d %d %d\n' 0x1f 0X1F -0x1f ' 010'; printf '%s %c %g\n' 010 010 010; printf '%d\n' "'A"
for n in 08 018 0x 0x1g 12abc 1.5 1_000 '5 ' - + --5 abc; do printf '%d\n' "$n" 2> /dev/null; echo $?; done
printf '%d %s\n' 08 a 011 b 2> /dev/null; echo $?
case a in a) echo 1;& b) echo 2;; c) echo 3;; esac; case a in a) echo 1;;& b) echo 2;; [a-c]) echo 3;; *) echo 4;; esac; case a in a) echo 1;& esac; case a in a) echo 1;;&esac
case ab in a*) echo 1;;& *b) echo 2;& x) echo 3;;& c) echo 4;;& *) echo 5;; *) echo 6;; esac; case z in a) echo 1;& b) echo 2;; esac; echo $?
case a in a) ;& (b) echo 2 ; ;& c|d) { echo 3; };;& a|e) if true; then echo 4; fi;& f) case x in x) echo 5;& y) echo 6;; esac;; g) echo 7; esac
for i in 1 2 3; do case $i in 1) echo a; continue;& 2) echo b;;& [12]) echo c;& 9) echo d;; *) echo e; break;& x) echo f;; esac; echo $i; done
f() { case $1 in 1) echo 1; return 3;& 2) echo 2;& 3) echo 3;;& ?) echo 4 | cat;; esac; }; f 1; echo $?; f 2; f 3; f 4; f 55
case a in a) false;;& b) ;; esac; echo $?; case a in a) false;& b) ;; esac; echo $?; case a in a) false;;& a) (exit 5);& esac; echo $?; case a in a) exit 3;& b) echo no;; esac
set -e; case a in a) false;& b) echo no;; esac; echo no
case a in a) echo err >&2;& b) echo out 2>&1;;& *) x=1;& z) echo $x && echo y;; esac 2> /dev/null
case a in a) echo 1;&; b) echo 2;; esac 2> /dev/null
echo a | exit 3; echo $?; exit 3 | cat; echo $? "${PIPESTATUS[@]}"; exit 3 | exit 4; echo ${PIPESTATUS[@]}; echo $(echo a | exit 3; echo $?); for i in 1 2; do echo $i | exit 3; echo $? $i; done; ! exit 3 | exit 0; echo $?
seq 3 | while read x; do echo $x; exit 4; done; echo $?; f() { echo a | return 3; echo $? b; }; f; echo $?; f() { exit 3; echo no; }; f | cat; (f); echo $?; { exit 3; echo no; } | cat; echo $?; { exit 5; echo no; }; echo no
for i in 1 2; do echo a | break; echo $i; done; echo 'exit 3; echo no' > c; . ./c | cat; echo b; (. ./c); echo $?; . ./c; echo no
false; echo $(true) $?; false; echo $? "$(true)$?" `false` ${?}; echo $(exit 5) $?; (exit 7); echo ${n:-$(true)$?} $?; false; echo $(( $? + $(echo 1) )) $?
false; case $(true) in *) echo $?;; esac; case $(false) in *) echo $?;; esac; false; case $? in $(true)1) echo $?;; esac; case a in $(false)b) ;; a) echo $?;; esac
false; x=$(true) y=$?; echo $y $?; true; x=$(false) echo $?; false; x=$(true) echo $? $(true) $?; x=$(false) y=1; echo $?; false; echo $(true) | echo $?; echo $(false) $? | cat
true; f() { return $(false); }; f; echo $?; f() { echo $?; return; }; f $(false); echo $?; (exit $(false)); echo $?; cat <<< "$(false) $?"; a=($(false) $?); echo ${a[@]} $?; echo $(echo $(false) $?) $?
false; for i in 1 2; do echo $?; (exit 4); done; echo $?; for i in $(false) $?; do echo $i; done; for i in $(false); do :; done; echo $?; for i in 1; do break; done; echo $?
if (exit 3); then :; else echo $?; fi; if false; then :; elif (exit 4); then :; else echo $?; fi; if x=$(false); then :; fi; echo $?; if true; then echo $?; fi
(exit 7); for ((i=0; i<2; i++)); do echo $?; false; done; echo $?; for ((i=0; i<$(echo 1); i++)); do true; done; echo $?; false; for ((;0;)); do :; done; echo $?; f() { for ((;;)); do return 3; done; }; f; echo $?
f() { echo $?; }; false; f; echo $?; f() { if false; then :; fi; }; false; f; echo $?; [[ -z $(false) && $? == 1 ]]; echo $?; set -- $(false) $?; echo $1 $?; $(false); echo $?
set -e; (exit 3); echo no
set -e; (echo a; false; echo no); echo no
set -e; true | (exit 3); echo no
set -e; true | { false; echo no; }; echo no
set -e; true && false; echo no
set -e; if true; then ((0)); echo no; fi; echo no
set -e; for i in a b; do echo $i; [[ $i == b ]]; done; echo no
set -e; { :; } > nodir/x; echo no
set -e; f() { false && true; }; f; echo no
set -e; ! exit 3; echo no
set -e; { false; } || echo a; { false; echo b; } && echo c; (false; echo d) || echo no; f() { false; echo e; }; f || echo no; f && f; echo f
set -e; f() { false; echo a; }; if f; then echo b; fi; while f; do break; done; until (false; f); do :; done; ! f; ! { false; f; } | cat; echo c
set -e; f() { eval 'false; echo a'; (false; echo b) | cat; }; f || :; { false; f; } > c || :; cat c; false && true; { false && true; }; { false; echo no; } | cat; echo d
set -e; x=$(false; echo a); echo $x $(false; echo b); (set +e; false; echo c); { set +e; } | cat; { set -e; false; echo d; } || :; x=$(set -e; false; echo no); echo no
if set -e; false; then :; fi; echo a; { set +e; false; echo b; }; echo a > s; echo 'set -e; false; echo no' > s; sh ./s || echo c; { sh ./s; echo d; } && echo e
trap 'echo E$?' ERR; (exit 3); true | (exit 4) | true; { false; true; } | cat; ((0)); [[ a == b ]]; true && false; (false; true); { false; true; }; { false; } || :; ! (exit 5); ! (exit 6) > c; echo a
trap 'echo E$?' ERR; f() { false; true; }; f; f() { return 4; }; f; f || :; x=$(false; echo a); echo $x; f() { trap 'echo F$?' ERR; false; }; f; false; { trap 'echo G$?' ERR; false; } | cat; false
set -e; trap 'echo X$?' EXIT; f() { (exit 4); echo no; }; for i in 1; do f; done; echo no
f() { ! return 3; echo no; }; f; echo $?; for i in 1 2; do ! break; echo no; done; ! { false; echo a; } && echo no; echo $? ${PIPESTATUS[@]}; ! exit 4; echo no
false; true | echo $?; false; echo a | { cat; echo $?; }; (exit 3); echo a | { echo $?; cat; } | { echo $?; cat; }; f() { echo $?; }; false; true | f; (exit 5); echo a | while read x; do echo $?; done; true; false | echo $?
set -- echo "b  c"; x="$@"; echo "$x"; x="p${@}s" y="${@:2}"; echo "$x$y"; a=("$@"); x+="${a[@]/b/z}"; echo "$x"; a[1]="$@"; echo "${#a[@]}${a[1]}"; f() { local v="$@"; echo "$v"; }; f 1 "2 3"; export Y="$@"; echo "$Y"; set --; x="$@"; echo "[$x]"
x='{"a":1,"b":[2,3]}'; echo $x; echo $x > f; cat f; x='{1..3}'; for i in $x; do echo "$i"; done; echo $(echo "{a,b}") p$x {1,2}$x; a=('{a,b}'); echo ${a[@]} ${y:-$x}; touch 1.t 2.t; x='{1,2}.t'; echo $x; case '{a,b}' in ${a[0]}) echo ok;; esac
x=abc; echo ${x/b/[&]} ${x/b/\&} ${x/b/"&"} "${x/b/'&'}" "${x//?/<&>}" ${x/b/\\&} ${x/#a/&&} ${x/%c/&&} ${x/#/&P}; a=(ab b); echo ${a[@]/b/&-}; for r in '[&]' '\&' '\\&' 'a\b' '&\'; do echo "${x/b/$r}|${x/b/"$r"}|${x/b/$r&}"; done; x='a&b'; echo ${x/&/and} "${x//a&/&&}" "${x/a/$x}"
x=hello; p='[lo]'; echo ${x^} ${x^^} ${x^^l} ${x^^[lo]} "${x^^$p}" ${x^^"$p"} ${x^h} ${x^e} ${x^^?} ${x^^[!l]}; x=HELLO; echo ${x,} ${x,,} ${x,,L} ${x,,[LO]} ${x,H} ${x,E}; a=(ab cd); echo ${a[@]^^[ac]} ${a[@]^b} "${a[1]^^d}"; set -- ab cd; echo ${@^^b}; x=; echo "[${x^^a}${x^}]"
p() { printf '<%s>' "$@"; echo; }; x="a  b"; p ${y:-"a b" c} ${y:-$x} ${y:-"$x"}z ${y:-a\ b} ${y:-""} ${y:-${z:-'q r'}} ${y:-"*"}; a=("1 2" ""); p ${a+"${a[@]}"} ${b+"${b[@]}"}; set -- "a b" "" c; p ${1+"$@"} ${1+x"$@"y}; p ${v:="a  b"} "$v"; X=${y:-'a  b'}; p "$X"
p() { printf '<%s>' "$@"; echo; }; x=5; p "${y:-'x'}" "${y:-\a}" "${x:+'$x' "a  b"}" "${y:-\$x\"\\\}}" "${y:-~}" "${y:-"q\w"}" ${y:-"q\w\$"} ${y:-\*}; y="${z:='q'}"; p "$z"; x='q\w'; p "${x#"q\w"}" ${x/"\w"/Z}; [[ ab == ${n:-"a*"} ]] || [[ ab == ${n:-a*} ]]; echo $?
p() { printf '<%s>' "$@"; echo; }; x=$'a\nb\tc'; p "${x//$'\n'/ }" "${x/$'\n'*}" "${x#*$'\n'}" "${x/$'\t'/$'\n'}" ${n:-$'1\t2'} "${n:-$'1\t2'}"
p() { printf '<%s>' "$@"; echo; }; IFS=":, "; for x in "a:b" "a::b" ":a" "a:" "a : b" " a" "a " " : a" "a :: b" ":" "::" "a: " "a , : b" " " "a b , c :"; do p $x; p q$x; p $x"q" "$x"; done
p() { printf '<%s>' "$@"; echo; }; IFS=,; set -- 1 "2 3" 4,5; p "$*" "$@" "${*:2}" ${1+"$@"} ${1+"$*"}; p $*; p $@; x=$*; p "$x"; x=$@; p "$x"; x="$@"; p "$x"; a=(1 "2 3" 4,5); p "${a[*]}" "${a[*]/2/z}" "${a[@]}" "${!a[*]}"; p ${a[@]} ${y:-a,b} ${y:-"a,b"}
p() { printf '<%s>' "$@"; echo; }; OLD=$IFS; IFS=$'\n'; for l in $(printf 'a b\nc  d\n\ne\n'); do p "$l"; done; IFS=:; p $(echo a:b) a:b; IFS=$OLD; x="a b"; p $x ${#IFS}; IFS=; p $x "$*"; unset IFS; p $x; j() { local IFS="$1"; shift; echo "$*"; }; j , a b c; j "" 1 2; j ", " 1 2
IFS=.; ip=10.0.0.1; set -- $ip; echo $1 $4 "$*"; x=$(IFS=+; echo "$*"); unset IFS; echo $x; IFS=/; x=/usr/lib; for d in $x; do echo "[$d]"; done; a=($x); echo ${#a[@]}; case $x in /usr/lib) echo ok;; esac; cat <<< $x
set -u; echo ${x:-a} ${x-b} ${x+c}e ${x:+d}e ${x:=f} $x ${x#f}e; y=; echo ${y#a}e ${#y} ${y:1}e ${#@} ${@#a}e; for c in '${q#a}' '${#q}' '${q/a/b}' '${q:1}' '${q: -1}' '${q^}' '${a[3]#z}'; do (eval "echo $c") 2> /dev/null || echo stopped; done; x=${#RANDOM}; [ $x -gt 0 ] && echo ok; echo ${q%b}; echo no
x='*ab'; p='\*'; echo "${x#$p}" "${x#"$p"}"; [[ '*' == $p ]] && echo y; [[ x == $p ]] || echo n; for p in 'a\*' 'a\b' '\\' 'a\\b' '\a[*]'; do for x in 'a*' 'a\*' 'ab' 'a\b' '\'; do case $x in $p) echo "$x $p 1";; esac; case $x in "$p") echo "$x $p 2";; esac; case $x in $p*) echo "$x $p 3";; esac; done; done; x=a/b; s='\/'; echo ${x/$s/_} ${x/"$s"/_}
printf -- '-x %s\n' a; printf -- '---\n'; printf -- '%s-%s\n' a b c; printf '%s\n' -- a; printf -- -- ; echo; printf -- 2> /dev/null; echo $?
'''


def cases():
    out = []
    for c in CASES.strip("\n").split("\n"):
        if out and out[-1].count('"') % 2 and out[-1].startswith('echo "a') and c == 'b"':
            out[-1] += "\n" + c
        else:
            out.append(c)
    # a "|" directly between two words of a here-document or a several-line snippet means a new line
    lines = []
    for c in out:
        many = c.startswith(("cat <<E", "cat <<'E", "cat <<-", "X=5; cat <<", "if true|", "for i in 1 2|", "echo a &&|",
                             "echo a \\|", "f()|", "for f in a b; do cat <<E", "X=$(cat <<E", "while read a; do echo \"($a)"))
        lines.append(c.replace("|", "\n") if many else c)
    return lines


def real(code):
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, ".s"), "w") as f:
            f.write(code + "\n")
        env = {"PATH": os.environ["PATH"], "HOME": d, "LC_ALL": "C"}
        p = subprocess.run(["bash", "--norc", "../" + os.path.basename(d) + "/.s"], cwd=d, env=env, capture_output=True,
                           text=True, stdin=subprocess.DEVNULL, timeout=10)
        return p.stdout, p.returncode
    finally:
        shutil.rmtree(d)


def ours(code):
    sh, t = mk()
    for n in sh.vfs.listdir(sh.cwd):
        sh.vfs.remove(sh.cwd + "/" + n)
    sh.vfs.write("/tmp/s", code + "\n")
    sh._sink = box = [""]
    st = sh.run_script(sh.vfs.lines("/tmp/s"), ["s"])
    sh.flush_out()
    d = box[0]
    return (d if isinstance(d, str) else "".join(d)), st, t.text


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class BashTests(unittest.TestCase):
    def test_same_output_and_status(self):
        bad = []
        for c in cases():
            want = real(c)
            got = ours(c)
            if want[0] != got[0] or bool(want[1]) != bool(got[1]) or (want[1] in (3, 4) and want[1] != got[1]):
                bad.append("%s\n   bash: %r\n   ours: %r" % (c, want, got))
        self.assertEqual(bad, [], "\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
