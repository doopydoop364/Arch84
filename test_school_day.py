"""homework, timetable and grade (repo/src/school)."""
import datetime
import random
import unittest

from test_packages import install
from test_pipes import mk

NOW = datetime.datetime(2026, 12, 30, 9, 50)        # a Wednesday


class SchoolDayTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "school")
        self.at(NOW)

    def at(self, t):
        if t is None:
            self.sh.vfs.remove("/etc/clock")
        else:
            self.assertNotIn("date:", self.r("sudo date -s '" + t.strftime("%Y-%m-%d %H:%M:%S") + "'"))

    def r(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text.replace("E:", "")

    def test_homework(self):
        self.assertEqual(self.r("homework"), "nothing to do\n")
        self.assertEqual(self.r("homework add fri math p. 42 nr 3"), " 1 fri 01-01 math: p. 42 nr 3\n")
        self.assertEqual(self.r("homework add tomorrow english essay"), " 1 tomorrow  english: essay\n 2 fri 01-01 math: p. 42 nr 3\n")
        self.assertEqual(self.r("homework add 12-28 art"), " 1 LATE 2d   art\n 2 tomorrow  english: essay\n 3 fri 01-01 math: p. 42 nr 3\n")
        self.assertEqual(self.r("homework soon"), " 1 LATE 2d   art\n 2 tomorrow  english: essay\n")
        self.assertEqual(self.r("homework done 2"), " 1 LATE 2d   art\n 3 fri 01-01 math: p. 42 nr 3\n")
        self.assertIn(" 2 done      english: essay\n", self.r("homework all"))
        self.assertEqual(self.r("homework rm 1"), " 2 fri 01-01 math: p. 42 nr 3\n")
        self.assertEqual(self.r("homework rm 2; homework soon"), "nothing to do\n")

    def test_every_way_to_say_when(self):
        today = NOW.date()
        rnd = random.Random(84)
        for i in range(60):
            day = datetime.date(2026, 1, 1) + datetime.timedelta(rnd.randrange(900))
            self.at(datetime.datetime(day.year, day.month, day.day, 12))
            for k, name in enumerate("mon tuesday wed thu Friday sat sun".split()):
                self.sh.vfs.write("/home/evo/.homework", "")
                self.r("homework add " + name + " x")
                n = int(self.sh.vfs.read("/home/evo/.homework").split("|")[0])
                got = datetime.date(1970, 1, 1) + datetime.timedelta(n)
                self.assertEqual(got.weekday(), k)
                self.assertTrue(0 < (got - day).days <= 7)
        self.at(NOW)
        for w, d in (("today", 0), ("+3", 3), ("2026-12-31", 1), ("01-10", 11), ("12-01", -29)):
            self.sh.vfs.write("/home/evo/.homework", "")
            self.r("homework add " + w + " x")
            self.assertEqual(int(self.sh.vfs.read("/home/evo/.homework").split("|")[0]), (today - datetime.date(1970, 1, 1)).days + d, w)

    def test_homework_mistakes(self):
        for w in ("02-30", "13-01", "2026-00-10"):
            self.assertEqual(self.r("homework add " + w + " x"), "homework: no such day: " + w + "\n")
        self.assertIn("when? ", self.r("homework add math x"))
        self.assertIn("when? ", self.r("homework add day x"))
        self.assertEqual(self.r("homework done 5"), "homework: no number 5\n")
        self.assertIn("usage: ", self.r("homework add fri"))
        self.assertFalse(self.sh.vfs.isfile("/home/evo/.homework"))
        self.at(None)
        self.assertIn("clock not set", self.r("homework"))

    def test_timetable(self):
        self.assertIn("edit ~/.timetable", self.r("timetable"))
        self.sh.vfs.write("/home/evo/.timetable", "wed 9:45 Physics lab\nwed 08:00 Math 204\nWednesday 11:30 Art\nthu 08:00 English\n\nnonsense\n")
        self.assertEqual(self.r("timetable"), "wed\n  08:00 Math 204\n> 09:45 Physics lab\n  11:30 Art\n")
        self.assertEqual(self.r("timetable tomorrow"), "thu\n  08:00 English\n")
        self.assertEqual(self.r("timetable fri"), "fri: nothing\n")
        self.assertEqual(self.r("timetable all").count("\n"), 11)
        self.assertIn("usage: ", self.r("timetable never"))
        self.at(None)
        self.assertEqual(self.r("timetable wed").split("\n")[2], "  09:45 Physics lab")
        self.assertIn("clock not set", self.r("timetable"))

    def test_grade(self):
        self.assertEqual(self.r("grade 85 92 78"), "average 85\n")
        self.assertEqual(self.r("grade 85 92:2"), "average 89.67\n")
        self.assertEqual(self.r("grade 85 92 want 90"), "average 88.5\nnext one: 93\n")
        self.assertEqual(self.r("grade 80 want 90:2"), "average 80\nnext one: 95\n")
        for w in ("x", "85:0", "85:1:2", "85:x"):
            self.assertEqual(self.r("grade " + w), "grade: not a grade: " + w + "\n")
        self.assertIn("usage: ", self.r("grade want 90"))


if __name__ == "__main__":
    unittest.main()
