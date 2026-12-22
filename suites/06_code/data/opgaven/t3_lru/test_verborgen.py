import unittest

import oplossing as M


class Klok:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class TestLRU(unittest.TestCase):
    def setUp(self):
        self.klok = Klok()

    def nieuw(self, capaciteit=2, ttl=10):
        return M.LRUCache(capaciteit, ttl=ttl, klok=self.klok)

    def test_zichtbaar_voorbeeld(self):
        c = self.nieuw()
        c.put("a", 1)
        c.put("b", 2)
        self.assertEqual(c.get("a"), 1)
        c.put("c", 3)
        self.assertIsNone(c.get("b"))
        self.klok.t = 10.0
        self.assertEqual(c.get("a", "weg"), "weg")
        self.assertEqual(len(c), 0)

    def test_ongeldige_capaciteit(self):
        for cap in (0, -3):
            with self.assertRaises(ValueError):
                M.LRUCache(cap, ttl=10, klok=self.klok)

    def test_ontbrekend_geeft_standaard(self):
        c = self.nieuw()
        self.assertIsNone(c.get("x"))
        self.assertEqual(c.get("x", 42), 42)

    def test_none_als_waarde(self):
        c = self.nieuw()
        c.put("x", None)
        self.assertIsNone(c.get("x", "standaard"))
        self.assertEqual(len(c), 1)

    def test_bestaande_sleutel_bijwerken_zonder_verwijderen(self):
        c = self.nieuw()
        c.put("a", 1)
        c.put("b", 2)
        c.put("a", 10)
        self.assertEqual(c.get("a"), 10)
        self.assertEqual(c.get("b"), 2)
        self.assertEqual(len(c), 2)

    def test_put_vernieuwt_vervaltijd(self):
        c = self.nieuw()
        c.put("a", 1)
        self.klok.t = 8
        c.put("a", 2)
        self.klok.t = 12
        self.assertEqual(c.get("a"), 2)
        self.klok.t = 18
        self.assertIsNone(c.get("a"))

    def test_get_verlengt_niet(self):
        c = self.nieuw()
        c.put("a", 1)
        self.klok.t = 9
        self.assertEqual(c.get("a"), 1)
        self.klok.t = 10
        self.assertIsNone(c.get("a"))

    def test_grens_van_vervaltijd(self):
        c = self.nieuw()
        c.put("a", 1)
        self.klok.t = 9.999
        self.assertEqual(c.get("a"), 1)
        self.klok.t = 10.0
        self.assertEqual(c.get("a", "weg"), "weg")

    def test_get_maakt_recent(self):
        c = self.nieuw()
        c.put("a", 1)
        c.put("b", 2)
        c.get("a")
        c.put("c", 3)
        self.assertEqual(c.get("a"), 1)
        self.assertIsNone(c.get("b"))
        self.assertEqual(c.get("c"), 3)

    def test_eerst_verlopen_items_weg(self):
        c = self.nieuw()
        c.put("a", 1)          # vervalt op 10
        self.klok.t = 5
        c.put("b", 2)          # vervalt op 15
        self.klok.t = 6
        c.get("a")             # nu is b het minst recent gebruikt
        self.klok.t = 10.5     # a is verlopen, b niet
        c.put("c", 3)          # er moet ruimte komen: a (verlopen) gaat weg, niet b
        self.assertEqual(c.get("b"), 2)
        self.assertEqual(c.get("c"), 3)

    def test_len_telt_verlopen_niet_mee(self):
        c = self.nieuw(capaciteit=3)
        c.put("a", 1)
        self.klok.t = 5
        c.put("b", 2)
        self.klok.t = 12
        self.assertEqual(len(c), 1)

    def test_capaciteit_een(self):
        c = self.nieuw(capaciteit=1)
        c.put("a", 1)
        c.put("b", 2)
        self.assertIsNone(c.get("a"))
        self.assertEqual(c.get("b"), 2)
        self.assertEqual(len(c), 1)

    def test_veel_items(self):
        c = self.nieuw(capaciteit=100, ttl=1000)
        for i in range(10000):
            c.put(i, i * i)
        self.assertEqual(len(c), 100)
        self.assertIsNone(c.get(9899))
        self.assertEqual(c.get(9900), 9900 * 9900)
        self.assertEqual(c.get(9999), 9999 * 9999)

    def test_standaardklok(self):
        c = M.LRUCache(2, ttl=60)
        c.put("a", 1)
        self.assertEqual(c.get("a"), 1)


if __name__ == "__main__":
    unittest.main()
