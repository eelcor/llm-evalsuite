import datetime as dt
import unittest

import oplossing as M

MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
           "september", "oktober", "november", "december"]


class TestDatum(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertEqual(M.parse_datum("3 maart 2027"), dt.date(2027, 3, 3))
        self.assertEqual(M.parse_datum("woensdag 17 Feb 2027"), dt.date(2027, 2, 17))
        with self.assertRaises(ValueError):
            M.parse_datum("31 april 2027")

    def test_alle_maanden_voluit(self):
        for i, naam in enumerate(MAANDEN, start=1):
            self.assertEqual(M.parse_datum(f"1 {naam} 2027"), dt.date(2027, i, 1), naam)

    def test_afkortingen(self):
        for tekst, maand in (("5 jan 2027", 1), ("5 mrt 2027", 3), ("5 sep 2027", 9),
                             ("5 sept 2027", 9), ("5 nov 2027", 11), ("5 dec 2027", 12)):
            self.assertEqual(M.parse_datum(tekst), dt.date(2027, maand, 5), tekst)

    def test_afkorting_met_punt(self):
        self.assertEqual(M.parse_datum("12 okt. 2027"), dt.date(2027, 10, 12))
        self.assertEqual(M.parse_datum("12 Sept. 2027"), dt.date(2027, 9, 12))

    def test_hoofdletters(self):
        self.assertEqual(M.parse_datum("3 MAART 2027"), dt.date(2027, 3, 3))
        self.assertEqual(M.parse_datum("Maandag 1 Maart 2027"), dt.date(2027, 3, 1))

    def test_voorloopnul_en_witruimte(self):
        self.assertEqual(M.parse_datum("03 maart 2027"), dt.date(2027, 3, 3))
        self.assertEqual(M.parse_datum("  12   okt.   2027  "), dt.date(2027, 10, 12))

    def test_weekdag_niet_gecontroleerd(self):
        # 3 maart 2027 is een woensdag; de weekdag wordt genegeerd.
        self.assertEqual(M.parse_datum("maandag 3 maart 2027"), dt.date(2027, 3, 3))

    def test_schrikkeljaar(self):
        self.assertEqual(M.parse_datum("29 februari 2028"), dt.date(2028, 2, 29))
        with self.assertRaises(ValueError):
            M.parse_datum("29 februari 2027")

    def test_niet_bestaande_dag(self):
        for tekst in ("0 maart 2027", "32 januari 2027", "31 juni 2027"):
            with self.assertRaises(ValueError, msg=tekst):
                M.parse_datum(tekst)

    def test_onbekende_maand(self):
        for tekst in ("3 maartt 2027", "3 march 2027", "3 13 2027"):
            with self.assertRaises(ValueError, msg=tekst):
                M.parse_datum(tekst)

    def test_andere_vorm(self):
        for tekst in ("3 maart", "maart 3 2027", "3-3-2027", "", "3 maart 27", "3 maart 2027 extra tekst"):
            with self.assertRaises(ValueError, msg=tekst):
                M.parse_datum(tekst)

    def test_geeft_date_en_geen_datetime(self):
        self.assertIs(type(M.parse_datum("3 maart 2027")), dt.date)


if __name__ == "__main__":
    unittest.main()
