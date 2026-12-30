"""units and const (repo/src/units): calculating with units."""
import re
import unittest

from test_packages import install
from test_pipes import mk


class UnitsTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "units")

    def r(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text.replace("E:", "")

    def test_into_a_unit(self):
        for line, out in (("'60 km/h' m/s", "16.666667 m/s"), ("'2 kg 9.81 m/s^2' N", "19.62 N"), ("'1 kWh' MJ", "3.6 MJ"), ("'5 ft' to m", "1.524 m"),
                          ("'1/2 80 kg (10 m/s)^2' kJ", "4 kJ"), ("'230 V * 10 A' kW", "2.3 kW"), ("'12 V/(3 ohm)' mA", "4000 mA"), ("'1 atm' kPa", "101.325 kPa"),
                          ("'10 cm2' m2", "0.001 m2"), ("'180 deg' pi", "1 pi"), ("'1e3 mm' m", "1 m"), ("'1 hPa' Pa", "100 Pa"), ("'(9 m2)^0.5' m", "3 m"),
                          ("'-3 m' cm", "-300 cm"), ("'1 J s' Wh*s", "0.00027777778 Wh*s"), ("'1 F' s/ohm", "1 s/ohm"), ("'1 H' 'V s/A'", "1 V s/A"),
                          ("'1 T' Wb/m^2", "1 Wb/m^2"), ("'1 min' ms", "60000 ms"), ("'1 dam' m", "10 m")):
            self.assertEqual(self.r("units " + line), out + "\n", line)

    def test_what_it_is_made_of(self):
        for line, out in (("J", "1 kg m^2/s^2"), ("V", "1 kg m^2/(s^3 A)"), ("Hz", "1 1/s"), ("'3 m/(1.5 m)'", "2"), ("'2^10'", "1024"), ("mol^-1", "1 1/mol")):
            self.assertEqual(self.r("units " + line), out + "\n", line)

    def test_mistakes(self):
        self.assertEqual(self.r("units '5 km' kg"), "units: they do not fit:\n  5 km is in m\n  kg is in kg\n")
        for line, out in (("'3 blah'", "units: unknown unit: blah\n"), ("'(3 m'", "units: ) is missing\n"), ("'3 m)'", "units: unexpected )\n"), ("'3 /'", "units: unexpected end\n"),
                          ("'3 m/0'", "units: division by zero\n"), ("'3 m' 0m", "units: division by zero\n"), ("'m^x'", "units: a number is missing after ^\n"),
                          ("'1.2.3 m'", "units: not a number: 1.2.3\n"), ("_nosuch", "units: unknown unit: _nosuch\n"), ("''", "units: unexpected end\n"),
                          ("'9e300^9'", "units: number too large\n")):
            self.assertEqual(self.r("units " + line), out, line)
        self.assertIn("usage: ", self.r("units 60 km/h m/s"))
        self.assertEqual(self.r("units '5 km' kg 2> e; echo $?"), "1\n")

    def test_constants(self):
        self.assertEqual(self.r("units '80 kg _g' N"), "784.532 N\n")
        self.assertEqual(self.r("units '_G _Mearth / _Rearth^2' m/s^2"), "9.8199734 m/s^2\n")
        self.assertEqual(self.r("units '1 mol _R 273.15 K / (1 atm)' L"), "22.41397 L\n")
        self.assertEqual(self.r("const _g"), "gravity on Earth\n  _g = 9.80665 m/s^2\n")
        self.assertEqual(self.r("const h"), "Planck\n  _h = 6.62607015e-34 J s\n")
        self.assertIn("_mp = ", self.r("const mass"))
        self.assertEqual(self.r("const zzz"), "const: nothing with zzz\n")

    def test_every_constant_can_be_read(self):
        # and those that follow from others are right
        names = re.findall(r"^  (_\w+) = (\S+)", self.r("const"), re.M)
        self.assertEqual(len(names), 24)
        for n, v in names:
            got = self.r("units " + n)
            self.assertAlmostEqual(float(got.split(" ")[0]) / float(v), 10 ** round(__import__("math").log10(float(got.split(" ")[0]) / float(v))), 6, n)
        for a, b in (("_h/(2 pi)", "_hbar"), ("_NA _k", "_R"), ("_NA _e", "_F"), ("1/(_mu0 _eps0)", "_c^2"), ("_R 273.15 K/atm", "_V0"),
                     ("_me _e^4/(8 _eps0^2 _h^3 _c)", "_Ry"), ("_eps0 _h^2/(pi _me _e^2)", "_a0"), ("2 pi^5 _k^4/(15 _h^3 _c^2)", "_sigma"), ("_h _c/(_k 4.965114231744276)", "_b")):
            self.assertAlmostEqual(float(self.r("units '%s' '%s'" % (a, b)).split(" ")[0]), 1, 6, a)


if __name__ == "__main__":
    unittest.main()
