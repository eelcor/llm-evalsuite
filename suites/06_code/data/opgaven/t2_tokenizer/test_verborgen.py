import unittest

import oplossing as M


class TestTokenizer(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertEqual(M.tokeniseer("De auto's staan bij de e-mail-balie."),
                         ["de", "auto's", "staan", "bij", "de", "e-mail-balie", "."])
        self.assertEqual(M.tokeniseer("Prijs: 1.250,50 euro (incl. btw)!"),
                         ["prijs", ":", "1.250,50", "euro", "(", "incl", ".", "btw", ")", "!"])

    def test_leeg_en_witruimte(self):
        self.assertEqual(M.tokeniseer(""), [])
        self.assertEqual(M.tokeniseer("  \t\n "), [])
        self.assertEqual(M.tokeniseer("een\ttwee\nDRIE  vier"), ["een", "twee", "drie", "vier"])

    def test_accenten(self):
        self.assertEqual(M.tokeniseer("Café één Überhaupt"), ["café", "één", "überhaupt"])

    def test_koppelteken_aan_het_eind(self):
        self.assertEqual(M.tokeniseer("zorg- en welzijn"), ["zorg", "-", "en", "welzijn"])
        self.assertEqual(M.tokeniseer("a--b"), ["a", "-", "-", "b"])

    def test_apostrof_aan_het_begin(self):
        self.assertEqual(M.tokeniseer("'s avonds"), ["'", "s", "avonds"])

    def test_komma_en_punt_alleen_tussen_cijfers(self):
        self.assertEqual(M.tokeniseer("appels,peren"), ["appels", ",", "peren"])
        self.assertEqual(M.tokeniseer("3,a"), ["3", ",", "a"])
        self.assertEqual(M.tokeniseer("Het is 12."), ["het", "is", "12", "."])
        self.assertEqual(M.tokeniseer("1..2"), ["1", ".", ".", "2"])
        self.assertEqual(M.tokeniseer("1.000.000,50"), ["1.000.000,50"])

    def test_koppelteken_tussen_cijfers(self):
        self.assertEqual(M.tokeniseer("periode 2027-2030"), ["periode", "2027-2030"])
        self.assertEqual(M.tokeniseer("A2-route"), ["a2-route"])

    def test_combinaties(self):
        self.assertEqual(M.tokeniseer("co-ouder's"), ["co-ouder's"])

    def test_underscore_is_los_teken(self):
        self.assertEqual(M.tokeniseer("a_b"), ["a", "_", "b"])

    def test_emoji_en_symbolen(self):
        self.assertEqual(M.tokeniseer("Top👍 €5"), ["top", "👍", "€", "5"])

    def test_lange_tekst(self):
        tekst = "De gemeente Voorbeeldstad, wijk Oosterhaven: 1.250,50 euro. " * 2000
        tokens = M.tokeniseer(tekst)
        self.assertEqual(len(tokens), 10 * 2000)
        self.assertEqual(tokens[:11], ["de", "gemeente", "voorbeeldstad", ",", "wijk", "oosterhaven", ":",
                                       "1.250,50", "euro", ".", "de"])


if __name__ == "__main__":
    unittest.main()
