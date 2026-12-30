# COMMAND &, jobs, fg, wait, kill. time.job is the flash build's (native/mpflash/port/arch84_job.c); here threads stand in for its stacks, only
# one of them runs at a time, and the turn changes only where somebody sleeps: as for Arch84's own code on the calculator.
import sys
import threading
import time
import unittest
from unittest import mock

import A84C5
import A84D1
import A84EN
import A84FS
import A84JR
import A84PJ
import A84SP
import A84SY
import A84TM
from A84CD import BUSY, COMMANDS, JOBS, NOTES
from test_arch84 import mk, run

sleep = time.sleep


class Turns:
    def __init__(self):
        self.on = {0: threading.Event()}
        self.now = 0
        self.kills = set()
        self.hook = None
        self.clock = None           # else: seconds that pass only while the prompt sleeps, so a busy PC changes nothing

    def turn(self, end=False):
        me = self.now
        ids = sorted(self.on)
        to = ids[(ids.index(me) + 1) % len(ids)]
        if end:
            del self.on[me]
        if to == me:
            return
        mine = None if end else self.on[me]
        self.now = to
        self.on[to].set()
        if end:
            return
        mine.wait()
        mine.clear()
        self.arrived(me)

    def arrived(self, me):
        self.hook(me)
        if me in self.kills:
            self.kills.discard(me)
            raise KeyboardInterrupt()

    def sleep(self, s):
        now = time.monotonic if self.clock is None else lambda: self.clock
        t = now() + s
        while True:
            if self.clock is not None and self.now == 0:
                self.clock += min(s, 0.25)
            self.turn()
            if now() >= t:
                return
            if self.clock is None:
                sleep(0.0005)

    def job(self, *a):
        if len(a) == 2 and a[1] is None:
            self.hook = a[0]
            return 0
        if isinstance(a[0], int):
            self.kills.add(a[0])
            return 0
        free = [i for i in range(1, 5) if i not in self.on]
        if not free:
            return 0
        n, me = free[0], self.now
        self.on[n] = threading.Event()

        def body():
            try:
                self.arrived(n)
                a[0]()
            finally:
                self.turn(True)
        self.now = n
        threading.Thread(target=body, daemon=True).start()
        self.on[me].wait()
        self.on[me].clear()
        self.arrived(me)
        return n


class JobTests(unittest.TestCase):
    def setUp(self):
        self.turns = Turns()
        time.job, time.sleep = self.turns.job, self.turns.sleep
        self.sh, self.t = mk()

    def tearDown(self):
        A84PJ.stop(JOBS)
        JOBS.clear()
        A84PJ.live()
        del time.job
        time.sleep = sleep

    def r(self, *lines):
        for l in lines:
            out = run(self.sh, self.t, l)
        return out

    def test_starts_and_goes_on(self):
        self.assertEqual(self.r("sleep 0.2 &"), "[1] 101\n")
        self.assertEqual(self.r("jobs"), "[1] Running  sleep 0.2\n")
        self.assertEqual(self.r("echo here"), "here\n")
        self.assertEqual(self.r("wait; jobs"), "[1] Done  sleep 0.2\n")
        self.assertEqual(self.r("jobs"), "")

    def test_the_bar_says_how_many(self):
        bars = []
        with mock.patch.dict(sys.modules, {"ti_system": mock.Mock(bar=bars.append)}):
            self.r("sleep 0.1 &", "sleep 0.4 &")
            self.assertEqual(bars[-1], "ARCH84  2 jobs")
            self.r("sleep 0.2")
            self.assertEqual(bars[-1], "ARCH84  1 job")
            self.r("sleep 0.5")
            self.assertEqual(bars[-1], "ARCH84")

    def test_a_message_stays_in_the_bar_when_jobs_end(self):
        bars = []
        with mock.patch.dict(sys.modules, {"ti_system": mock.Mock(bar=lambda *a: bars.append(a[0]) if a else 0)}):
            self.r("sleep 0.3 & (sleep 0.1; notify-send Tea ready) &")
            n = len(JOBS)
            while A84PJ.live():
                time.sleep(0.05)
            self.assertEqual((n, NOTES, bars[-1]), (2, ["Tea: ready"], "Tea: ready"))
            self.sh.helper("A84D1").show_notes(self.sh)         # (before the next prompt)
            self.assertEqual((NOTES, bars[-1]), ([], "ARCH84"))

    def test_output_waits_for_fg(self):
        self.assertEqual(self.r("{ sleep 0.05; echo late; } &"), "[1] 101\n")
        self.assertEqual(self.r("echo now"), "now\n")
        self.assertEqual(self.r("fg"), "{ sleep 0.05; echo late; }\nlate\n")
        self.assertEqual(self.r("fg"), "fg: current: no such job\n")

    def test_output_to_a_file(self):
        self.r("(sleep 0.02; echo x) > f &", "wait")
        self.assertEqual(self.r("cat f"), "x\n")

    def test_the_job_has_its_own_variables_and_folder(self):
        self.r("a=1", "{ a=2; cd /etc; sleep 0.05; pwd > /tmp/p; echo $a > /tmp/a; } &")
        self.assertEqual(self.r("sleep 0.02; echo $a; pwd"), "1\n/home/evo\n")
        self.r("b=3", "wait")
        self.assertEqual(self.r("echo $a $b; pwd; cat /tmp/p /tmp/a"), "1 3\n/home/evo\n/etc\n2\n")

    def test_variables_of_a_pipeline_that_waits(self):
        # each one's variables come back after the turn of the other, and do not undo what the other set
        self.r("{ x=5; sleep 0.05 | cat; echo $x > /tmp/x; } &", "y=7", "wait")
        self.assertEqual(self.r("echo $y [$x]; cat /tmp/x"), "7 []\n5\n")

    def test_status_and_number(self):
        self.r("(exit 3) &")
        self.assertEqual(self.r("echo $!; wait $!; echo $?"), "101\n3\n")
        self.assertEqual(self.r("wait 555; echo $?"), "wait: 555: no such job\n127\n")

    def test_kill(self):
        self.r("sleep 100 &")
        self.assertEqual(self.r("kill -0 $! && echo there"), "there\n")
        self.assertEqual(self.r("kill %1; wait; jobs"), "[1] Terminated  sleep 100\n")
        self.assertEqual(self.r("kill %1"), "kill: %1: no such job\n")
        self.assertIn("exit", self.r("kill 84"))

    def test_an_endless_loop_does_not_stop_the_prompt(self):
        self.r("i=0; while true; do i=$((i+1)); echo $i > /tmp/i; done &")
        self.r("sleep 0.05")
        self.assertEqual(self.r("echo ok; kill %1; wait; echo end"), "ok\nend\n")
        self.assertGreater(int(self.r("cat /tmp/i")), 1)
        self.assertEqual(self.r("echo [$i]"), "[0]\n")        # (only what stands before the `&` list was ours)

    def test_what_an_ampersand_takes_along(self):
        self.r("echo a > /tmp/1; sleep 0.02 && echo b > /tmp/2 & echo c > /tmp/3")
        self.assertEqual(self.r("cat /tmp/1 /tmp/3; ls /tmp"), "a\nc\n1  3\n")
        self.r("wait")
        self.assertEqual(self.r("cat /tmp/2"), "b\n")
        self.assertEqual(self.r("echo x 2>&1; echo 'a & b' a\\&b \"&\""), "x\na & b a&b &\n")
        self.assertIn("syntax error near &", self.r("& echo a"))

    def test_into_a_pipe_or_a_command_substitution(self):
        # what bash 5.2 prints: the job writes into the pipe or $( ), which waits for it. They were the
        # pipe's own jobs: no "[1] 101" for them, and `jobs` doesn't show them afterwards
        for line, out in (('x=$(echo q & wait); echo "[$x]"', "[q]\n"),
                          ('x=$( (sleep 0.02; echo late) & ); echo "[$x]"', "[late]\n"),
                          ("{ (sleep 0.02; echo late) & } | cat", "late\n"),
                          ("{ echo a & echo b; wait; } | sort", "a\nb\n"),
                          ("for i in 1 2 3; do echo $i & done | sort", "1\n2\n3\n"),
                          ("seq 3 | while read l; do echo $l & done | sort", "1\n2\n3\n"),
                          ("{ ls nosuch & wait; } 2>&1 | wc -l", "1\n"),
                          ("x=$(ls nosuch 2>&1 & wait); echo ${#x}", "53\n")):
            self.assertEqual(self.r(line), out, line)
        self.assertEqual(self.r("jobs"), "")
        self.assertEqual(self.r("{ ls nosuch & wait; } 2> /tmp/e; wc -l < /tmp/e"), "[1] 101\n1\n")    # (a file, as before)

    def test_five_are_too_many(self):
        for i in range(4):
            self.r("sleep 100 &")
        self.assertIn("too many jobs", self.r("sleep 100 &"))
        self.assertEqual(self.r("jobs").count("Running"), 4)

    def test_wait_shows_what_was_printed_before_it(self):
        seen = []
        self.t.busy = lambda: seen.append(self.t.text)
        self.r("sleep 0.1 & echo first; wait")
        self.assertIn("first", seen[-1])

    def test_a_script_waits_for_its_jobs(self):
        self.r("printf 'sleep 0.03 &\\nsleep 0.01 &\\nwait\\necho all\\n' > s; chmod +x s")
        self.assertEqual(self.r("sh s"), "all\n")

    def test_nobody_types_for_a_job(self):
        self.r("cat > /tmp/c &", "read x &", "wait")
        self.assertEqual(self.r("echo ok"), "ok\n")

    def test_exit_tells_first(self):
        self.r("sleep 100 &")
        self.assertIn("running jobs", self.r("exit"))
        self.assertTrue(self.sh.running)
        self.r("exit")
        self.assertFalse(self.sh.running)
        self.assertEqual(self.r("jobs"), "[1] Terminated  sleep 100\n")

    def test_the_warning_is_not_taken_for_a_failed_save(self):
        # both used sh.warned: after the warning about jobs, the first save that failed ended Arch84, with the files unsaved
        self.r("sleep 100 &", "exit", "echo x > f")
        def full(*a):
            raise A84EN.StorageError("archive full")
        self.sh.k.sync = full
        self.assertIn("Not saved", self.r("exit"))
        self.assertTrue(self.sh.running)

    def test_reboot_needs_all_jobs_to_end(self):
        def stubborn(c):
            while self.go:
                try:
                    time.sleep(0.01)
                except KeyboardInterrupt:
                    pass
        self.go = True
        A84PJ.start(self.sh, stubborn, "stubborn")
        self.assertIn("a job does not end", self.r("reboot"))
        self.assertTrue(self.sh.running)
        self.go = False
        self.r("wait", "reboot")
        self.assertTrue(self.sh.reboot)

    def test_two_that_print(self):
        self.r("for i in 1 2 3; do echo job$i; sleep 0.01; done &")
        self.assertEqual(self.r("for i in 1 2 3; do echo me$i; sleep 0.01; done"), "me1\nme2\nme3\n")
        self.r("wait")
        self.assertIn("\njob1\njob2\njob3\n", self.r("fg"))

    def test_clear_in_fg_ends_the_job_and_in_wait_only_the_waiting(self):
        self.r("sleep 100 &")
        self.t.cancelled = lambda: True
        try:
            self.r("wait")
        except KeyboardInterrupt:
            pass
        self.t.cancelled = lambda: False
        self.assertEqual(self.r("jobs"), "[1] Running  sleep 100\n")
        self.t.cancelled = lambda: True
        self.r("fg")
        self.t.cancelled = lambda: False
        self.assertEqual(self.r("jobs"), "")

    def test_one_pacman_at_a_time(self):
        self.r("pacman -Q > /tmp/o 2>&1 &", "wait")
        self.assertIn("arch84", self.r("cat /tmp/o"))
        BUSY.append("pacman")
        self.assertIn("unable to lock", self.r("pacman -Q"))
        BUSY.clear()
        self.assertIn("arch84", self.r("pacman -Q"))
        self.assertRaises(A84FS.VFSError, A84PJ.Quiet().ti.get_key)

    def test_the_same_tree_and_awk_from_both_sides(self):
        self.r("mkdir -p d/a/b; echo x > d/a/b/f; cp -r d d0")
        loop = "do cp -r d e%s; find d e* -name f | wc -l; rm -r e%s; printf '1 2\\n3 4\\n' | awk '{s+=$%s; t[NR]=$1} END{print s, length(t)}'; done"
        self.r("for i in 1 2 3 4 5; " + loop % (1, 1, 1) + " > /tmp/j &")
        self.r("for i in 1 2 3 4 5; " + loop % (2, 2, 2) + " > /tmp/m", "wait")
        self.assertEqual(self.r("grep -c '^4 2$' /tmp/j; grep -c '^6 2$' /tmp/m"), "5\n5\n")
        self.assertEqual(self.r("cat d/a/b/f; ls"), "x\nd/  d0/\n")

    def test_exit_of_another_system_leaves_them_alone(self):
        # selftest tries `exit` and `reboot` in a shell with a kernel object of its own
        self.r("sleep 100 &")
        sh, t = mk()
        run(sh, t, "exit")
        self.assertFalse(sh.running)
        self.assertEqual(self.r("jobs"), "[1] Running  sleep 100\n")

    def test_the_report_before_a_prompt(self):
        self.r("false &", "wait")
        self.t.text = ""
        A84PJ.report(self.sh)
        self.assertEqual(self.t.text, "[1] Exit 1  false\n")
        self.assertEqual(JOBS, [])
        self.r("echo x &", "wait")
        self.assertEqual(self.r("jobs"), "[1] Done  echo x\n")
        A84PJ.report(self.sh)
        self.assertEqual(self.t.text, "[1] Done  echo x\n")       # (not told twice)


class ServiceTests(JobTests):
    def setUp(self):
        JobTests.setUp(self)
        self.saves = 0
        self.fail = None
        def sync(force=False):
            if self.fail:
                raise A84FS.StorageError(self.fail)
            self.saves += 1
            self.sh.vfs.dirty = False
        self.sh.k.sync = sync
        self.turns.clock = 0
        now = lambda: round(self.turns.clock * 1000)
        self.real = [mock.patch.multiple(m, now_ms=now, ms_since=lambda t: now() - t) for m in (A84D1, A84SP, A84SY, A84TM)]
        for m in self.real:
            m.start()
        self.sh.vfs.dirty = False
        self.level = 0
        self.bars = []
        self.bar = A84D1.bar
        A84D1.bar = lambda text=None: self.level if text is None else self.bars.append(text)
        self.mono = A84D1.mono_s, A84JR.mono_s
        A84D1.mono_s = A84JR.mono_s = lambda: int(self.turns.clock)
        self.sh.vfs.clk = 0                     # 2020-01-01 00:00

    def tearDown(self):
        A84D1.bar = self.bar
        A84D1.mono_s, A84JR.mono_s = self.mono
        NOTES.clear()
        for m in self.real:
            m.stop()
        JobTests.tearDown(self)

    def test_autosave_saves_only_what_changed(self):
        self.assertEqual(self.r("systemctl start autosave; systemctl is-active autosave"), "active\n")
        self.sh.vfs.dirty = False
        time.sleep(300)
        self.assertEqual(self.saves, 0)
        self.r("echo x > f")
        time.sleep(200)
        self.assertEqual(self.saves, 1)             # (and what it does itself is no change)

    def test_autosave_waits_for_a_pause(self):
        self.r("systemctl start autosave", "echo x > f")
        for i in range(40):
            self.t.at = A84D1.now_ms()
            time.sleep(4)                           # a key again and again, for 160 s in all
        self.assertEqual(self.saves, 0)
        time.sleep(10)
        self.assertEqual(self.saves, 1)
        self.sh.vfs.dirty = True
        for i in range(160):
            self.t.at = A84D1.now_ms()
            time.sleep(4)
        self.assertEqual(self.saves, 2)             # (but not for ever: after ten minutes of typing it saves)

    def test_autosave_tells_once_and_tries_again(self):
        self.fail = "archive full"
        self.r("systemctl start autosave", "echo x > f")
        time.sleep(500)
        self.assertEqual(self.r("journalctl -u autosave").count("archive full"), 1)
        self.fail = None
        time.sleep(200)
        self.assertEqual(self.saves, 1)

    def test_autosave_never_overwrites_what_did_not_load(self):
        self.sh.k.sync_ok = False
        self.fail = "sync disabled"
        self.r("systemctl start autosave", "echo x > f")
        time.sleep(200)
        self.assertEqual(self.r("systemctl is-active autosave"), "failed\n")

    def test_battery_warns_once_and_saves_before_the_end(self):
        self.r("systemctl start battery")
        time.sleep(100)
        self.assertEqual(NOTES, [])
        self.level = 4
        time.sleep(100)
        self.assertEqual(NOTES, ["Battery low: about 20%"])
        self.assertEqual(self.bars, ["Battery low: about 20%"])
        self.sh.vfs.dirty = True
        self.level = 6
        time.sleep(100)
        self.assertEqual((NOTES[1:], self.saves), (["Battery empty, files saved"], 1))
        self.level = 8 + 6                      # the cable
        time.sleep(100)
        self.level = 5
        time.sleep(100)
        self.assertEqual(NOTES[2:], ["Battery low: about 10%"])
        self.t.text = ""
        A84D1.show_notes(self.sh)
        self.assertEqual((self.t.text.count("* Battery"), self.bars[-1], NOTES), (3, "ARCH84", []))

    def test_acpi(self):
        self.level = 1
        self.assertEqual(self.r("acpi"), "Battery 0: Discharging, about 80%\n")
        self.level = 9
        self.assertEqual(self.r("acpi"), "Battery 0: Charging\n")

    def at(self, cmd):
        real = A84C5.clock_now
        t = self.sh.vfs.clk + self.turns.clock
        A84C5.clock_now = lambda sh: (18262 + int(t) // 86400, int(t) % 86400, None)
        try:
            return self.r(cmd)
        finally:
            A84C5.clock_now = real

    def test_at_runs_it_then(self):
        self.assertIn("job 1 at Jan 01 00:05", self.at("at now + 5 minutes notify-send Tea ready"))
        self.assertIn("job 2 at Jan 01 00:01", self.at("echo 'echo hi > f; echo out' | at 00:01"))
        self.assertEqual(self.r("atq"), "2\tJan 01 00:01  echo hi > f; echo out\n1\tJan 01 00:05  notify-send Tea ready\n")
        time.sleep(30)
        self.assertEqual(NOTES, [])
        time.sleep(60)
        self.assertEqual(self.r("cat f"), "hi\n")
        self.assertEqual(NOTES, ["out"])
        time.sleep(300)
        self.assertEqual(NOTES, ["out", "Tea: ready"])
        self.assertEqual(self.r("atq; jobs"), "")

    def test_sleep_shows_what_was_printed_before_it(self):
        seen = []
        self.t.busy = lambda: seen.append(self.t.text)
        self.r("echo first; sleep 1; echo second")
        self.assertEqual(len(seen), 1)
        self.assertIn("first", seen[0])

    def test_at_a_time_that_is_over_today_is_tomorrow(self):
        time.sleep(3600)
        self.assertIn("job 1 at Jan 02 00:30", self.at("at 00:30 ls"))
        self.assertIn("past", self.at("at 2020-01-01 ls"))
        self.assertIn("usage", self.at("at someday ls"))
        self.assertEqual(self.r("atrm 1; atq; atrm 1"), "Cannot find jobid 1\n")
        self.sh.vfs.clk = None
        self.assertIn("clock is not set", self.r("at 15:30 ls"))

    def commands(self, **what):
        # NAME_=(status, output) in place of commands; -> the list of what ran
        ran = []
        for n in what:
            def cmd(sh, args, n=n):
                ran.append(" ".join([n] + args))
                sh.out(what[n][1])
                return what[n][0]
            old = COMMANDS.get(n)
            self.addCleanup(lambda n=n, old=old: COMMANDS.pop(n) if old is None else COMMANDS.update({n: old}))
            COMMANDS[n] = cmd
        return ran

    def test_the_clock_is_set_every_six_hours_or_tried_again(self):
        what = {"ntpdate": (1, "no answer\n")}
        ran = self.commands(**what)
        self.r("systemctl start timesyncd")
        time.sleep(30)
        self.assertEqual(ran, ["ntpdate"])
        time.sleep(15 * 60)
        self.assertEqual(len(ran), 2)
        self.assertIn("no answer", self.r("journalctl"))
        self.assertEqual(NOTES, [])

    def test_updates_come_and_are_told(self):
        ran = self.commands(pacman=(0, "upgraded a 1 -> 2 (1 files)\nupgraded b 1 -> 2 (1 files)\nArch84 is updated: reboot starts\n"))
        self.level = 5
        self.r("systemctl start pacman-update")
        time.sleep(30)
        self.assertEqual(ran, [])                       # (the battery is low)
        self.level = 0
        time.sleep(15 * 60)
        self.assertEqual(ran, ["pacman -Syu --noconfirm"])
        self.assertEqual(NOTES, ["2 packages updated", "Arch84 updated: type reboot"])
        time.sleep(6 * 3600)
        self.assertEqual(len(ran), 1)

    def test_the_services_share_one_job(self):
        self.r("systemctl start autosave battery atd")
        self.assertEqual(A84PJ.live(), 1)
        self.level = None
        time.sleep(100)
        self.assertEqual(self.r("systemctl is-active battery autosave"), "failed\nactive\n")
        self.r("systemctl stop autosave atd")
        time.sleep(5)
        self.assertEqual(A84PJ.live(), 0)

    def test_a_service_is_no_job_of_the_prompt(self):
        self.r("systemctl start autosave")
        self.assertEqual(self.r("jobs; wait; fg"), "fg: current: no such job\n")
        self.assertEqual(self.r("sleep 100 &"), "[1] 101\n")
        self.r("kill %1", "wait")
        self.assertEqual(self.r("systemctl stop autosave; systemctl is-active autosave"), "inactive\n")
        self.r("systemctl restart autosave")
        self.assertEqual(self.r("systemctl is-active autosave"), "active\n")
        self.assertNotIn("running jobs", self.r("exit"))
        self.assertFalse(self.sh.running)
        self.assertEqual(A84PJ.live(), 0)

    def test_enable_starts_it_at_boot(self):
        self.r("systemctl enable autosave")
        self.assertEqual(self.r("systemctl is-enabled autosave"), "enabled\n")
        import A84SY
        A84SY.boot(self.sh)
        self.assertEqual(self.r("systemctl is-active autosave"), "active\n")
        self.r("systemctl disable --now autosave")
        self.assertEqual(self.r("systemctl is-active autosave; systemctl is-enabled autosave"), "inactive\ndisabled\n")

    def test_one_of_your_own_that_stays(self):
        self.r("mkdir -p /etc/systemd/system", "printf 'Type=simple\\nExecStart=echo up; sleep 1000\\n' > /etc/systemd/system/a.service")
        self.r("systemctl start a")
        self.assertIn("a.service  active (running)", self.r("systemctl"))
        self.r("systemctl stop a")
        self.assertIn(" a: up", self.r("journalctl -u a"))
        self.r("printf 'Type=simple\\nExecStart=false\\n' > /etc/systemd/system/b.service", "systemctl start b", "sleep 5")
        self.assertIn("b.service  failed", self.r("systemctl --failed"))

    def service(self, *lines):
        self.r("mkdir -p /etc/systemd/system", "printf 'Type=simple\\n" + "\\n".join(lines) + "\\n' > /etc/systemd/system/c.service", "systemctl start c")

    def count(self):
        return self.sh.vfs.read("/n").count("x")

    def test_restart_on_failure(self):
        self.service("ExecStart=echo x >> /n; sleep 0.3; false", "Restart=on-failure", "RestartSec=0.2")
        self.r("sleep 1.2")                     # (half a second for a round)
        self.assertEqual(self.count(), 3)
        self.assertIn("c.service  active (running)", self.r("systemctl"))
        self.assertIn("Scheduled restart", self.r("journalctl"))
        self.r("systemctl stop c", "sleep 1")
        self.assertEqual(self.count(), 3)
        self.assertEqual(self.r("systemctl is-active c"), "inactive\n")

    def test_no_restart_when_all_went_well(self):
        self.service("ExecStart=echo x >> /n", "Restart=on-failure")
        self.r("sleep 1")
        self.assertEqual(self.count(), 1)
        self.assertEqual(self.r("systemctl is-active c"), "inactive\n")

    def test_restart_always_gives_up_when_it_ends_at_once(self):
        self.service("ExecStart=echo x >> /n", "Restart=always")
        self.r("sleep 3")
        self.assertEqual(self.count(), 5)
        self.assertEqual(self.r("systemctl is-active c"), "failed\n")
        self.assertIn("repeated too quickly", self.r("journalctl"))

    def test_a_slow_one_is_started_again_and_again(self):
        self.service("ExecStart=echo x >> /n; false", "Restart=on-failure", "RestartSec=3")
        self.r("sleep 25")
        self.assertGreater(self.count(), 6)
        self.assertEqual(self.r("systemctl is-active c"), "active\n")

    def timer(self, *lines, name="t", run="echo x >> /n"):
        self.r("mkdir -p /etc/systemd/system")
        self.sh.vfs.write("/etc/systemd/system/" + name + ".service", "[Service]\nExecStart=" + run + "\n")
        self.sh.vfs.write("/etc/systemd/system/" + name + ".timer", "\n".join(("[Timer]",) + lines + ("[Install]", "WantedBy=timers.target", "")))

    def ran(self):
        return self.count() if self.sh.vfs.isfile("/n") else 0

    def test_a_timer_by_the_clock(self):
        self.timer("OnCalendar=*:0/10")
        self.assertEqual(self.r("systemctl start t.timer; systemctl is-active t.timer t"), "active\ninactive\n")
        time.sleep(595)
        self.assertEqual(self.ran(), 0)
        self.assertRegex(self.r("systemctl list-timers"), r"t.timer  in [4-6]s \(Jan 01 00:(10|09)\)\n1 timers listed.")
        time.sleep(10)
        self.assertEqual(self.ran(), 1)
        time.sleep(1200)
        self.assertEqual(self.ran(), 3)
        self.assertIn(", last Jan 01 00:30", self.r("systemctl list-timers"))
        self.assertIn("t.timer  active (waiting)", self.r("systemctl"))
        self.r("systemctl stop t.timer")
        time.sleep(1200)
        self.assertEqual(self.ran(), 3)
        self.assertEqual(self.r("systemctl list-timers; jobs"), "0 timers listed.\n")

    def test_a_timer_by_spans_needs_no_clock(self):
        self.sh.vfs.clk = None
        self.timer("OnBootSec=1min", "OnUnitActiveSec=2min 30s")
        self.r("systemctl start t.timer")
        time.sleep(55)
        self.assertEqual(self.ran(), 0)
        time.sleep(10)
        self.assertEqual(self.ran(), 1)
        time.sleep(135)
        self.assertEqual(self.ran(), 1)
        time.sleep(20)
        self.assertEqual(self.ran(), 2)

    def test_a_long_span_outlives_the_counter(self):
        # the calculator's counter: 30 bits, right for differences up to 6 days
        now = lambda: round(self.turns.clock * 1000) & 0x3FFFFFFF
        self.timer("OnUnitActiveSec=1w")
        with mock.patch.multiple(A84TM, now_ms=now, ms_since=lambda t: ((now() - t + (1 << 29)) & 0x3FFFFFFF) - (1 << 29)):
            g = A84TM.timer(self.sh, "t.timer")
            for i in range(24 * 7):
                next(g)
                self.assertEqual(self.sh.k.timers["t.timer"][:2], ((24 * 7 - i) * 3600, None))
                self.turns.clock += 3600
            next(g)
            self.assertIsNotNone(self.sh.k.timers["t.timer"][1])

    def test_a_missed_time_is_made_up_for(self):
        self.timer("OnCalendar=daily", "Persistent=true")
        self.r("systemctl start t.timer")
        time.sleep(5)
        self.assertEqual(self.ran(), 0)                 # (the first time there is nothing to make up for)
        self.r("systemctl stop t.timer")
        self.sh.vfs.clk += 3 * 86400
        self.r("systemctl start t.timer")
        time.sleep(5)
        self.assertEqual(self.ran(), 1)                 # (once, not three times)

    def test_setting_the_clock_moves_the_next_time(self):
        self.timer("OnCalendar=12:00")
        self.r("systemctl start t.timer")
        time.sleep(3)
        self.sh.vfs.clk += 13 * 3600
        time.sleep(3)
        self.assertEqual(self.ran(), 0)
        self.assertIn("in 22h 59min (Jan 02 1", self.r("systemctl list-timers"))

    def test_a_slow_service_does_not_pile_up(self):
        self.timer("OnUnitActiveSec=5s", run="echo x >> /n; sleep 60")
        self.r("systemctl start t.timer")
        time.sleep(50)
        self.assertEqual(self.ran(), 1)

    def test_a_timer_at_boot(self):
        self.timer("OnBootSec=5")
        self.assertIn("Created symlink", self.r("systemctl enable t.timer"))
        A84SY.boot(self.sh)
        time.sleep(8)
        self.assertEqual(self.ran(), 1)

    def test_timers_that_are_wrong(self):
        for line, why in (("OnCalendar=someday", "not a time"), ("OnCalendar=25:00", "not a time"), ("OnBootSec=5 parsecs", "not a time span"),
                          ("OnBootSec=100ms", "not a time span"), ("OnBootSec=", "not a time span"), ("", "no OnCalendar="),
                          ("OnCalendar=daily\nUnit=nope.service", "Unit nope.service not found")):
            self.timer(line)
            self.assertIn("failed", self.r("systemctl start t.timer"), line)
            self.assertIn(why, self.r("journalctl | tail -1"), line)
        self.assertEqual(A84PJ.live(), 0)

    def test_calendar(self):
        import datetime as D
        t0 = D.datetime(2020, 1, 1)
        for s, now, then in (("daily", "2026-12-30 10:00:00", "2026-12-31 00:00:00"), ("hourly", "2026-12-31 23:00:00", "2027-01-01 00:00:00"),
                             ("Mon..Fri 07:30", "2026-12-31 08:00:00", "2027-01-01 07:30:00"), ("Mon..Fri 07:30", "2027-01-01 08:00:00", "2027-01-04 07:30:00"),
                             ("Sat,Sunday 9:00", "2026-12-30 10:00:00", "2027-01-02 09:00:00"), ("weekly", "2026-12-28 00:00:00", "2027-01-04 00:00:00"),
                             ("monthly", "2026-01-31 10:00:00", "2026-02-01 00:00:00"), ("*-02-29", "2026-12-30 10:00:00", "2028-02-29 00:00:00"),
                             ("*-*-31 12:00", "2026-01-31 12:00:00", "2026-03-31 12:00:00"), ("minutely", "2026-12-30 10:00:59", "2026-12-30 10:01:00"),
                             ("*:*:0/20", "2026-12-30 10:00:41", "2026-12-30 10:01:00"), ("2027-03-04 05:06:07", "2026-12-30 10:00:00", "2027-03-04 05:06:07"),
                             ("2026-01-01", "2026-12-30 10:00:00", None), ("*-02-30", "2026-12-30 10:00:00", None)):
            n = A84TM.after(self.sh, A84TM.calendar(s), int((D.datetime.fromisoformat(now) - t0).total_seconds()))
            self.assertEqual(None if n is None else str(t0 + D.timedelta(seconds=n)), then, s)

    def test_leaving_does_not_start_them_again(self):
        self.service("ExecStart=echo x >> /n; sleep 100", "Restart=always")
        self.r("sleep 1")
        self.assertEqual(A84PJ.stop(JOBS), 0)
        self.assertEqual(self.count(), 1)


for n in dir(JobTests):         # (those run once, up there)
    if n[:5] == "test_":
        setattr(ServiceTests, n, None)


class WithoutTests(unittest.TestCase):
    def test_other_builds_say_so(self):
        sh, t = mk()
        self.assertEqual(run(sh, t, "sleep 1 &"), "ash: & needs the flash build of Arch84\n")


if __name__ == "__main__":
    unittest.main()
