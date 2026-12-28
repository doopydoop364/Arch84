"""Arrays, declare, trap, exec, pipefail, ** and the special variables: each line must do what bash does."""
import shutil
import subprocess
import tempfile
import os
import unittest
import test_arch84 as T

SAME = r"""
a=(x "y z" w); echo ${a[1]} ${#a[@]} $a ${#a[1]} ${a[-1]}
a=(1 2 3); a+=(4 5); a[9]=z; echo ${a[@]} / ${!a[@]} / ${#a[@]}
a=("p q" r); for i in "${a[@]}"; do echo "<$i>"; done
a=("p q" r); for i in ${a[@]}; do echo "<$i>"; done
a=(); echo ${#a[@]}; for i in "${a[@]}"; do echo no; done; echo end
a=(a b c d e); echo ${a[@]:1:2} "${a[@]: -2}" ${a[@]/c/X} ${a[@]^^}
a=(one.txt two.txt); echo ${a[@]%.txt} ${a[0]%.txt} ${a[1]:1:2}
a=(1 2 3); unset 'a[1]'; echo ${a[@]} ${!a[@]}; unset a; echo "[${a[@]}]"
a=(5 6 7); i=1; echo ${a[i]} ${a[$i+1]} ${a[$((i-1))]} $((a[2] * 2)); ((a[0]++)); echo ${a[0]}
a[3]=q; a[1]=w; echo "${a[*]}"; a[1]+=x; echo ${a[1]}
a=([5]=v [2]=t u); echo ${!a[@]} ${a[@]}
a=(x y); a=z; echo ${a[@]}
declare -A m; m[one]=1; m[two]=2; echo ${m[one]} ${#m[@]} ${m[two]} [${m[none]}]
declare -A m=([a b]=1 [c]=2); k="a b"; echo ${m[$k]} "${m["a b"]}"; unset "m[c]"; echo ${#m[@]} "${!m[@]}"
f() { local a=(1 2); a+=(3); echo ${a[@]}; }; a=(9); f; echo ${a[@]}
a=(1 2); (a+=(3); echo ${#a[@]}); echo ${#a[@]}
a=(1 2); b=("${a[@]}" 3); echo ${#b[@]}; if true; then c=(q r); echo ${c[1]}; fi
if true; then a=(x
y z); echo ${#a[@]}; fi
declare -i n=2+3; n+=4; echo $n; n=n*2; echo $n
declare -u s=abc; echo $s; declare -l t=ABC; echo $t
declare -r x=5; echo $x; declare -p x
a=(1 "b c"); declare -p a; declare -x E=1; declare -p E
A=B; B=7; echo ${!A}; p=a; a=(3 4); p=a[1]; echo ${!p}
ab1=1; ab2=2; echo ${!ab*}
set -- p "q r" s; echo "${@:2}" ${#@} "${@: -1}"; for i in "${@:1:2}"; do echo "<$i>"; done
false | true; echo $? ${PIPESTATUS[@]}; true | false | true; echo ${PIPESTATUS[1]}
set -o pipefail; false | true; echo $?; true | true; echo $?; set +o pipefail; false | true; echo $?
echo $'a\tb\n\x41 it\'s' "c $'d'"
trap 'echo bye' EXIT; echo hi
trap 'echo bye $?' EXIT; exit 3
trap 'echo bad' ERR; false; true; false || true; if false; then :; fi; echo ok
trap 'echo x' EXIT; trap - EXIT; trap 'a b' TERM; trap -p TERM; trap -p EXIT
(trap 'echo sub' EXIT; echo in); echo out
exec echo gone; echo never
trap 'echo end' EXIT; echo x; exec echo last; echo never
exec > out.txt; echo one; echo two; exec >&2
( exec > o.txt; echo one ); cat o.txt; echo shown
mkdir -p d/e; touch d/e/f.x d/g.x h.x; shopt -s globstar 2>/dev/null; echo **/*.x; echo d/**
touch Ab1 c2 d-; echo [[:upper:]]*; echo *[[:digit:]]; echo *[![:alnum:]]; case x in [[:alpha:]]) echo yes;; esac
printf 'a\nb c\n\nd\n' > l; mapfile -t q < l; echo ${#q[@]} "${q[1]}" "[${q[2]}]"; readarray -t -n 2 -s 1 r < l; echo ${#r[@]}
read -a w <<< "one two  three"; echo ${#w[@]} ${w[2]}; IFS=: read -ra v <<< "a::b"; echo ${#v[@]}
read -r a b <<< "x y"; echo $a-$b
echo one two; echo $_
set -eu; echo $-  | grep -c e
echo $PPID | grep -c .
ls /nonexist |& grep -c nonexist
export Q=(1 2); echo ${Q[1]}; export V="a  b"; echo "$V"; W="c d"; export V=$W; echo $V
local_test() { declare z=1; local -i k=2*3; echo $z $k; }; local_test; echo "[$z]"
x=1; x+=2; echo $x; echo "${x[0]}" ${#x[@]}
a=(1 2 3); echo "$a and ${a[2]}s"; echo "${a[@]}x" "n${#a[@]}"
a=(b=c "d=e"); echo ${a[0]} ${a[1]}; b[0]="x=y"; echo ${b[0]}
[[ a=b =~ ^(a)=(b)$ ]] && echo ${BASH_REMATCH[2]} ${#BASH_REMATCH[@]}
while read -r l; do a+=("$l"); done <<< $'p\nq'; echo ${#a[@]}
s="a,b,c"; IFS=, read -ra t <<< "$s"; printf '%s\n' "${t[@]}"
a=(3 1 2); sorted=($(printf '%s\n' "${a[@]}" | sort)); echo ${sorted[@]}
echo ${x:-d} ${nope:+e} "${nope:-"f g"}"
set -e; false || true; false || true; echo on; false; echo off
printf '\x41\101\n'; echo -e 'a\x42'
printf '1\n2\n3\n' | { mapfile -t -n 1 a; read -r b; mapfile -t c; echo ${a[@]} / $b / ${c[@]}; }
func() { echo $#; }; e=(); func "${e[@]}"; func "a${e[@]}b"
"""


def lines():
    out = []
    for ln in SAME.strip("\n").split("\n"):
        if out and out[-1].count("(x") and out[-1][-2:] == "(x":
            out[-1] += "\n" + ln
        else:
            out.append(ln)
    return out


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class LikeBash(unittest.TestCase):
    def ours(self, text):
        sh, t = T.mk()
        sh.vfs.write("/tmp/s", text + "\n")
        sh.execute("mkdir -p /tmp/w; cd /tmp/w")
        sh._sink = box = [""]
        sh._esink = [""]
        sh.execute("sh /tmp/s")
        sh.flush_out()
        return box[0] if isinstance(box[0], str) else "".join(box[0]), sh.status

    def test_each_line(self):
        for text in lines():
            with self.subTest(text), tempfile.TemporaryDirectory() as d:
                p = subprocess.run(["bash", "-c", text], cwd=d, capture_output=True, text=True, env={"PATH": os.environ["PATH"], "LC_ALL": "C"})
                self.assertEqual(self.ours(text), (p.stdout, p.returncode))


class Own(unittest.TestCase):
    def run_(self, text):
        sh, t = T.mk()
        T.run(sh, t, text)
        return t.text, sh

    def test_readonly(self):
        for ln in ("r=2", "unset r", "read r <<< 3", "for r in 1; do :; done", "export r=3", "declare r=4", "((r=3))", "r+=1"):
            text, sh = self.run_("readonly r=1; " + ln + "; echo $r")
            self.assertIn("readonly variable", text, ln)
            self.assertEqual(text.split("\n")[-2], "1", ln)

    def test_not_exported_and_not_in_scripts(self):
        text, sh = self.run_("a=(1 2); readonly k=1; env; printenv; sh -c 'echo [${a[1]}] [$k]; k=2; echo $k'")
        self.assertNotIn("\x1c", text)
        self.assertNotIn("\x01", text)
        self.assertTrue(text.endswith("[] []\n2\n"), text)

    def test_set_lists_arrays(self):
        self.assertIn('a=([0]="1" [1]="2 3")\n', self.run_('a=(1 "2 3"); set')[0])
        self.assertIn("pipefail        on", self.run_("set -o pipefail; set -o")[0])

    def test_int(self):
        import A84SE
        sh, t = T.mk()
        n = []

        def poll(now=False):
            n.append(1)
            if len(n) == 3:
                raise KeyboardInterrupt()
        sh.poll = poll
        sh.vfs.write("/tmp/s", "trap 'echo caught' INT\necho a\necho b\necho c\n")
        T.run(sh, t, "sh /tmp/s")
        self.assertIn("caught\n", t.text)
        self.assertIn("c\n", t.text)

    def test_errors(self):
        self.assertIn("invalid signal", self.run_("trap x FOO")[0])
        self.assertIn("bad array subscript", self.run_("a=(1); a[-5]=2")[0])
        self.assertIn("invalid option name", self.run_("set -o nope")[0])

    def test_lineno(self):
        sh, t = T.mk()
        sh.vfs.write("/tmp/s", "echo $LINENO\n\n# x\necho $LINENO\n")
        self.assertEqual(T.run(sh, t, "sh /tmp/s") or t.text, "1\n4\n")


if __name__ == "__main__":
    unittest.main()
