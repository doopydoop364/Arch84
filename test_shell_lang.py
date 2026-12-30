"""The shell language where bash cannot be the judge: CLEAR, unfinished lines, typed input, saved state."""
import unittest

from test_pipes import T, mk
import A84BT


class Keys(T):
    """A terminal with keys: typed lines (None = CLEAR on an empty line) and a CLEAR that is held after n looks."""
    def __init__(self, lines=(), hold=None):
        T.__init__(self)
        self.lines_in = list(lines)
        self.hold = hold
        self.prompts = []

    def cancelled(self):
        if self.hold is None:
            return False
        self.hold -= 1
        return self.hold <= 0

    def readline(self, prompt, ed):
        self.prompts.append(prompt)
        if not self.lines_in:
            raise EOFError()
        x = self.lines_in.pop(0)
        if x is None:
            ed.cancel = True
            return ""
        return x

    def echo(self, s):
        pass

    def safe_key(self, tick=None):
        return False

    def close(self):
        pass


def session(lines=(), hold=None):
    sh, t = mk()
    k = Keys(lines, hold)
    sh.term = k
    return sh, k


class CancelTests(unittest.TestCase):
    def test_held_clear_stops_an_endless_loop_and_leaves_no_state(self):
        for line in ("while true; do X=1; done", "while true; do cat < /etc/hostname | cat; done > /tmp/f",
                     "f() { f2; }; f2() { while :; do :; done; }; f", "for ((;;)); do :; done", "X=$(while :; do :; done)",
                     "sleep 100", "yes > /dev/null; while :; do :; done", "(while :; do cd /; done)"):
            sh, t = session(hold=30)
            home = sh.cwd
            with self.assertRaises(KeyboardInterrupt, msg=line):
                sh.execute(line)
            sh.stopped()
            self.assertEqual((sh._sink, sh._esink, sh.stdin, sh._loop, sh._depth, sh.locals, sh.cwd, sh._jump),
                             (None, None, None, 0, 0, None, home, ""), line)
            self.assertEqual(sh.status, 130)
            t.hold = None
            t.text = ""
            sh.execute("echo ok")
            self.assertEqual(t.text, "ok\n")

    def test_a_loop_in_a_startup_file_can_be_stopped(self):
        sh, t = session(hold=40)
        sh.vfs.write("/home/evo/.ashrc", "A=1\nwhile true; do :; done\nB=1\n")
        sh.startup()
        self.assertEqual(sh.k.env.get("A"), "1")
        self.assertFalse(sh._starting)

    def test_clear_goes_back_to_the_prompt(self):
        sh, t = session(["while :; do :; done", "echo next"], hold=20)
        sh.vfs.write("/home/evo/.hushlogin", "")
        real = t.cancelled
        t.cancelled = lambda: False if t.text.count("^C") else real()
        sh.run()
        self.assertIn("^C\nnext\n", t.text)


class UnfinishedTests(unittest.TestCase):
    def go(self, *lines):
        sh, t = session(lines)
        sh.vfs.write("/home/evo/.hushlogin", "")
        sh.run()
        return t

    def test_the_prompt_asks_for_the_rest(self):
        for lines, out in ((["for i in 1 2", "do echo $i", "done"], "1\n2\n"), (['echo "a', 'b"'], "a\nb\n"),
                           (["echo a |", "cat"], "a\n"), (["cat <<E", "x", "E"], "x\n"), (["echo a \\", "b"], "a b\n"),
                           (["f() {", "echo f", "}", "f"], "f\n"), (["true &&", "echo y"], "y\n")):
            t = self.go(*lines)
            self.assertIn(out, t.text, lines)
            self.assertIn("> ", t.prompts, lines)

    def test_clear_gives_up_the_unfinished_command(self):
        t = self.go("if true", None, "echo next")
        self.assertIn("^C\nnext\n", t.text)

    def test_the_end_of_a_script_is_an_error_not_a_question(self):
        sh, t = session(["never"])
        sh.vfs.write("/tmp/s", "echo a\nif true; then\necho b\n")
        self.assertEqual(sh.run_script(sh.vfs.lines("/tmp/s"), ["s"]), 2)
        self.assertEqual(t.prompts, [])
        self.assertEqual(t.text, "a\nE:ash: syntax error: unexpected end of file\n")


class TypingTests(unittest.TestCase):
    def test_cat_into_a_file_reads_what_is_typed(self):
        sh, t = session(["one", "", "two", None])
        sh.execute("cat > f")
        self.assertEqual(sh.vfs.read("/home/evo/f"), "one\n\ntwo\n")

    def test_each_command_asks_for_its_own_input(self):
        for line, out in (("cat; cat", "a\nb\nc\n"), ("{ sort -; echo =; cat - -; }", "a\nb\n=\nc\n"), ("cat > /tmp/f; read x; echo =$x", "=c\n"),
                          ("xargs echo; cat", "a b\nc\n"), ("sed 1q; cat; cat", "a\nb\nc\n")):
            sh, t = session(["a", "b", None, "c", None, None])
            sh.execute(line)
            self.assertEqual(t.text, out, line)
            self.assertIsNone(sh.stdin, line)

    def test_read_asks_and_clear_is_the_end(self):
        sh, t = session(["ann b", None])
        sh.execute('read -p "Name? " a b; echo "$b $a"; read c; echo $?')
        self.assertEqual(t.text, "b ann\n1\n")
        self.assertEqual(t.prompts, ["Name? ", ""])


class PythonTests(unittest.TestCase):
    def test_output_before_a_capture_is_not_part_of_it(self):
        sh, t = session([])
        sh.execute("python -c 'from A84SX import capture; print(1); x = capture(sh, \"echo 2\"); print(3, x)'")
        self.assertEqual(t.text, "1\n3 2\n")

    def test_prompt(self):
        sh, t = session(["x = 20", "x + 1", "for i in range(2):", "  print(i)", "", "nosuch", "_ * 2", "exit()"])
        sh.execute("python; echo $?")
        self.assertIn("21\n0\n1\nE:NameError: name 'nosuch'", t.text)
        self.assertTrue(t.text.endswith("42\n0\n"), t.text)

    def test_file_with_input_pipe_and_status(self):
        sh, t = session(["bob"])
        sh.vfs.write("/usr/bin/hey", "#!/usr/bin/python\nn = input('who? ')\nprint('hi', n, argv[1:])\nraise SystemExit(4)\n")
        sh.execute("hey a 'b c' | tr a-z A-Z; hey 2>&1 | cat; echo $?")
        self.assertIn("HI BOB ['A', 'B C']\n", t.text)
        sh.execute("python /no; echo $?; python -c 'raise ValueError(3)'; echo $?; echo 'print(1)' | python")
        self.assertTrue(t.text.endswith("2\nE:ValueError: 3\n1\n1\n"), t.text)


    def test_a_python_program_without_room_for_python(self):
        import A84EX
        sh, t = session([])
        sh.vfs.write("/usr/bin/hey", "#!/usr/bin/python\nprint(1)\n")

        def full(name):
            raise MemoryError()
        keep, fn = A84EX.load_command, A84EX.COMMANDS.pop("python", None)
        A84EX.load_command = full
        try:
            sh.execute("hey; echo $?")
        finally:
            A84EX.load_command = keep
            if fn is not None:
                A84EX.COMMANDS["python"] = fn
        self.assertTrue(t.text.endswith("python: out of memory loading A84A1\n1\n"), t.text)


class DeviceImportTests(unittest.TestCase):
    def test_modules_import_only_what_the_calculator_has(self):
        """An import the calculator cannot satisfy costs about 18 s: it searches every file first."""
        import ast, deploy, os
        known = {"gc", "sys", "time", "math", "ti_system", "ti_draw", "ti_sys", "ti_graphics", "random", "urandom", "builtins"}
        for name in list(deploy.MODULES) + ["ARCH84"]:
            with open(os.path.join(os.path.dirname(os.path.abspath(deploy.__file__)), name + ".py")) as f:
                tree = ast.parse(f.read())
            for n in ast.walk(tree):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) else []
                for m in mods:
                    self.assertTrue(m in known or m in deploy.MODULES, name + " imports " + m)


class KeyTests(unittest.TestCase):
    """Keys pressed while the calculator is busy arrive together: none may be lost."""
    def term(self, codes):
        import A84UI

        class Queue:
            def get_key(self, wait):
                if codes:
                    return codes.pop(0)
                if wait:
                    raise EOFError()
                return 0
        return A84UI.TiTerm(Queue())

    def test_fast_typing_is_kept_in_order(self):
        t = self.term([21, 31, 43, 64, 52, 41, 75, 31])         # "clear" with the alpha lock
        got = ""
        try:
            while True:
                got += t.translate(t.read_key()) or ""
        except EOFError:
            pass
        self.assertEqual(got, "clear")

    def test_a_held_key_is_one_key(self):
        t = self.term([105, 105, 105, 105])
        self.assertEqual(t.read_key(), 105)
        self.assertRaises(EOFError, t.read_key)

    def test_clear_stops_a_command_and_other_keys_wait(self):
        t = self.term([43, 64])
        self.assertFalse(t.cancelled())
        self.assertEqual((t.read_key(), t.read_key()), (43, 64))
        t = self.term([43, 45])
        self.assertTrue(t.cancelled())
        self.assertEqual(t.keys, [])


class StateTests(unittest.TestCase):
    def test_only_exported_variables_are_listed_or_reach_a_script(self):
        sh, t = session()
        sh.vfs.write("/usr/bin/show", 'echo "[$A][$B]"; A=9; cd /; alias zz=ls\n')
        sh.execute("A=1; export B=2; show; echo $A; pwd; env | grep A=; env | grep B=")
        self.assertEqual(t.text, "[][2]\n1\n/home/evo\nB=2\n")

    def test_env_does_not_choke_on_script_arguments(self):
        sh, t = session()
        sh.execute("sh -c 'env' a b c > /tmp/o")
        self.assertIn("USER=evo", sh.vfs.read("/tmp/o"))
        self.assertEqual(t.text, "")

    def test_more_than_nine_arguments(self):
        sh, t = session()
        sh.execute("set -- a b c d e f g h i j k; echo $1 ${10} ${11} $10 $#")
        self.assertEqual(t.text, "a j k a0 11\n")

    def test_errors_appear_in_order_and_scripts_print_as_they_run(self):
        sh, t = session()
        sh.execute("sh -c 'echo a; cat /no; echo b'")
        self.assertEqual(t.text, "a\nE:cat: /no: No such file or directory\nb\n")

    def test_an_alias_may_hold_more_than_one_command_and_work_after_a_pipe(self):
        sh, t = session()
        sh.execute("alias two='echo 1; echo 2'")
        sh.execute("alias up='tr a-z A-Z'")
        sh.execute("two; echo a | up")
        self.assertEqual(t.text, "1\n2\nA\n")

    def test_set_x_shows_commands(self):
        sh, t = session()
        sh.execute("sh -x -c 'A=1 echo hi'")
        self.assertEqual(t.text, "E:+ A=1 echo hi\nhi\n")

    def test_endless_recursion_is_an_error_not_a_crash(self):
        sh, t = session()
        sh.execute("f() { f; }")
        sh.execute("f; echo $?")
        self.assertIn("nested too deeply", t.text)
        sh.execute("echo ok")
        self.assertTrue(t.text.endswith("ok\n"))


class ShortageTests(unittest.TestCase):
    def test_a_script_stops_when_a_block_cannot_be_read(self):
        # going on would run the rest of the `if` without its condition
        import test_arch84 as T
        sh, t = T.mk()
        sh.vfs.write("/home/evo/s", "echo one\nif false\nthen\necho BAD\nrm -r /home/evo\nfi\necho after\n")
        real = sh.helper

        def helper(name):
            if name == "A84SR":
                raise MemoryError
            return real(name)
        sh.helper = helper
        self.assertEqual(T.run(sh, t, "sh s"), "one\nash: out of memory\n")
        self.assertNotEqual(sh.status, 0)
        self.assertTrue(sh.vfs.isfile("/home/evo/s"))
        self.assertEqual(T.run(sh, t, "echo still here"), "still here\n")
        self.assertEqual(T.run(sh, t, "source s; echo no") , "one\nash: out of memory\n")
        sh._jump = ""
        self.assertTrue(sh.running)


if __name__ == "__main__":
    unittest.main()
