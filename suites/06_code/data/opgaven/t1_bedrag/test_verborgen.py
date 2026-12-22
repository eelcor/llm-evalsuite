import unittest

import oplossing as M


class TestBedrag(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertEqual(M.formatteer_bedrag(123456), "€ 1.234,56")
        self.assertEqual(M.formatteer_bedrag(5), "€ 0,05")
        self.assertEqual(M.formatteer_bedrag(100000000), "€ 1.000.000,00")

    def test_nul(self):
        self.assertEqual(M.formatteer_bedrag(0), "€ 0,00")

    def test_kleine_bedragen(self):
        self.assertEqual(M.formatteer_bedrag(1), "€ 0,01")
        self.assertEqual(M.formatteer_bedrag(99), "€ 0,99")
        self.assertEqual(M.formatteer_bedrag(100), "€ 1,00")

    def test_grens_duizendtallen(self):
        self.assertEqual(M.formatteer_bedrag(99999), "€ 999,99")
        self.assertEqual(M.formatteer_bedrag(100000), "€ 1.000,00")
        self.assertEqual(M.formatteer_bedrag(1234567890), "€ 12.345.678,90")

    def test_negatief_met_centen(self):
        self.assertEqual(M.formatteer_bedrag(-5), "€ -0,05")
        self.assertEqual(M.formatteer_bedrag(-250), "€ -2,50")

    def test_negatief_groot(self):
        self.assertEqual(M.formatteer_bedrag(-123456), "€ -1.234,56")
        self.assertEqual(M.formatteer_bedrag(-100000000), "€ -1.000.000,00")

    def test_negatief_hele_euro(self):
        self.assertEqual(M.formatteer_bedrag(-100), "€ -1,00")

    def test_geeft_tekst(self):
        self.assertIsInstance(M.formatteer_bedrag(42), str)


if __name__ == "__main__":
    unittest.main()
