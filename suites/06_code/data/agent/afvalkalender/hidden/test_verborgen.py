import datetime as dt
import unittest

import afvalkalender as A

D = dt.date


class TestBestaandeFuncties(unittest.TestCase):
    def test_soorten_en_ophaaldagen(self):
        self.assertEqual(A.soorten("Oude Centrum"), ["gft", "papier", "rest"])
        self.assertEqual(len(A.ophaaldagen("Oude Centrum", "rest", 2027)), 52)
        self.assertEqual(A.ophaaldagen("De Weiden", "gft", 2027)[-1], D(2027, 12, 24))


class TestVolgendeOphalingVerborgen(unittest.TestCase):
    def test_zichtbare_gevallen(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2027, 3, 1)), D(2027, 3, 1))
        self.assertEqual(A.volgende_ophaling("Oosterhaven", "gft", D(2027, 3, 1)), D(2027, 3, 10))

    def test_dag_na_ophaaldag(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2027, 3, 2)), D(2027, 3, 8))

    def test_voor_de_eerste_ophaaldag(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2026, 12, 1)), D(2027, 1, 4))

    def test_om_de_vier_weken(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "papier", D(2027, 2, 13)), D(2027, 3, 12))

    def test_feestdag_schuift_een_dag(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2027, 4, 5), [D(2027, 4, 5)]), D(2027, 4, 6))

    def test_twee_feestdagen_achter_elkaar(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2027, 4, 5), [D(2027, 4, 5), D(2027, 4, 6)]),
                         D(2027, 4, 7))

    def test_zaterdag_mag_zondag_niet(self):
        # 22 januari 2027 is een vrijdag (gft De Weiden)
        self.assertEqual(A.volgende_ophaling("De Weiden", "gft", D(2027, 1, 20), [D(2027, 1, 22)]), D(2027, 1, 23))
        self.assertEqual(A.volgende_ophaling("De Weiden", "gft", D(2027, 1, 20), [D(2027, 1, 22), D(2027, 1, 23)]),
                         D(2027, 1, 25))

    def test_vanaf_op_de_verschoven_dag(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2027, 4, 6), [D(2027, 4, 5)]), D(2027, 4, 6))

    def test_vanaf_tussen_gewone_en_verschoven_dag(self):
        feest = {D(2027, 1, 22), D(2027, 1, 23)}
        self.assertEqual(A.volgende_ophaling("De Weiden", "gft", D(2027, 1, 24), feest), D(2027, 1, 25))

    def test_feestdag_op_andere_dag_doet_niets(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2027, 3, 2), [D(2027, 3, 3)]), D(2027, 3, 8))

    def test_over_de_jaargrens(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", D(2027, 12, 28)), D(2028, 1, 3))
        self.assertEqual(A.volgende_ophaling("De Weiden", "gft", D(2027, 12, 25)), D(2028, 1, 7))

    def test_verschuiving_over_de_jaargrens(self):
        feest = (D(2027, 12, 30), D(2027, 12, 31), D(2028, 1, 1))
        self.assertEqual(A.volgende_ophaling("De Weiden", "rest", D(2027, 12, 29), feest), D(2028, 1, 3))

    def test_feestdagen_als_set_en_standaard_leeg(self):
        self.assertEqual(A.volgende_ophaling("Oosterhaven", "rest", D(2027, 3, 1), {D(2027, 3, 2)}), D(2027, 3, 3))
        self.assertEqual(A.volgende_ophaling("Oosterhaven", "rest", D(2027, 3, 1)), D(2027, 3, 2))

    def test_onbekende_wijk_of_soort(self):
        with self.assertRaises(KeyError):
            A.volgende_ophaling("Atlantis", "rest", D(2027, 3, 1))
        with self.assertRaises(KeyError):
            A.volgende_ophaling("De Weiden", "papier", D(2027, 3, 1))


if __name__ == "__main__":
    unittest.main()
