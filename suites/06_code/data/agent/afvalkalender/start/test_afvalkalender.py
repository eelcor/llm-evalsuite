import datetime as dt
import unittest

import afvalkalender as A


class TestBestaand(unittest.TestCase):
    def test_soorten(self):
        self.assertEqual(A.soorten("De Weiden"), ["gft", "rest"])

    def test_ophaaldagen_rest(self):
        dagen = A.ophaaldagen("Oude Centrum", "rest", 2027)
        self.assertEqual(len(dagen), 52)
        self.assertEqual(dagen[0], dt.date(2027, 1, 4))
        self.assertEqual(dagen[-1], dt.date(2027, 12, 27))

    def test_ophaaldagen_papier(self):
        self.assertEqual(A.ophaaldagen("Oude Centrum", "papier", 2027)[:2], [dt.date(2027, 1, 15), dt.date(2027, 2, 12)])


class TestVolgendeOphaling(unittest.TestCase):
    def test_op_de_ophaaldag_zelf(self):
        self.assertEqual(A.volgende_ophaling("Oude Centrum", "rest", dt.date(2027, 3, 1)), dt.date(2027, 3, 1))

    def test_midden_in_de_week(self):
        self.assertEqual(A.volgende_ophaling("Oosterhaven", "gft", dt.date(2027, 3, 1)), dt.date(2027, 3, 10))


if __name__ == "__main__":
    unittest.main()
