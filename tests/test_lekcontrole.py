"""Tests voor de lekcontrole. Gevoelige voorbeelden worden pas tijdens de test in elkaar gezet,
zodat dit bestand zelf schoon blijft voor de lekcontrole."""
import os
import subprocess
import sys
import tempfile
import unittest

WORTEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WORTEL, "lekcontrole"))

import lekcontrole as lk  # noqa: E402


def cats(tekst):
    return {c for c, _ in lk.generiek(tekst)}


class TestGeneriek(unittest.TestCase):
    def test_ip(self):
        self.assertIn("ip-adres", cats("server op " + "10.20." + "30.40"))
        self.assertIn("ip-adres", cats("tailnet " + "100.101." + "102.103"))
        self.assertEqual(cats("lokaal 127.0.0.1 en 0.0.0.0 en voorbeeld 192.0.2.10"), set())
        self.assertEqual(cats("versie 1.2.3.4567 en 999.1.1.1"), set())

    def test_ipv6(self):
        self.assertIn("ipv6-adres", cats("adres " + "fd7a:115c:" + "a1e0::1"))
        self.assertEqual(cats("om 12:30:45 en ::1"), set())

    def test_mail(self):
        self.assertIn("e-mailadres", cats("mail " + "jan" + "@" + "bedrijf.nl"))
        self.assertEqual(cats("info@voorbeeldstad.example of a@example.org of noreply@anthropic.com"), set())
        self.assertEqual(cats("+@functools.lru_cache en @dataclass"), set())

    def test_pad(self):
        self.assertIn("persoonlijk pad", cats("zie " + "/ho" + "me/jan/data"))
        self.assertIn("persoonlijk pad", cats("C:" + "\\Users\\" + "piet\\x"))
        self.assertEqual(cats("zie /home/gebruiker/map"), set())

    def test_sleutels(self):
        voorbeelden = [
            "s" + "k-" + "A" * 30,
            "h" + "f_" + "b" * 30,
            "gh" + "p_" + "c" * 36,
            "AK" + "IA" + "ABCDEFGHIJKLMNOP",
            "-----BEGIN " + "RSA PRIVATE KEY-----",
            "Authorization: Bear" + "er " + "d" * 30,
            "api_key = " + "'" + "e" * 20 + "'",
        ]
        for v in voorbeelden:
            self.assertTrue(lk.generiek(v), v[:6])
        self.assertEqual(lk.generiek('"Authorization": "Bearer " + arm.sleutel'), [])

    def test_verboden_bestanden(self):
        for naam in (".env", "map/.env.lokaal", "config.lokaal.json", "x.key", "id_ed25519"):
            self.assertTrue(lk.VERBODEN_BESTANDEN.search(naam), naam)
        self.assertFalse(lk.VERBODEN_BESTANDEN.search("config.voorbeeld.json"))

    def test_sleutel_wordt_gemaskeerd(self):
        s = "s" + "k-" + "Z" * 30
        gevonden = lk.generiek(s)[0][1]
        self.assertNotIn("Z" * 10, gevonden)


class TestEigenLijst(unittest.TestCase):
    def test_eigen_lijst(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write("# commentaar\ngeheimproject\nre:\\bpoort\\s*9\\d{3}\\b\n")
            pad = fh.name
        try:
            p = lk.lees_eigen_lijst(pad)
            self.assertTrue(lk.eigen("Het Geheimproject start", p))
            self.assertFalse(lk.eigen("niets aan de hand", p))
            self.assertTrue(lk.eigen("draait op poort 9123", p))
        finally:
            os.unlink(pad)

    def test_map_zonder_git(self):
        with tempfile.TemporaryDirectory() as d, tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as lijst:
            lijst.write("geheimproject\n")
            lijst.flush()
            for naam, inhoud in (("a.md", "Over het geheimproject.\n"), ("b.md", "Schoon bestand.\n")):
                with open(os.path.join(d, naam), "w") as fh:
                    fh.write(inhoud)
            p = subprocess.run([sys.executable, os.path.join(WORTEL, "lekcontrole", "lekcontrole.py"),
                                "--pad", d, "--lijst", lijst.name], capture_output=True, text=True, cwd=d)
            os.unlink(lijst.name)
        self.assertEqual(p.returncode, 1)
        self.assertIn("a.md:1: eigen lijst", p.stdout)
        self.assertNotIn("b.md", p.stdout)


if __name__ == "__main__":
    unittest.main()
