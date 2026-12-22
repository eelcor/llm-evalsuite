import unittest

import oplossing as M


class TestBsn(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertIs(M.is_geldig_bsn("123456782"), True)
        self.assertIs(M.is_geldig_bsn("1234.56.782"), True)
        self.assertIs(M.is_geldig_bsn("123456789"), False)
        self.assertIs(M.is_geldig_bsn("12345678"), False)

    def test_meer_geldige_nummers(self):
        for nummer in ("111222333", "944117715", "886075002", "792243298", "139762851"):
            self.assertIs(M.is_geldig_bsn(nummer), True, nummer)

    def test_laatste_gewicht_is_min_een(self):
        # Deze nummers kloppen alleen als het laatste gewicht +1 zou zijn.
        for nummer in ("129040479", "198463464"):
            self.assertIs(M.is_geldig_bsn(nummer), False, nummer)

    def test_spaties_en_punten(self):
        self.assertIs(M.is_geldig_bsn(" 1234 56 782 "), True)
        self.assertIs(M.is_geldig_bsn("111.222.333"), True)

    def test_andere_tekens_ongeldig(self):
        for tekst in ("123-456-782", "12345678a", "123456782!", "1234_56782"):
            self.assertIs(M.is_geldig_bsn(tekst), False, tekst)

    def test_aantal_cijfers(self):
        self.assertIs(M.is_geldig_bsn("1234567820"), False)
        self.assertIs(M.is_geldig_bsn("0123456782"), False)
        self.assertIs(M.is_geldig_bsn(""), False)
        self.assertIs(M.is_geldig_bsn("   "), False)

    def test_alleen_nullen(self):
        self.assertIs(M.is_geldig_bsn("000000000"), False)
        self.assertIs(M.is_geldig_bsn("000.000.000"), False)

    def test_een_cijfer_veranderd(self):
        self.assertIs(M.is_geldig_bsn("123456783"), False)
        self.assertIs(M.is_geldig_bsn("223456782"), False)


if __name__ == "__main__":
    unittest.main()
