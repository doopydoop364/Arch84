"""Text commands compared with the real ones on this PC: same output, same status."""
import os
import shutil
import subprocess
import tempfile
import unittest

from test_pipes import mk

FILES = {
    "f": "apple pie\nbanana\nCherry 12\n\napple 3 apple\nfoo.bar\nend of file\n",
    "g": "one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\nnine\nten\n",
    "h": "a:b:c\n  indented  \ntab\there\nx=1; y=2\npath/to/file\n(paren) [br] {cu}\n",
    "d/k": "apple\nin d\n",
    "s": "s/a/X/\n2d\n",
}
CASES = r'''
grep apple f
grep -n apple f
grep -c a f g
grep -v a f
grep -i CHERRY f
grep -in cherry f g
grep -l apple f g h
grep -L apple f g h
grep -o 'a[a-z]*' f
grep -on 'p\+' f
grep '^a' f
grep 'e$' f
grep '^$' f
grep -c '^$' f
grep -E 'apple|foo' f
egrep '(an)+a' f
grep 'an\{1,2\}' f
grep -E '[0-9]{2}' f
grep '\s' h
grep -c '\S\s\S' f
grep -o '\S*e\S*' f
grep -E '^\s+\S' h
grep -v '\s' f
grep '[[:space:]]here' h
grep '[[:digit:]]' f
grep '[^a-z]' f
grep 'foo.bar' f
grep -F 'foo.bar' f
fgrep '.' f
grep -w 'apple' f
grep -w 'app' f
grep -x 'banana' f
grep -xc 'ban' f
grep -A1 two g
grep -B1 five g
grep -C1 five g
grep -A1 -n -E 'two|eight' g
grep -A 2 -B 1 e g
grep -m 2 e g
grep -m1 -A1 e g
grep -q apple f
grep -q nosuch f
grep nosuch f
grep -e apple -e foo f
grep -h apple f d/k
grep -H apple f
grep -r apple d
grep -rl apple d
grep '\bend\b' f
grep '\<of\>' f
grep '\(a\)p\1*' f
grep -E '(.)\1' f
grep '(paren)' h
grep '\[br\]' h
grep -E '\{cu\}' h
grep -e '-x' f
grep -- 'a' g
grep -ow 'a\w*' f
grep -vn e g
grep -vc e g
grep -s x nosuch
grep '[' f
grep -E 'a(' f
grep 'a\(' f
grep '*' f
grep -E 'a|' f
grep '.*' g
grep 'o.*e' f
grep -E '^(one|two)$' g
grep -E 'x?' g
sed 's/a/A/' f
sed 's/a/A/g' f
sed 's/a/A/2' f
sed 's/a/A/2g' f
sed -n 's/apple/pear/p' f
sed 's/[aeiou]//g' f
sed 's/^/> /' g
sed 's/$/./' g
sed 's/.*/[&]/' g
sed 's/\(a\)\(p\)/\2\1/' f
sed -E 's/(a)(p)/\2\1/g' f
sed 's/x*/-/g' g
sed 's/e*/-/g' g
sed 's|/|:|g' h
sed 's/\//:/g' h
sed 's/\s\+/_/g' h
sed -E 's/^(\S+) (\S+)$/\2 \1/' f
sed 's/\S/./g' h
sed 's/A/x/i' f
sed 's/a.b/&\&/' f
sed 2d g
sed '2,4d' g
sed '$d' g
sed '2,$d' g
sed -n '2p' g
sed -n '$p' g
sed -n '2,4p' g
sed -n '/two/,/four/p' g
sed -n '/two/,3p' g
sed -n '/two/,1p' g
sed -n '4,2p' g
sed -n '/t/,/e/p' g
sed -n '2,+2p' g
sed -n '1~3p' g
sed -n '0~4p' g
sed '/e/d' g
sed '/e/!d' g
sed '2!d' g
sed '3q' g
sed -n '3{p' g
sed '/two/q' g
sed '2i\INS' g
sed '2a\APP' g
sed '2a APP two' g
sed '2c\CHG' g
sed '2,4c\CHG' g
sed '$a end' g
sed = g
sed -n '$=' g
sed 'y/abc/xyz/' f
sed 's/a/x/;s/x/y/' f
sed -e 's/a/x/' -e 's/b/y/' f
sed -f s f
sed 'n;d' g
sed '$!d' g
sed 'G' g
sed -n 'H;x;p' g
sed '1h;3G' g
sed 's/\t/TAB/' h
sed 's/a/\n/' h
sed 's/^[ \t]*//;s/[ \t]*$//' h
sed 's/.*/\U&/' g
sed 's/^./\u&/' g
sed 's/\([a-z]*\) \([a-z]*\)/\2 \1/' f
sed -i 's/a/ZZ/' f; cat f
sed 's/a/b' f
sed 'k' f
sed 's/a/b/k' f
sed 's/\(a/b/' f
sed 's/a/\1/' f
sed '' f
cat f | sed 1d | grep -c a
sed 1d f g
sed -n '$p' f g
sed '/^$/d' f
sed 's/[/]/_/g' h
printf 'a' | sed 's/a/b/'; echo
printf '' | sed 's/a/b/'
head -n 3 g
head -n3 g
head -2 f g
head -n -7 g
head -n -50 g
head -n 0 g
head -c 10 f
head -c 0 f
tail -n 3 g
tail -n3 g
tail -n +8 g
tail -n +1 g
tail -n +0 g
tail -n +99 g
tail -c 9 f
tail -c +60 f
tail -n 1 nosuch f
seq 100 | tail -n +98
seq 100 | head -n -97
seq 100 | tail -n 2
seq -f %03g 3
seq -f 'a%.2fb' 1 0.5 2
seq -f %g%% 2
seq -f x 2
seq -f %d 2
seq -f %g%g 2
seq -f % 2
seq -f %5
seq -w -f %g 2
seq -f %e 2
seq -f %.3E 1 0.25 2
seq -s, -f '<%5g>' 2
seq -f %g 100000 500000 1100000
seq -f%-4g. 2
seq -f %+g -1 1
seq -f '%%%g%%' -0.5 0.5 0.5
seq --format=%g. 2
env -i A=1 env
env -i B=2 A=1 env | sort
env -i
env -u HOME -i B=2 env
env -i A=1 B=2 env -u A
export A=5; env -i true; echo $A
A=1; export A; env -i B=1 env; env | grep '^A='
env -u
env -q
alias a='b c'; alias -p
alias x="it's"; alias
alias -q
ls --color=never
timeout 0.2 sleep 3; echo $?
timeout 5 false; echo $?
timeout 0 echo a
timeout 5 echo a b | tr a c
timeout 2>/dev/null; echo $?
timeout x sleep 1 2>/dev/null; echo $?
timeout 5 2>/dev/null; echo $?
timeout 0.2 timeout 5 sleep 3; echo $?; echo b
timeout 5 timeout 0.2 sleep 3; echo $?; sleep 0.1; echo b
timeout 0.3 sleep 3 | wc -l; echo c
for i in 1 2; do timeout 0.1 sleep 2; echo $i $?; done
printf 'while true; do echo x > /dev/null; done\n' > s; timeout 0.3 sh s; echo $?; echo d | cat
timeout 0.3 sleep 0.1 && echo in time
ls --color=auto f g
ls --colour f
head -n x f
printf 'a\nb' > u; wc u; wc -l u; wc -l < u; wc -w u; wc -c u; wc -lL u; wc u f; printf 'c\n' >> u; wc u
printf 'a\nb' | wc; printf 'a' | wc -l; printf '\na' | wc -l; printf 'a\n\n' | wc -l; printf '' | wc; echo -n a b | wc
printf 'a\nb' > u; cat u u; echo; cat u g u | wc -c; cat u > c; cat u >> c; wc -c c; cat < u | wc -c; printf p | cat | wc -c
printf 'a\nb' > u; cat -n u u; echo; cat -E u; echo; cat -b u f; cat -A u; echo; cat -s u f | wc -c; cat -ns f u; echo
printf 'a\nb' > u; tee t < u | wc -c; wc -c t; printf z | tee -a t; echo; wc -c t; printf '' | tee t; wc -c t; cat u - u < g | wc -c
printf 'a\nb' > u; for s in p 2d 1d '$!d' '$a X' '$i X' '$c X' = G 'H;x' '1h;$g' x 2q 'n;d' 's/b/X/'; do sed "$s" u; echo .; sed "$s" u g | wc -c; sed -n "$s;p" u; echo .; done
printf 'a\nb' > u; sed -i 's/b/c/' u; wc -c u; sed -i '$a X' u; wc -c u; printf z > z; sed -i 1p u z; wc -c u z; sed -i d z; wc -c z; sed -i p z; wc -c z
printf 'a\nb\nc\n' > u; printf 'v1\nv2\nv3' > v; sed -i 2q u g v; cat u g v; echo .; sed -i -e 's/^/X/' -e '$q' u g; cat u g; echo .; sed -i 3q v u; cat v u
printf 'a\nb\n' > u; sed -n -i -e 's/^/Y/p' -e '/two/q' f g h; cat f g h; echo .; sed -i -e '1a NEW' -e 1q u g; cat u g; sed -i 2q nosuch u g; echo $?; cat u g
printf 'a\nb' > u; cat u >> u; echo $?; cat ./u g u >> u 2> e; echo $?; cat e u; echo; cat g u > u 2>&1; echo $?; cat u; cat u > u; echo $?; wc -c u
printf 'a\nb\n' > u; cat < u >> u; echo $?; cat g - < u 2> e >> u; echo $?; cat e u; { read x; cat; } < u 2>> e >> u; cat e; { echo z; cat -n d/../u; } 2> e >> u; cat e u
printf 'a\nb\n' > u; ln -s u l; cat l >> u; echo $?; cat u >> l; echo $?; cat u; rm l; : > v; cat v g >> v; echo $?; cat v; { cat u; cat u nosuch; } 2> e >> u; echo $?; cat e; cat u | { sleep 0.1; cat - g; } >> u; echo $?; cat u
printf 'a\nb' > u; sed s/x/y/ u > c; wc -c c; sed p < u | wc -c; printf q | sed s/q/r/ | wc -c; cat u | sed s/a/b/ - u g | wc -c; printf '' | sed p | wc -c
printf 'a\nb' > u; for n in 1 2 3 0 -1 -2 -9; do head -n $n u; echo .; head -n $n u g | wc -c; head -n $n g u u; echo .; done; head -2 u; echo; head u; echo; head -q u u; echo
printf 'a\nb' > u; head u > c; head -n 2 u >> c; wc -c c; head < u | wc -c; cat u | head -n 2 | wc -c; printf z | head -n 1 | wc -c; printf '' | head | wc -c; head -q - g < u | wc -c
printf 'a\nb' > u; for n in '-n -0' '-n-0' '-n -00' '-c -0' '-c-0' '-c -00'; do head $n u; echo .; head $n g u; echo .; head -q $n u u | wc -c; head $n < u | wc -c; cat u | head $n | cat - g; head $n u > c; wc -c c; done
printf 'a\nb' > u; head -n -0 nosuch u; echo $?; printf '' | head -n -0 | wc -c; seq 300 | head -n -0 | wc -l; head -v -c -0 u; echo; for n in '-n 0' '-c 0' -0 '-n 00'; do head $n u g | wc -c; done
printf 'a\nb' > u; for n in 1 2 3 9 +1 +2 +3; do tail -n $n u; echo .; tail -n $n u g | wc -c; tail -n $n g u u; echo .; tail -v -n $n e u; echo; done; tail -2 u; echo; tail u; echo; tail -q u u; echo
printf 'a\nb' > u; tail u > c; tail -n 1 v u >> c; wc -c c; tail < u | wc -c; cat u | tail -n 1 | wc -c; printf z | tail -n +1 | wc -c; printf '' | tail | wc -c; tail -q - g < u | wc -c; printf 'a\n\n' | tail -n 1 | wc -c; tail u f | tail -n 2
printf 'a\nb' > u; for s in 'a x' '-d b' '-d \n' '\n x' 'b \n' '-s b' '-s \n' '-cd a' '-c a x' '-cs a \n' '-ds a b' '[:lower:] [:upper:]'; do tr $s < u; echo .; cat u u | tr $s; echo .; tr $s < u | wc -c; done; printf '' | tr a b | wc -c
printf 'ab\ncd' > u; rev u; echo; rev u u g; rev u > c; rev g u >> c; wc -c c; rev < u | rev; echo; printf z | rev | wc -c; printf '' | rev | wc -c; printf 'a\n\n' | rev | wc -c
printf 'a\nb' > u; for s in 1p '$p' '$!p' 2p = '$=' '2,$p' '/two/,/a/p' 'H;$!d;x;p' '1h;$G;p' '$!n;p' '2q;p' '0,/o/p'; do sed -n -s "$s" u g d/k; echo .; done; sed -s 1d u g; sed -s '$d' u g; { sed -s 1d - u; cat; } < g; sed -ns '$p' nosuch u g; echo $?
for s in '0,/two/d' '0,/one/d' '0,/ONE/Id' '0,/zz/d' '0,/t/!d' '0,/t/c T' '0,/o/s/o/0/;0,/t/!s/$/!/' 'n;0,/e/d'; do sed "$s" g; echo .; sed "$s" d/k g | wc; done; cp g c; cp f k; sed -i '0,/e/d' c k; cat c k
for s in 0p 0d '0,3p' '0,$p' '0,+2p' '0!d' '0~0p' '2,3q'; do sed "$s" g 2> /dev/null; echo $?; done; sed -n '0~3p;2~0p' g
for s in '2,19c T' '9,19c T' '9,10c T' '$c T' '8,$c T' '2,/zz/c T' '$,/x/c T' '$,1c T' '9,+5c T' '2,1c T' '3!c T' '2,9!c T' '/t/c T' '/e/,+1c T'; do sed "$s" g; echo .; done; printf 'a\nb' | sed '2,3c T' | wc -c; cp g c; cp g k; sed -i '9,19c T' c k; cat c k
for s in '2d;2,4p' '1!n;3,5d' '2d;2,1p' 'n;n;1,2d' '/w/d;2,/r/d' 'n;2,+1d' '2,+1d;3,4d' '/t/,2~3d' '3,0~4d' '4,0~4d' '1~4,+1d' 'n;/o/,+1d' '$!n;/e/,/e/d'; do sed "$s" g; echo .; done
for s in '1a\  x' '1i\  x' '2c\  x' '$a \  x  ' '1a  x  ' '1a\x' '1a \\  x' '1a\\\x' '1i\ '; do sed "$s" g | sed -n '1,3p;$p'; echo .; done; sed -e '1a\  x' -e p g; sed '1i\   x;p' g; sed $'1a\\\tx\n2a\tx\n3i  \\\n\tx' g
for s in '1a x\ty' '1a x\ny' '1a\tx' '1a\\tx' '1a x\\y' '1a x\y\z' '1a x\\ny' '1c \t\t'; do sed "$s" g | head -n 3; echo .; done; echo '2i\  a\tb' > c; echo '$c c\nd' >> c; sed -f c g; sed -i -f c g; cat g
for s in $'1a\\\n  x\\\n    y\\\\z\\\n\\tq\n2d' $'1i x\\\n  y\n$d' $'2c\\\n\n3d' $'1a\n2d' $'1c\\\n\\\nx' $'1a\\\n#x' $'1a\\  \n2d' $'1a x\n p'; do sed "$s" g; echo .; done; sed -e '1a\' -e '  x' g
printf 'a\nb' > u; for s in '$a\' 'a\' '1i\' '$c\' '$!a\' '$i\ '; do sed "$s" u | wc -lc; sed "$s" u g | wc -lc; done; sed -i '$a\' u g; wc -c u g; for s in 1a '1a  ' 1i 1c; do sed "$s" g 2> /dev/null; echo $?; done
cp g c; sed -i.bak 2d c; cat c c.bak; sed -in 's/one/X/p' c; cat c cn; sed -ni~ 1p c g; ls; cat c c~ g; cp f d/c; sed -i.b 2q d/c d/k; ls d; sed -i.b d nosuch; echo $?; sed -Ei.x 's/(X)/\1\1/' c; cat c c.x
mkdir x m; echo 1 > x/f; echo 2 > d/f; mv x/f d/f f m; echo $?; cat m/f x/f d/f f; ls x; ls d; ls m; cp d/f f d; echo $?; cat d/f
mkdir x m; echo 1 > x/f; echo 2 > d/f; cp x/f d/f f m; echo $?; cat m/f x/f d/f; cp f f ./f g m; echo $?; cat m/f; mv g g m; echo $?; cat m/g; cp x/f m; cat m/f; cp -n g f m; echo .; cat m/f
mkdir x m; echo 1 > x/f; echo 2 > d/f; cp -n x/f d/f m; echo $?; cat m/f; mv -n x/f d/f m; cat m/f x/f d/f; cp -n x/f x/f m; echo $?
mkdir x m; echo 1 > x/f; echo 2 > d/f; touch -d 2020-01-01 d/f; cp -u x/f d/f m; echo $?; cat m/f; rm m/f; touch -d 2030-01-01 d/f; cp -u x/f d/f m; echo $?; cat m/f
mkdir -p x/s y/s m; echo 1 > x/s/q; echo 2 > y/s/q; cp -r x/s y/s m; echo $?; cat m/s/q; rm -r m/s; mv x/s y/s m; echo $?; cat m/s/q y/s/q
cp g c; sort -o c nosuch; echo $?; cat c; sort c nosuch -o c; echo $?; cat c; sort -r nosuch g c; echo $?; sort -c nosuch; echo $?; sort -o c -r c; echo $?; cat c; sort g c nosuch | wc -l
for o in -e -f -d -L -h -s -r -w -x; do test $o ''; echo $?; test ! $o "$NO"; echo $?; done; [[ -d $NO ]]; echo $?; [[ -e '' || -s "$NO" ]]; echo $?; [ -d "$NO" ] && echo yes; [ '' -nt nosuch ]; echo $?; test -d '' -o -z x; echo $?; [ -d . ]; echo $?
ls ''; echo $?; ls -d ''; echo $?; ls -l '' f | wc -l; find ''; echo $?; find "$NO" g; echo $?; find '' -name f; echo $?; du ''; echo $?; readlink -f ''; echo $?; chmod 600 ''; echo $?; [ -x . ]; echo $?
mkdir m x; echo q > x/q; cp -r d/. m; echo $?; ls m; cp -r x/. d/ m; echo $?; ls m; cp -r d/../x/../d/. m/new; ls m/new; cd x; cp -r . ../m; cp -r ./ ../d; cd ..; ls m; cat m/q d/q
mkdir m; mv d/. m; echo $?; mv d/.. m; echo $?; mv d/../d/. x; echo $?; ls d; ls m; mv d/../f m; echo $?; ls m
printf '"a b" c\n' | xargs -n1; printf "'a  b' c\\\\ d x\"y z\"w '' e\n" | xargs -n1 echo .; printf '%s\n' "'a b'" 'f' | xargs ls; echo > 'a b'; echo '"a b"' g | xargs rm; ls; printf 'a\\\nb c\n' | xargs -n1 echo .
printf '' | xargs -r echo x; printf ' \n\n' | xargs -r echo x; echo $?; printf '' | xargs echo x; printf 'a\n' | xargs -r echo x; printf '' | xargs -r -n 1 false; echo $?; printf '' | xargs -I{} echo x{}
printf "it's\n" | xargs echo; echo $?; printf '"b\nc"\n' | xargs echo; echo $?; printf '  a b  \n\n\n"c d" \\e\n  \n' | xargs -I{} echo '<{}>'; printf 'a' | xargs -I % echo % %; printf '"f"' | xargs cat | wc -l
: > p; grep -f p g; echo $?; grep -vf p g | wc -l; grep -vFwf p g f | wc; grep -cf p g f; echo $?; grep -vcxf p g; grep -Lf p f g; echo $?; grep -f p -e two g; grep -Eivf p < g | wc -l; grep -f nosuch g; echo $?; echo > p; grep -cf p g
'''.strip("\n").split("\n")


def real(code):
    d = tempfile.mkdtemp()
    try:
        for n, t in FILES.items():
            os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        p = subprocess.run(["bash", "--norc", "-c", code], cwd=d, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"PATH": os.environ["PATH"], "HOME": d, "LC_ALL": "C"}, timeout=10)
        return p.stdout, p.returncode
    finally:
        shutil.rmtree(d)


def ours(code):
    sh, t = mk()
    for n in sh.vfs.listdir(sh.cwd):
        sh.vfs.remove(sh.cwd + "/" + n)
    sh.vfs.mkdir(sh.cwd + "/d")
    for n, x in FILES.items():
        sh.vfs.write(sh.cwd + "/" + n, x)
    sh._sink = box = [""]
    sh.stdin = None
    sh.execute(code)
    sh.flush_out()
    d = box[0]
    return (d if isinstance(d, str) else "".join(d)), sh.status, t.text


@unittest.skipUnless(shutil.which("grep") and shutil.which("sed"), "needs grep and sed")
class RealTests(unittest.TestCase):
    def test_same_output_and_status(self):
        bad = []
        for c in CASES:
            want = real(c)
            got = ours(c)
            out = want[0]
            if out and not out.endswith("\n"):
                out += "\n"             # a last line without its newline: Arch84 always ends lines
            if out != got[0] or bool(want[1]) != bool(got[1]):
                bad.append("%s\n   real: %r\n   ours: %r" % (c, want, got))
        self.assertEqual(bad, [], "\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
