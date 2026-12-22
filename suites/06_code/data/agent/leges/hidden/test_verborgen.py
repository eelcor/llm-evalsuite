import unittest

import leges as L


class TestLegesVerborgen(unittest.TestCase):
    def test_geen_en_negatieve_bouwkosten(self):
        self.assertEqual(L.bereken_leges(0), 0)
        with self.assertRaises(ValueError):
            L.bereken_leges(-500)

    def test_minimum(self):
        self.assertEqual(L.bereken_leges(1), 15_000)
        self.assertEqual(L.bereken_leges(100_000), 15_000)
        self.assertEqual(L.bereken_leges(500_000), 15_000)            # precies EUR 150

    def test_binnen_schijven(self):
        self.assertEqual(L.bereken_leges(800_000), 24_000)
        self.assertEqual(L.bereken_leges(3_000_000), 80_000)
        self.assertEqual(L.bereken_leges(6_000_000), 150_000)

    def test_grenzen_van_de_schijven(self):
        self.assertEqual(L.bereken_leges(1_000_000), 30_000)          # EUR 10.000  -> EUR 300
        self.assertEqual(L.bereken_leges(5_000_000), 130_000)         # EUR 50.000  -> EUR 1.300
        self.assertEqual(L.bereken_leges(25_000_000), 530_000)        # EUR 250.000 -> EUR 5.300

    def test_vierde_schijf(self):
        self.assertEqual(L.bereken_leges(100_000_000), 1_655_000)     # EUR 1 mln -> EUR 16.550

    def test_maximum(self):
        self.assertEqual(L.bereken_leges(200_000_000), 2_500_000)
        self.assertEqual(L.bereken_leges(10**12), 2_500_000)

    def test_halve_cent_naar_boven(self):
        self.assertEqual(L.bereken_leges(500_150), 15_005)            # 15.004,5 cent -> 15.005
        self.assertEqual(L.bereken_leges(6_000_025), 150_001)         # 150.000,5 cent -> 150.001

    def test_minder_dan_halve_cent_naar_beneden(self):
        self.assertEqual(L.bereken_leges(500_140), 15_004)            # 15.004,2 cent -> 15.004

    def test_regel(self):
        self.assertEqual(L.leges_regel(6_000_000), "Leges bouwen: € 1.500,00")
        self.assertEqual(L.leges_regel(200_000_000), "Leges bouwen: € 25.000,00")
        self.assertEqual(L.leges_regel(100_000), "Leges bouwen: € 150,00")


if __name__ == "__main__":
    unittest.main()
