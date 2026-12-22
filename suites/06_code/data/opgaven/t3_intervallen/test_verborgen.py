import unittest

import oplossing as M


class TestOverboekingen(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertEqual(M.overboekingen([(0, 60, 10), (30, 90, 15), (60, 120, 10)], 20), [(30, 90, 25)])
        self.assertEqual(M.overboekingen([(0, 60, 15), (60, 120, 15)], 20), [])
        self.assertEqual(M.overboekingen([(0, 100, 30), (20, 40, 5)], 20), [(0, 100, 35)])

    def test_leeg(self):
        self.assertEqual(M.overboekingen([], 10), [])

    def test_precies_capaciteit_is_niet_overboekt(self):
        self.assertEqual(M.overboekingen([(0, 10, 20)], 20), [])
        self.assertEqual(M.overboekingen([(0, 10, 12), (5, 15, 8)], 20), [])

    def test_een_reservering_te_groot(self):
        self.assertEqual(M.overboekingen([(5, 10, 21)], 20), [(5, 10, 21)])

    def test_aansluitende_stukken_samengevoegd_met_hoogste_piek(self):
        self.assertEqual(M.overboekingen([(0, 10, 25), (10, 20, 30)], 20), [(0, 20, 30)])

    def test_twee_losse_periodes(self):
        res = [(0, 10, 15), (5, 8, 10), (20, 30, 15), (25, 40, 10)]
        self.assertEqual(M.overboekingen(res, 20), [(5, 8, 25), (25, 30, 25)])

    def test_reservering_zonder_duur_telt_niet(self):
        self.assertEqual(M.overboekingen([(5, 5, 100)], 20), [])
        self.assertEqual(M.overboekingen([(0, 10, 15), (5, 5, 100)], 20), [])

    def test_start_na_eind(self):
        with self.assertRaises(ValueError):
            M.overboekingen([(10, 5, 1)], 20)

    def test_ongesorteerde_invoer(self):
        res = [(60, 120, 10), (30, 90, 15), (0, 60, 10)]
        self.assertEqual(M.overboekingen(res, 20), [(30, 90, 25)])

    def test_capaciteit_nul(self):
        self.assertEqual(M.overboekingen([(0, 10, 1), (20, 30, 1), (10, 20, 0)], 0), [(0, 10, 1), (20, 30, 1)])

    def test_grote_tijden(self):
        t = 1_700_000_000
        res = [(t, t + 86_400, 15), (t + 3_600, t + 7_200, 10), (0, 10**12, 1)]
        self.assertEqual(M.overboekingen(res, 20), [(t + 3_600, t + 7_200, 26)])

    def test_tienduizenden_reserveringen(self):
        res = [(i * 10, i * 10 + 15, 15) for i in range(20000)]
        res.reverse()
        uit = M.overboekingen(res, 20)
        self.assertEqual(len(uit), 19999)
        self.assertEqual(uit[0], (10, 15, 30))
        self.assertEqual(uit[-1], (199990, 199995, 30))


if __name__ == "__main__":
    unittest.main()
