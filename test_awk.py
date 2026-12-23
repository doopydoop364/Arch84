"""awk compared with gawk: same output, same status."""
import os
import shutil
import subprocess
import tempfile
import unittest

from test_pipes import mk

FILES = {
    "n": "3 apple 1.5\n10 pear 2\n7 fig 0.25\n\n22 kiwi 100\n",
    "p": "root:x:0:0:root:/root:/bin/bash\nevo:x:1000:1000:Evo User:/home/evo:/bin/ash\nnobody:x:65534:65534::/:/bin/false\n",
    "w": "the cat and the dog\nand the bird\n  spaced   out\tline  \n",
    "q": "one a\ntwo b\n\nthree c\nfour d\n\n\nfive e\n",
    "prog": "# adds\nfunction add(a, b,   t) {\n\tt = a + b\n\treturn t\n}\n{ s = add(s, $1) }\nEND { print s }\n",
    "e": "",
}
CASES = r'''
awk '{print}' n
awk '{print $2}' n
awk '{print $1, $3}' n
awk '{print $1 $3}' n
awk '{print NR, NF, $0}' n
awk '{print $NF}' n
awk '{print $(NF-1)}' p
awk 'NF' n
awk 'NR==2' n
awk 'NR>1 && NR<4' n
awk 'NR==2,NR==4' n
awk '/pear/,/kiwi/' n
awk '/pear/,/pear/{print "x" $0}' n
awk '/a/' n
awk '!/a/' n
awk '$2 ~ /^[a-f]/' n
awk '$2 !~ "i"' n
awk '$1 > 5' n
awk '$1 > "5"' n
awk '$3 < 2 {print $2; next} {print "-"}' n
awk '{s += $1} END {print s, s/NR}' n
awk '{s += $3} END {print s}' n
awk 'END {print NR}' n
awk 'END {print $0, NF}' n
awk 'BEGIN {print "hi"}'
awk 'BEGIN {print 1/3, 2^10, 7%3, -7%3, 1e6, 1e3*1e15, 0.1+0.2}'
awk 'BEGIN {print 2**3, 2^3^2, -2^2, !0, !1, !"", !"a", - -3}'
awk 'BEGIN {print 100000*100000, 3.0, 1.50, 1e-5, 123456789.123}'
awk 'BEGIN {x = 5; x += 2; x *= 3; x -= 1; x /= 4; x ^= 2; x %= 7; print x}'
awk 'BEGIN {i = 5; print i++, i, ++i, i--, --i}'
awk 'BEGIN {print "a" "b" 1+2 "c"}'
awk 'BEGIN {print 1 " " 2, 3}'
awk 'BEGIN {print -12 " " -24}'
awk 'BEGIN {print "3" + "4", "3x" + 1, "x" + 1, "0x1A" + 0, ".5" + 0, "1e2" + 0}'
awk 'BEGIN {print 1 == 1.0, "a" < "b", "10" < "9", 10 < 9, x == 0, x == ""}'
awk '{print ($1 == 10), ($1 == "10"), ($1 < 9)}' n
awk 'BEGIN {print length("hello"), length(12345), length()}'
awk '{print length}' n
awk 'length > 9' n
awk '{print length($2)}' n
awk 'BEGIN {print substr("hello", 2), substr("hello", 2, 3), substr("hello", 0, 2), substr("hello", -1, 3), substr("hello", 9) "|"}'
awk 'BEGIN {print substr("hello", 1.5, 1.4), substr("hello", 4, 100)}'
awk 'BEGIN {print index("hello", "l"), index("hello", "z")}'
awk 'BEGIN {print toupper("aBc"), tolower("aBc")}'
awk 'BEGIN {print int(3.9), int(-3.9), int("4abc"), sqrt(16), sqrt(2), exp(0), log(1), sin(0), cos(0), atan2(0, -1)}'
awk 'BEGIN {n = split("a:b:c", a, ":"); print n, a[1], a[2], a[3]}'
awk 'BEGIN {n = split("a1b22c", a, /[0-9]+/); print n, a[1] a[2] a[3]}'
awk 'BEGIN {n = split("  a b  c ", a); print n, a[1], a[3]}'
awk 'BEGIN {n = split("", a); print n, length(a)}'
awk 'BEGIN {n = split("abc", a, ""); print n, a[2]}'
awk 'BEGIN {n = split("a.b.c", a, "."); print n, a[2]}'
awk 'BEGIN {n = split("a||b", a, "|"); print n, a[2] "x"}'
awk '{gsub(/the/, "a"); print}' w
awk '{n = gsub(/a/, "[&]"); print n, $0}' w
awk '{gsub(/a/, "[\\&]"); print}' w
awk '{sub(/[a-z]+/, "<&>", $2); print}' w
awk 'BEGIN {s = "aaa"; print sub(/a/, "b", s), s, gsub("a", "c", s), s}'
awk 'BEGIN {s = "hello"; gsub(/x*/, "-", s); print s}'
awk 'BEGIN {s = "baaac"; gsub(/a*/, "X", s); print s}'
awk 'BEGIN {s = "abc"; gsub(/$/, "!", s); gsub(/^/, "<", s); print s}'
awk 'BEGIN {s = "a.b.c"; gsub(".", "x", s); print s}'
awk 'BEGIN {s = "a.b.c"; gsub("\\.", "x", s); print s}'
awk 'BEGIN {s = "a/b/c"; gsub("/", "-", s); print s; gsub(/-/, "/", s); print s; gsub(/\//, ":", s); print s}'
awk 'BEGIN {print match("foobar", /o+/), RSTART, RLENGTH; print match("x", "y"), RSTART, RLENGTH}'
awk 'BEGIN {match("ab12cd", /([a-z]+)([0-9]+)/, m); print m[0], m[1], m[2]}'
awk 'BEGIN {print gensub(/([a-z])([0-9])/, "\\2\\1", "g", "a1b2"), gensub(/a/, "x", 2, "aaa"), gensub("a", "[&]", 1, "aaa")}'
awk 'BEGIN {printf "%d %5d|%-5d|%05d %i\n", 3.7, 42, 42, 42, "12abc"}'
awk 'BEGIN {printf "%s %10s|%-10s|%.2s\n", "a", "b", "c", "defg"}'
awk 'BEGIN {printf "%.2f %e %g %G %6.1f\n", 3.14159, 12345.678, 0.0001, 1e10, 2.25}'
awk 'BEGIN {printf "%c%c%c\n", 65, "hello", "66"}'
awk 'BEGIN {printf "%x %X %o %u%%\n", 255, 255, 8, 7}'
awk 'BEGIN {printf "%*d|%-*d|\n", 5, 42, 5, 42}'
awk 'BEGIN {printf("%s-%s\n", "a", "b")}'
awk 'BEGIN {x = sprintf("%03d", 7); print x; print sprintf("a")}'
awk 'BEGIN {printf "no newline"}'
awk '{a[$1 % 2]++} END {print a[0], a[1]}' n
awk '{w[$1] = NR} END {if ("and" in w) print "yes"; if (!("zzz" in w)) print "no"}' w
awk '{for (i = 1; i <= NF; i++) c[$i]++} END {for (k in c) print k, c[k]}' w | sort
awk 'BEGIN {a["x"] = 1; a["y"] = 2; delete a["x"]; print length(a); delete a; print length(a)}'
awk 'BEGIN {a[1, 2] = 3; for (k in a) {split(k, p, SUBSEP); print p[1], p[2]}; if ((1, 2) in a) print "in"}'
awk 'BEGIN {if (a["q"] == "") print "empty"; print ("q" in a)}'
awk '!seen[$2]++' FS=: p p
awk 'BEGIN {while (i < 3) {i++; if (i == 2) continue; print i}}'
awk 'BEGIN {do {i++; if (i == 2) continue; print i} while (i < 4)}'
awk 'BEGIN {do print "once"; while (0)}'
awk 'BEGIN {for (i = 0; i < 9; i++) {if (i == 2) continue; if (i == 5) break; print i}}'
awk 'BEGIN {for (;;) {if (++n > 3) break}; print n}'
awk 'BEGIN {for (i = 0; i < 2; i++) for (j = 0; j < 2; j++) print i, j}'
awk 'BEGIN {if (1) print "a"; else print "b"}'
awk 'BEGIN {if (0) print "a"; else if (0) print "b"; else {print "c"}}'
awk 'BEGIN {if (1) {print "a"} else print "b"; print "z"}'
awk 'BEGIN {if (0); else print "e"}'
awk 'BEGIN {print 1 > 2 ? "a" : "b"}' ; cat 2 2>/dev/null
awk 'BEGIN {print (1 > 2) ? "a" : "b"; x = 1 ? "t" : "f"; print x}'
awk 'BEGIN {exit 3} END {print "end"}'
awk 'NR == 2 {exit} {print} END {print "end"; exit 4}' n
awk 'BEGIN {exit 1}; {print}' n
awk -F: '{print $1}' p
awk -F: '$3 >= 1000 {print $1 " " $7}' p
awk -F : -v OFS=, '{print $1, $6}' p
awk -F: -v OFS=- '{$2 = "y"; print}' p
awk -F'[:/]' '{print NF, $NF}' p
awk -F, '{print $1; print NF}' n
awk -F 'o' '{print $2}' p
awk -Ft '{print $1}' w
awk 'BEGIN {FS = ":"; OFS = "\t"} {print $1, $3}' p
awk '{FS = ":"; print $1}' p
awk '{$1 = $1; print}' w
awk '{$2 = ""; print; print NF}' w
awk '{$6 = "new"; print; print NF}' w
awk '{NF = 2; print}' w
awk '{NF++; $NF = "x"; print}' w
awk '{$0 = "a b c"; print $2, NF}' n
awk '{$3 = $3 * 2; print}' n
awk '{$1++; print $1}' n
awk 'BEGIN {RS = ""} {print NR ": " $1 "-" $NF; print NF}' q
awk 'BEGIN {RS = ""; FS = "\n"} {print $1; print NF}' q
awk 'BEGIN {RS = ":"} {print NR, $0}' p
awk 'BEGIN {ORS = "|"} {print $1}' n
awk 'BEGIN {OFS = "-"; print "a", "b"; OFMT = "%.2f"; print 3.14159, 3.14159 ""}'
awk 'BEGIN {CONVFMT = "%.2f"; a = 3.14159; print a "", a}'
awk -f prog n
awk -v x=5 'BEGIN {print x + 1}'
awk -v 'x=a\tb' 'BEGIN {print x}'
awk '{print x, $1}' x=1 n x=2 n
awk '{print FILENAME, FNR, NR}' n w
awk 'BEGIN {while ((getline line < "w") > 0) n++; print n, line}'
awk 'BEGIN {while (getline < "w") print $1; close("w"); getline < "w"; print $2}'
awk 'BEGIN {print (getline x < "nosuch")}'
awk 'NR == 1 {getline; print} NR == 3 {getline z; print z, NR}' n
awk 'BEGIN {"echo a b" | getline; print $2; "echo c" | getline v; print v}'
awk 'BEGIN {while (("cat w" | getline l) > 0) print "+" l}'
awk '{print $2 | "sort"} END {close("sort"); print "last"}' n
awk '{print $1 > "out"} END {close("out"); while ((getline l < "out") > 0) print l}' n
awk '{print $1 >> "n2"}' n; cat n2
awk '{print $2 > $1 ".t"}' p; ls *.t
awk 'BEGIN {printf "%s\n", "x" > "o"; print "y" > "o"}'; cat o
awk 'BEGIN {print system("true"), system("false"); system("echo hi")}'
awk 'BEGIN {system("exit 3")}'
awk 'function f(x) {return x * 2} BEGIN {print f(4), f(f(1))}'
awk 'function fib(n) {return n < 2 ? n : fib(n - 1) + fib(n - 2)} BEGIN {print fib(12)}'
awk 'function fill(a, n,  i) {for (i = 0; i < n; i++) a[i] = i * i} BEGIN {fill(z, 4); print z[3], length(z)}'
awk 'function g(a) {a["k"] = 1} function f(a) {g(a)} BEGIN {f(q); print q["k"]}'
awk 'function f(a) {a = 5} BEGIN {b = 1; f(b); print b}'
awk 'function f() {next} {f(); print "never"} END {print "ok"}' n
awk 'function f(a,b) {print a, b; return} BEGIN {f(1); x = f(2, 3); print "[" x "]"}'
awk 'BEGIN { a = "x"; b = a++; print a, b }'
awk 'BEGIN {print length "x"}' e
awk 'BEGIN {print "a\tb\\n\"q\" \101 \/"}'
awk 'BEGIN {print "x" ~ "x", "abc" ~ /b.$/, "a+b" ~ /a\+b/}'
awk '/[/]root/ {print "slash"}' p
awk '/^$/ {print NR}' n
awk '$2 == "fig" || $2 == "pear" {print; c++} END {print c + 0}' n
awk 'BEGIN { print 1,
  2 }'
awk 'BEGIN { if (1 &&
  1) print "ok"  # note
}'
awk 'BEGIN { x["a"]; if ("a" in x) print "made" }'
awk 'BEGIN { print 10 % 3 * 2, 2 + 3 * 4 - 1, (2 + 3) * 4, 7 / 2, 6 / 2 }'
awk 'BEGIN { print 1==1, 1!=1, 2>=1 }'
awk 'BEGIN { $0 = "a b c"; print NF, $2; $5 = "e"; print; print NF }'
awk 'BEGIN { $3 = "x"; print; print NF }'
awk 'BEGIN {print substr("hello", 2, 0) "|" substr("", 1) "|"}'
awk '{ print > "/dev/stdout" }' n
awk 'BEGIN { print "err" > "/dev/stderr" }'
awk 'BEGIN { print ENVIRON["HOME"] != "" }'
awk 'BEGIN { print ARGC, ARGV[1], ARGV[2] }' x y
awk '{ $2 = toupper(substr($2, 1, 1)) substr($2, 2); print }' n
awk '{ t = $1; $1 = $2; $2 = t } 1' n
awk '{ a[NR] = $0 } END { for (i = NR; i > 0; i--) print a[i] }' n
awk '{ if ($1 > m) { m = $1; l = $0 } } END { print m, l }' n
awk 'NR % 2' n
awk '{ l = length($0); if (l > m) m = l } END { print m }' p
awk '{ print NR ")" , $0 }' n
awk '{ printf "%-10s %5.1f\n", $2, $3 }' n
awk 1 n
awk '' n
cat n | awk '{print $1}'
cat n | awk '{print $1}' -
cat n | awk '{print FILENAME $1}' w -
echo "1 2 3" | awk '{print $1 + $2 + $3}'
echo 5 | awk '{print $1 == 5.0, $1 == "5.0"}'
echo "a b" | awk '{print $1; print $2 > "f1"}'; cat f1
awk '{print $1' n
awk 'BEGIN {print 1 +}'
awk 'BEGIN {print 1/0}'
awk '{print $(-1)}' n
awk 'BEGIN {f(1)}'
awk 'BEGIN { print "x }'
awk '{print}' nosuch
awk '{print $1}' nosuch n
awk 'BEGIN { x = 1; x[1] = 2 }'
awk 'BEGIN {x = "("; print "a" ~ x}'
awk 'BEGIN { getline; print "got " $0; getline; print "got " $0 }' n
awk 'BEGIN { printf "%s" }'
awk 'BEGIN { printf "%d items\n", "3 apples" }'
awk 'BEGIN { print 017 + 1, "017" + 1, 0x11, 1e2, 08, 019 }'
awk 'BEGIN { print index("a.b", "."); print "a" > "/dev/null" }'
awk 'BEGIN { s = "x"; s = s s; s = s s; print s, length(s) }'
awk 'BEGIN { a = 1; b = 2; print a b, a+b, a" "b, a-b, a -b }'
awk '{ print; getline; }' n
awk 'BEGIN { while ("echo x y" | getline a) print a; print NR }'
awk 'BEGIN{a["b"]=1;for(i in a)delete a[i];print length(a)}'
awk 'BEGIN { print length("a" "bc") length("x") }'
awk '{ sum[$2] += $1 } END { for (k in sum) if (sum[k] > 5) print k, sum[k] }' n | sort
awk 'BEGIN { print substr("x", 1, 1) == "x" ? "same" : "not" }'
awk 'BEGIN { print !x, !x + 1, -x, +"3" }'
awk 'BEGIN { x = y = 3; print x, y; print (z = 4) + 1, z }'
awk 'BEGIN { n = 3; while (n --> 0) print n }'
awk 'BEGIN { print 1; # c
 print 2 } # d'
awk 'BEGIN { print int(1000000 * 1.1), 2^31, 2^53, 1e300 * 10 }'
awk 'BEGIN { print 3 " " 4 > "f2"; close("f2"); while ((getline < "f2") > 0) print $2 }'
awk 'BEGIN{split("c a b",a);n=length(a);for(i=1;i<=n;i++)for(j=i+1;j<=n;j++)if(a[j]<a[i]){t=a[i];a[i]=a[j];a[j]=t};for(i=1;i<=n;i++)printf "%s ",a[i];print ""}'
'''


def cases():
    out = []
    for ln in CASES.strip().split("\n"):
        if out and out[-1].count("'") % 2:
            out[-1] += "\n" + ln
        else:
            out.append(ln)
    return out


def real(code):
    d = tempfile.mkdtemp()
    try:
        for n, t in FILES.items():
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        p = subprocess.run(["bash", "--norc", "-c", "shopt -s expand_aliases; awk() { gawk \"$@\"; }\n" + code], cwd=d, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"PATH": os.environ["PATH"], "HOME": d, "LC_ALL": "C"}, timeout=10)
        return p.stdout, p.returncode
    finally:
        shutil.rmtree(d)


def ours(code):
    sh, t = mk()
    for n in sh.vfs.listdir(sh.cwd):
        sh.vfs.remove(sh.cwd + "/" + n)
    for n, x in FILES.items():
        sh.vfs.write(sh.cwd + "/" + n, x)
    sh._sink = box = [""]
    sh.stdin = [""]
    sh.execute(code)
    sh.flush_out()
    d = box[0]
    return (d if isinstance(d, str) else "".join(d)), sh.status, t.text


@unittest.skipUnless(shutil.which("gawk"), "needs gawk")
class AwkTests(unittest.TestCase):
    def test_like_the_real_one(self):
        bad = []
        for c in cases():
            w = real(c)
            try:
                g = ours(c)
            except Exception as e:
                g = ("raised %r" % e, -1, "")
            out = w[0]
            if out and not out.endswith("\n") and g[0].endswith("\n"):
                out += "\n"
            if out != g[0] or w[1] != g[1]:
                bad.append("%s\n   real: %r\n   ours: %r" % (c, w, g))
        self.assertEqual(bad, [], "\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
