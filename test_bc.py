#!/usr/bin/env python3
"""bc compared with GNU bc: same output. (Ours never breaks long numbers over lines: the screen does.)"""
import random
import shutil
import subprocess
import unittest

from test_pipes import mk

PLAIN = r'''
0.00
scale=2; 0/3
-1/3
1.50*1.50
scale=3; 7%2.5
-7%3; 7%-3; 7.5%2
2^-2
scale=5;2^-2;3^-3;(-2)^-3
2^100
sqrt(2); sqrt(16); sqrt(0); sqrt(2.25)
scale=10;sqrt(2)
a=5
(a=5)
a=5;a++;a;++a;a--;--a
1.5^2;1.5^3;1.55^2
length(12.34);scale(1.230);length(0);length(.001);length(100)
obase=16;255;-255;4096
obase=2;5.5;10;0.1
ibase=16;FF;A;1.8
ibase=2;101;1.1;9
obase=16;scale=4;1/3;10/3
obase=20;399;12345;1.5
obase=100;12345;-7
1<2;2<1;2<=2;3>=4;1==1.0;1!=1
!3;!0;1&&0;1&&2;0||0;0||3
print "hi",3,"\n"
print "a\tb\\c\q",1+1,"\n"
"abc"
"abc";1
2^3^2
-2^2;2-3;-2-3;- -3
2^200*2^200
-.5;.5;0.5;-0.25*2
define f(x){return(x*x);} f(3)
define f(x){auto y;y=x+1;return y;} f(3);y
define f(n){if(n<=1)return 1;return n*f(n-1);} f(10)
define f(a,b){return a-b;} f(5,3)
define f(x){x=x+1;} f(1)
define f(x){x=x+1;return x;} x=7;f(1);x
for(i=0;i<3;i++) i
for(i=0;i<3;i++) {i;i*i}
for(i=0;i<9;i++) {if(i==2)continue;if(i>4)break;i}
i=0;while(i<3){i=i+1;if(i==2)continue;i}
for(i=0;i<3;i++)for(j=0;j<2;j++)i*10+j
i=5;while(i>0)i-=2;i
if(0) 1 else 2
if(1) 1 else 2
if(1){1;2}else{3}
if(0) if(1) 1 else 2
last+1
5;.+1;last*2
x[2]=7;x[2];x[3];x[1+1]
for(i=0;i<5;i++)x[i]=i*i;x[4]+x[3]
1.0000;1.10;100
100/3.0;scale=2;100/3.0;22/7;-22/7
scale=2;-0.004*1;0.05*0.05
10 /* c */ +1 # x
1;halt;2
1;2;quit
a=b=3;a;b;a+=2;a;a*=3;a;a/=2;a;a%=4;a;a^=3;a;a-=1;a
1+2*3-4/2;(1+2)*3;10-3-2;100/10/2
3*-2;3+-2;5--2
scale=20;1/7
scale=3;a=1/3;scale=6;a;a*3;a/3
scale;scale=4;scale;scale=2.7;scale
ibase;obase;ibase=8;17;obase
i=3;i++ + 2;i
1.23456789*9.87654321;scale=4;1.23456789*9.87654321
x=1;x=x+1;x
0-0.5;-1.5+1
1 <
define
99999999999999999999999999+1
12345678901234567890/987654321
1.5%1;scale=3;1.5%1;10%.3
'''
MATHS = r'''
s(1);c(1);a(1)*4;l(2);e(1)
e(-3.5);e(0);e(.5);e(10);e(20)
l(0);l(-1);l(1);l(.001);l(1000);l(10)/l(2)
scale=5;s(10);c(10);a(10);e(2);l(3)
a(100);a(-1);a(0);a(.1)
s(-2.5);s(0);c(0);s(100);c(-3)
1/3;scale
scale=3;e(1);l(7)
define p(x,y){return e(y*l(x));} scale=8;p(2,.5)
scale=30;4*a(1)
'''
BLOCKS = ["define f(n) {\n  auto i, s\n  s = 0\n  for (i = 1; i <= n; i++) {\n    s = s + i\n  }\n  return (s)\n}\nf(100)\nf(3)\n",
          "/* a long\ncomment */ 1+1\n", "1+\\\n2\n", "a=1\nwhile (a < 50) {\na = a * 2\n}\na\n", "1/0\n5\n", "foo(1)\n6\n",
          "1=2\n7\n", "sqrt(-1)\n8\n", "define g(x) {\nif (x > 2) {\nreturn 1\n}\nreturn 0\n}\ng(1);g(3)\n", "\n\n3\n\n"]


def real(text, lib):
    return subprocess.run(["bc"] + ["-l"] * lib, input=text, capture_output=True, text=True, timeout=10,
                          env={"BC_LINE_LENGTH": "0", "PATH": "/usr/bin:/bin"}).stdout


def ours(text, lib):
    sh, t = mk()
    sh.vfs.write("/t", text)
    sh.execute("bc " + "-l " * lib + "< /t > /o 2> /e")
    if "Traceback" in t.text:
        raise AssertionError(t.text)
    return sh.vfs.read("/o")


@unittest.skipUnless(shutil.which("bc"), "needs bc")
class BcTests(unittest.TestCase):
    def same(self, text, lib=False):
        with self.subTest(text):
            self.assertEqual(ours(text, lib), real(text, lib))

    def test_lines(self):
        for ln in PLAIN.strip().split("\n"):
            self.same(ln + "\n")

    def test_several_lines(self):
        for t in BLOCKS:
            self.same(t)

    def test_the_maths_functions(self):
        for ln in MATHS.strip().split("\n"):
            self.same(ln + "\n", True)

    def test_cosine(self):
        # GNU bc is off by a few in the last digits: ours must be the true value, cut off
        import math
        for i in range(60):
            x = round(i * 0.31 - 9, 2)
            self.assertAlmostEqual(float(ours("scale=9;c(%.2f)\n" % x, True)), math.cos(x), delta=1e-9)

    def test_random_sums(self):
        r = random.Random(84)

        def num():
            return r.choice(("%d", "%d", "%.1f", "%.3f")) % r.uniform(0, r.choice((5, 1000)))

        def term(n):
            if n == 0:
                return num()
            return r.choice(("(%s%s%s)", "%s%s%s")) % (term(n - 1), r.choice("+-*/%<>"), term(r.randrange(n)))
        for i in range(150):
            self.same("scale=%d;%s\n" % (r.randrange(8), term(r.randrange(1, 4))))
        for i in range(60):
            self.same("scale=%d;%s(%s%.3f)\n" % (r.randrange(1, 25), r.choice("sae"), r.choice(("", "-")), r.uniform(0, 9)), True)
            self.same("scale=%d;l(%.4f)\n" % (r.randrange(1, 25), r.uniform(0.0002, 90)), True)
            self.same("scale=%d;obase=%d;%.3f/7\n" % (r.randrange(9), r.randrange(2, 40), r.uniform(0, 9999)))

    def test_errors_and_status(self):
        sh, t = mk()
        sh.execute("echo 1/0 | bc; echo '1+' | bc; bc -x; echo $?; bc /no; echo $?")
        self.assertEqual(t.text, "E:bc: Divide by zero\nE:bc: syntax error\nE:usage: bc [-l] [FILE...]\n1\n"
                                 "E:bc: File /no is unavailable.\n1\n")


if __name__ == "__main__":
    unittest.main()
