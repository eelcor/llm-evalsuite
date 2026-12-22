import time
import unittest

import oplossing as M


def rooster(n=100):
    g = {}
    for i in range(n):
        for j in range(n):
            buren = {}
            for di, dj in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                a, b = i + di, j + dj
                if 0 <= a < n and 0 <= b < n:
                    buren[f"r{a}k{b}"] = (i * 31 + j * 17 + di * 7 + dj * 3) % 9 + 1
            g[f"r{i}k{j}"] = buren
    return g


class TestRoute(unittest.TestCase):
    def controleer(self, graaf, start, doel, verwacht):
        uit = M.kortste_route(graaf, start, doel)
        self.assertIsNotNone(uit, f"{start} -> {doel}")
        afstand, route = uit
        self.assertAlmostEqual(afstand, verwacht, places=9)
        self.assertEqual(route[0], start)
        self.assertEqual(route[-1], doel)
        totaal = 0
        for a, b in zip(route, route[1:]):
            self.assertIn(b, graaf.get(a, {}), f"verbinding {a} -> {b} bestaat niet")
            totaal += graaf[a][b]
        self.assertAlmostEqual(totaal, verwacht, places=9, msg="route telt niet op tot de afstand")

    def test_zichtbare_voorbeelden(self):
        g = {"Stadhuis": {"Markt": 4, "Station": 1}, "Station": {"Markt": 2}, "Markt": {"Haven": 5}}
        self.assertEqual(M.kortste_route(g, "Stadhuis", "Haven"), (8, ["Stadhuis", "Station", "Markt", "Haven"]))
        self.assertIsNone(M.kortste_route(g, "Haven", "Stadhuis"))

    def test_start_is_doel(self):
        self.assertEqual(M.kortste_route({"A": {"B": 1}}, "A", "A"), (0, ["A"]))
        self.assertEqual(M.kortste_route({"A": {"B": 1}}, "B", "B"), (0, ["B"]))

    def test_onbekend_knooppunt(self):
        g = {"A": {"B": 1}}
        with self.assertRaises(KeyError):
            M.kortste_route(g, "Z", "A")
        with self.assertRaises(KeyError):
            M.kortste_route(g, "A", "Z")

    def test_eenrichtingsverkeer(self):
        g = {"A": {"B": 1}, "B": {}}
        self.assertIsNone(M.kortste_route(g, "B", "A"))

    def test_knooppunt_alleen_als_buur(self):
        g = {"A": {"B": 1}, "B": {"C": 2}}
        self.controleer(g, "A", "C", 3)
        self.assertIsNone(M.kortste_route(g, "C", "A"))

    def test_onbereikbaar(self):
        g = {"A": {"B": 1}, "C": {"D": 1}}
        self.assertIsNone(M.kortste_route(g, "A", "D"))

    def test_negatieve_lengte(self):
        with self.assertRaises(ValueError):
            M.kortste_route({"A": {"B": 2, "C": 5}, "C": {"B": -4}}, "A", "B")

    def test_minder_stappen_is_niet_korter(self):
        g = {"S": {"T": 10, "A": 1}, "A": {"B": 1}, "B": {"C": 1}, "C": {"T": 1}}
        self.controleer(g, "S", "T", 4)

    def test_later_gevonden_kortere_weg(self):
        g = {"S": {"A": 1, "B": 4}, "A": {"B": 1}, "B": {"T": 1}}
        self.controleer(g, "S", "T", 3)
        self.assertEqual(M.kortste_route(g, "S", "T")[1], ["S", "A", "B", "T"])

    def test_lengte_nul(self):
        g = {"A": {"B": 0}, "B": {"C": 0}, "C": {"D": 1}}
        self.controleer(g, "A", "D", 1)

    def test_kommagetallen(self):
        g = {"A": {"B": 0.1, "C": 0.35}, "B": {"C": 0.2}}
        self.controleer(g, "A", "C", 0.3)

    def test_meerdere_kortste_routes(self):
        g = {"A": {"B": 1, "C": 1}, "B": {"D": 1}, "C": {"D": 1}}
        self.controleer(g, "A", "D", 2)

    def test_groot_rooster_snel(self):
        g = rooster(100)
        t0 = time.perf_counter()
        self.controleer(g, "r0k0", "r99k99", 627)
        self.controleer(g, "r99k0", "r0k99", 693)
        self.assertLess(time.perf_counter() - t0, 5.0, "te traag voor 10.000 knooppunten")


if __name__ == "__main__":
    unittest.main()
