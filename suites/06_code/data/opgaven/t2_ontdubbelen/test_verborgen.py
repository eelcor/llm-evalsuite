import copy
import unittest

import oplossing as M


def rec(naam, postcode="1234 AB", huisnummer="1", **extra):
    r = {"naam": naam, "postcode": postcode, "huisnummer": huisnummer}
    r.update(extra)
    return r


class TestOntdubbelen(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        records = [
            {"naam": "Zoë de Vries", "postcode": "1234 AB", "huisnummer": "12a", "telefoon": ""},
            {"naam": "Thijs Hoekstra", "postcode": "1234 AB", "huisnummer": "14", "telefoon": "0600000001"},
            {"naam": "zoe de vries", "postcode": "1234ab", "huisnummer": "12 A", "telefoon": "0600000002"},
        ]
        uit = M.ontdubbel(records)
        self.assertEqual([r["naam"] for r in uit], ["Zoë de Vries", "Thijs Hoekstra"])
        self.assertEqual(uit[0]["telefoon"], "0600000002")

    def test_leeg(self):
        self.assertEqual(M.ontdubbel([]), [])

    def test_accenten(self):
        uit = M.ontdubbel([rec("José Pérez"), rec("Jose Perez"), rec("JOSÉ PEREZ")])
        self.assertEqual(len(uit), 1)
        self.assertEqual(uit[0]["naam"], "José Pérez")

    def test_leestekens_en_spaties_in_naam(self):
        uit = M.ontdubbel([rec("Noor El-Amrani"), rec("noor el amrani"), rec("N.O.O.R. El Amrani"),
                           rec("Noor  ElAmrani"), rec("Noor El'Amrani")])
        self.assertEqual(len(uit), 1)

    def test_postcode_en_huisnummer(self):
        uit = M.ontdubbel([rec("Femke Dijkstra", "1234ab", "7 B"), rec("Femke Dijkstra", "1234 AB", "7b"),
                           rec("Femke Dijkstra", " 1234\tab ", " 7  b ")])
        self.assertEqual(len(uit), 1)

    def test_ander_huisnummer_of_postcode_is_niet_dubbel(self):
        uit = M.ontdubbel([rec("Femke Dijkstra", "1234 AB", "7"), rec("Femke Dijkstra", "1234 AB", "7a"),
                           rec("Femke Dijkstra", "1234 AC", "7")])
        self.assertEqual(len(uit), 3)

    def test_volgorde_en_eerste_blijft(self):
        uit = M.ontdubbel([rec("B"), rec("A"), rec("b"), rec("C"), rec("a")])
        self.assertEqual([r["naam"] for r in uit], ["B", "A", "C"])

    def test_eerste_niet_lege_waarde_wint(self):
        uit = M.ontdubbel([rec("Lotte Brouwer", email=""), rec("Lotte Brouwer", email="lotte@voorbeeldstad.example"),
                           rec("Lotte Brouwer", email="anders@voorbeeldstad.example")])
        self.assertEqual(uit[0]["email"], "lotte@voorbeeldstad.example")

    def test_ontbrekend_veld_aangevuld(self):
        uit = M.ontdubbel([rec("Gerrit Postma"), rec("gerrit postma", telefoon="0600000003")])
        self.assertEqual(uit[0]["telefoon"], "0600000003")

    def test_witruimte_en_none_zijn_leeg(self):
        uit = M.ontdubbel([rec("Gerrit Postma", telefoon="   ", wijk=None),
                           rec("Gerrit Postma", telefoon="0600000004", wijk="De Weiden")])
        self.assertEqual(uit[0]["telefoon"], "0600000004")
        self.assertEqual(uit[0]["wijk"], "De Weiden")

    def test_bestaande_waarde_niet_overschreven(self):
        uit = M.ontdubbel([rec("Gerrit Postma", telefoon="0600000005"), rec("Gerrit Postma", telefoon="0600000006")])
        self.assertEqual(uit[0]["telefoon"], "0600000005")

    def test_invoer_ongewijzigd_en_nieuwe_dicts(self):
        records = [rec("Wilma Jansen", telefoon=""), rec("wilma jansen", telefoon="0600000007")]
        kopie = copy.deepcopy(records)
        uit = M.ontdubbel(records)
        self.assertEqual(records, kopie)
        self.assertIsNot(uit[0], records[0])


if __name__ == "__main__":
    unittest.main()
