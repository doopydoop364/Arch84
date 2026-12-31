# cryptsetup (A84QD): switching the encryption of the stored files on and off, and the power going away in the middle of it
import hashlib
import os
import types
import unittest
from unittest import mock

import A84BL
import A84QD
import A84ST
from A84FS import StorageError


class PowerCut(BaseException):
    pass


class Chip:
    # ti_system of the flash build: {name: (key or None, numbers)}. A stored list is whole or it is the old one
    def __init__(self, d=None, cut=None):
        self.d = dict(d or {})
        self.order = list(self.d)
        self.key = None
        self.hide = False
        self.cut = cut
        self.writes = 0
        self.net, self.net_ok = None, True

    def _write(self):
        if self.writes == self.cut:
            raise PowerCut()
        self.writes += 1

    def crypt(self, k):
        if k is not True and k == 1:
            self.net = self.hide, [n for n in self.d if n == "A84C"] != []
            return self.net_ok
        if k is True or k is False:
            self.hide = k and self.key is not None
        else:
            self.key, self.hide = k, k is not None
        return self.hide

    def recall_list(self, name):
        if name not in self.d:
            raise ValueError()
        key, e = self.d[name]
        if key is not None and key != self.key:
            raise RuntimeError("damaged" if self.key else "locked")
        return list(e)

    def store_list(self, name, e):
        if name in self.d:
            self.recall_list(name)
        new = (self.key if self.hide else None, list(e))
        if self.d.get(name) != new:
            self._write()
            self.d[name] = new
            self.order.append(name)

    def del_list(self, name):
        if name in self.d:
            self._write()
            del self.d[name]

    def lists(self, at):
        # as in the Archive: what was written last comes last, also while one goes through them
        while at < len(self.order):
            at += 1
            if self.order[at - 1] in self.d:
                return self.order[at - 1], at
        return None

    def archive_free(self):
        return 10 ** 6


def kdf(word, salt, n):
    return hashlib.pbkdf2_hmac("sha256", word, salt, 1)


FILES = {n: (None, [v + 0.5, 1.5]) for n, v in (
    ("S0000", 8484), ("S0001", 8484), ("S1000", 8484), ("X0000", 8486), ("X0001", 8486), ("X0777", 8486), ("X9999", 8486), ("SHIS0", 8485), ("VIX", 8487),
    ("VM03", 8484), ("V030000", 8484), ("V030041", 8484), ("S1700", 8484), ("VU0342", 8487), ("VD03", 8487), ("VU0300", 8487), ("Q2000", 8484), ("Q10000", 8484), ("PLUGIN", 1))}
FILES["A84"] = (None, [8484.5, 2.5, 0.5, 2.5, 900.5, 77.5])


class CryptsetupTests(unittest.TestCase):
    def setUp(self):
        p = [mock.patch.object(A84QD.time, "kdf", kdf, create=True), mock.patch.object(A84QD.time, "urandom", os.urandom, create=True)]
        for x in p:
            x.start()
            self.addCleanup(x.stop)

    def start(self, chip):
        p = mock.patch.object(A84QD, "TI", chip)
        p.start()
        self.addCleanup(p.stop)
        return A84ST.ListStore(chip.store_list, chip.recall_list, "ti-lists")

    def boot(self, d, words, cut=None):
        # -> (chip, storage) as after a start where these are typed
        chip = Chip(d, cut)
        st = self.start(chip)
        said = []
        term = types.SimpleNamespace(post=said.append)
        with mock.patch("A84LO.ask", side_effect=words):
            A84QD.unlock(st, term)
        return chip, st

    def same(self, st):
        # every file as it was, and the meta list with them
        for n, (_, e) in FILES.items():
            self.assertEqual(st._recall(st.meta if n == "A84" else n), e, n)

    def test_on_and_off(self):
        chip = Chip(FILES)
        A84QD.encrypt(self.start(chip), b"pw")
        clear = {n for n in chip.d if chip.d[n][0] is None}
        self.assertEqual(clear, {"A84", "A84K"})
        chip, st = self.boot(chip.d, ["wrong", None, "pw"])
        self.same(st)
        A84QD.decrypt(st)
        self.assertEqual(chip.d, FILES)

    def test_the_keys_of_the_network_go_along(self):
        # while A84C is there: if the power goes, the next start does it. And before "Done", as the restart after it erases the old copies
        chip = Chip(FILES)
        st = self.start(chip)
        A84QD.encrypt(st, b"pw")
        self.assertEqual(chip.net, (True, True))
        A84QD.decrypt(st)
        self.assertEqual(chip.net, (False, True))
        chip = Chip(FILES)
        chip.net_ok = False
        self.assertRaises(StorageError, A84QD.encrypt, self.start(chip), b"pw")
        self.assertIn("A84C", chip.d)
        chip, st = self.boot(chip.d, ["pw"])
        self.assertEqual((chip.net, "A84C" in chip.d), ((True, True), False))

    def test_an_older_arch84_stops(self):
        chip = Chip(FILES)
        A84QD.encrypt(self.start(chip), b"pw")
        with self.assertRaises(StorageError) as e:
            A84ST.ListStore(chip.store_list, Chip(chip.d).recall_list, "ti-lists").read()
        self.assertEqual(str(e.exception), "store version 3")

    def test_the_power_goes_away_while_it_is_switched_on(self):
        n = 0
        while True:
            chip = Chip(FILES, cut=n)
            try:
                A84QD.encrypt(self.start(chip), b"pw")
            except PowerCut:
                chip, st = self.boot(chip.d, ["pw"])
                self.same(st)
                if st.meta == "A84E":           # it went on
                    self.assertEqual({k for k in chip.d if chip.d[k][0] is None}, {"A84", "A84K"}, n)
                else:                           # it did not count yet: again
                    A84QD.encrypt(st, b"other")
                    self.same(self.boot(chip.d, ["other"])[1])
                n += 1
                continue
            break
        self.assertGreater(n, len(FILES))

    def test_the_power_goes_away_while_it_is_switched_off(self):
        on = Chip(FILES)
        A84QD.encrypt(self.start(on), b"pw")
        n = 0
        while True:
            chip, st = self.boot(on.d, ["pw"], cut=n)
            try:
                A84QD.decrypt(st)
            except PowerCut:
                self.same(self.boot(chip.d, ["pw"])[1])
                n += 1
                continue
            break
        self.assertGreater(n, len(FILES))

    def test_a_full_archive_goes_on_at_the_next_start(self):
        chip = Chip(FILES)
        st = self.start(chip)
        store = chip.store_list

        def full(name, e):
            if name == "X0777":
                raise RuntimeError("archive full")
            store(name, e)
        st.put = full
        self.assertRaises(StorageError, A84QD.encrypt, st, b"pw")
        self.same(st)
        with mock.patch.object(Chip, "store_list", lambda self, n, e: full(n, e)):
            self.same(self.boot(chip.d, ["pw"])[1])         # still full: it starts all the same
        chip, st = self.boot(chip.d, ["pw"])
        self.same(st)
        self.assertEqual({k for k in chip.d if chip.d[k][0] is None}, {"A84", "A84K"})

    def test_the_starter_can_open_it(self):
        # a new installation over encrypted files: the starter asks for the passphrase as well (A84KN.boot_once)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "native/mpflash/tools/build_flash.sh")) as f:
            starter = [ln for ln in f if ln.startswith("STARTER=")][0].strip().strip('"').split()
        self.assertTrue({"A84QD", "A84LO"} <= set(starter))

    def test_another_passphrase(self):
        chip = Chip(FILES)
        st = self.start(chip)
        A84QD.encrypt(st, b"pw")
        key = A84QD.key_of(st, b"pw")
        A84QD.header(st, b"new", key)
        self.assertIsNone(A84QD.key_of(st, b"pw"))
        self.same(self.boot(chip.d, ["pw", "new"])[1])

    def test_a_wrong_one_changes_nothing(self):
        chip = Chip(FILES)
        A84QD.encrypt(self.start(chip), b"pw")
        before = dict(chip.d)
        chip = Chip(before)
        st = self.start(chip)
        for w in ("", "PW", "x" * 65):
            with mock.patch("A84LO.ask", return_value=w):
                self.assertRaises(StorageError, A84QD.ask_key, None, st)
        self.assertEqual((chip.d, chip.writes, chip.key), (before, 0, None))


if __name__ == "__main__":
    unittest.main()
