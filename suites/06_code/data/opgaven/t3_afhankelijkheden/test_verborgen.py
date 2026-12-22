import unittest

import oplossing as M


class TestAfhankelijkheden(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertEqual(M.sorteer_taken({"vergunning": ["aanvraag", "advies"], "advies": ["aanvraag"], "aanvraag": []}),
                         ["aanvraag", "advies", "vergunning"])
        self.assertEqual(M.sorteer_taken({"d": ["a"], "c": ["b"], "b": [], "a": []}), ["a", "b", "c", "d"])
        with self.assertRaises(ValueError):
            M.sorteer_taken({"x": ["y"], "y": ["x"]})

    def test_leeg(self):
        self.assertEqual(M.sorteer_taken({}), [])

    def test_taak_alleen_als_afhankelijkheid(self):
        self.assertEqual(M.sorteer_taken({"publiceren": ["besluit"], "besluit": ["advies", "zienswijze"]}),
                         ["advies", "zienswijze", "besluit", "publiceren"])

    def test_dubbele_afhankelijkheid(self):
        self.assertEqual(M.sorteer_taken({"b": ["a", "a", "a"], "a": []}), ["a", "b"])

    def test_keuze_steeds_de_kleinste(self):
        afh = {"e": ["a"], "b": ["d"], "c": [], "a": [], "d": []}
        # beschikbaar: a, c, d -> a; dan c, d, e -> c; dan d, e -> d; dan b, e -> b; dan e
        self.assertEqual(M.sorteer_taken(afh), ["a", "c", "d", "b", "e"])

    def test_stringvergelijking(self):
        self.assertEqual(M.sorteer_taken({"a": [], "B": [], "10": [], "9": []}), ["10", "9", "B", "a"])

    def test_zelfverwijzing(self):
        with self.assertRaises(ValueError):
            M.sorteer_taken({"a": ["a"]})

    def test_cyclus_tussen_andere_taken(self):
        with self.assertRaises(ValueError):
            M.sorteer_taken({"start": [], "a": ["start", "c"], "b": ["a"], "c": ["b"], "eind": ["c"]})

    def test_cyclus_via_taak_zonder_sleutel_kan_niet(self):
        self.assertEqual(M.sorteer_taken({"b": ["a"], "c": ["a"]}), ["a", "b", "c"])

    def test_lange_keten(self):
        n = 20000
        afh = {f"t{i:05d}": [f"t{i - 1:05d}"] for i in range(n - 1, 0, -1)}
        uit = M.sorteer_taken(afh)
        self.assertEqual(uit, [f"t{i:05d}" for i in range(n)])

    def test_veel_losse_taken(self):
        afh = {f"k{i:05d}": [] for i in range(20000, 0, -1)}
        self.assertEqual(M.sorteer_taken(afh), sorted(afh))

    def test_geeft_lijst(self):
        self.assertIsInstance(M.sorteer_taken({"a": []}), list)


if __name__ == "__main__":
    unittest.main()
