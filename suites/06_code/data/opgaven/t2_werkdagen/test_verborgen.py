import unittest
from datetime import date

import oplossing as M


class TestWerkdagen(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 1), date(2027, 3, 7), []), 5)
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 1), date(2027, 3, 7), [date(2027, 3, 3)]), 4)

    def test_een_dag(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 3), date(2027, 3, 3), []), 1)   # woensdag
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 6), date(2027, 3, 6), []), 0)   # zaterdag
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 3), date(2027, 3, 3), [date(2027, 3, 3)]), 0)

    def test_feestdag_in_weekend_telt_niet(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 1), date(2027, 3, 7), [date(2027, 3, 6)]), 5)

    def test_feestdag_buiten_periode_telt_niet(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 1), date(2027, 3, 7),
                                         [date(2027, 2, 26), date(2027, 3, 8)]), 5)

    def test_dubbele_feestdag(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 1), date(2027, 3, 7),
                                         [date(2027, 3, 3), date(2027, 3, 3)]), 4)

    def test_set_en_tuple(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 1), date(2027, 3, 12), {date(2027, 3, 5)}), 9)
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 1), date(2027, 3, 12), (date(2027, 3, 5), date(2027, 3, 8))), 8)

    def test_start_na_eind(self):
        with self.assertRaises(ValueError):
            M.tel_werkdagen(date(2027, 3, 8), date(2027, 3, 1), [])

    def test_beginnen_in_weekend(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 3, 6), date(2027, 3, 9), []), 2)   # za t/m di

    def test_over_de_jaargrens(self):
        self.assertEqual(M.tel_werkdagen(date(2027, 12, 27), date(2028, 1, 7), []), 10)
        self.assertEqual(M.tel_werkdagen(date(2027, 12, 27), date(2028, 1, 7),
                                         [date(2027, 12, 27), date(2028, 1, 1)]), 9)   # 1 jan 2028 is een zaterdag

    def test_schrikkeldag(self):
        self.assertEqual(M.tel_werkdagen(date(2028, 2, 28), date(2028, 3, 1), []), 3)   # ma 28, di 29 feb, wo 1 mrt

    def test_vijftig_jaar(self):
        self.assertEqual(M.tel_werkdagen(date(2000, 1, 1), date(2049, 12, 31), []), 13045)


if __name__ == "__main__":
    unittest.main()
