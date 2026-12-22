import unittest

import leges


class TestLeges(unittest.TestCase):
    def test_geen_bouwkosten(self):
        self.assertEqual(leges.bereken_leges(0), 0)

    def test_negatief(self):
        with self.assertRaises(ValueError):
            leges.bereken_leges(-1)

    def test_minimum(self):
        self.assertEqual(leges.bereken_leges(100_000), 15_000)        # EUR 1.000 -> EUR 30 -> minimum EUR 150

    def test_schijf_1(self):
        self.assertEqual(leges.bereken_leges(800_000), 24_000)        # EUR 8.000 -> EUR 240

    def test_schijf_2(self):
        self.assertEqual(leges.bereken_leges(3_000_000), 80_000)      # EUR 30.000 -> EUR 800

    def test_melding_60000(self):
        self.assertEqual(leges.bereken_leges(6_000_000), 150_000)     # EUR 60.000 -> EUR 1.500

    def test_regel(self):
        self.assertEqual(leges.leges_regel(6_000_000), "Leges bouwen: € 1.500,00")


if __name__ == "__main__":
    unittest.main()
