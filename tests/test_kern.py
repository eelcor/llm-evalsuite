"""Tests voor de gedeelde kern. Draaien: python3 -m unittest discover -s tests"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evalsuite import blind, client, meetfout, rapport, stats, taal  # noqa: E402
from evalsuite.schijnserver import SchijnServer  # noqa: E402


class TestTaal(unittest.TestCase):
    def test_zinnen_en_afkortingen(self):
        zs = taal.zinnen("Dit is bijv. een zin met een afkorting. En nog een!")
        self.assertEqual(len(zs), 2)

    def test_markdown_wordt_proza(self):
        zs = taal.zinnen("# Kop\n\n- punt een\n- punt twee\n\nGewone zin die\ndoorloopt op een nieuwe regel.")
        self.assertEqual(zs, ["punt een.", "punt twee.", "Gewone zin die doorloopt op een nieuwe regel."])

    def test_kopje_zonder_punt_en_citaat(self):
        zs = taal.zinnen("**Wanneer**\nDe container komt op maandag.\n\nWanneer\nHij zei iets. „Dat klopt,” zei ze.")
        self.assertEqual(zs, ["De container komt op maandag.", "Wanneer.", "Hij zei iets.", "„Dat klopt,” zei ze."])

    def test_lijdende_vorm(self):
        self.assertTrue(taal.is_lijdend("De aanvraag wordt door de gemeente beoordeeld."))
        self.assertFalse(taal.is_lijdend("De gemeente beoordeelt de aanvraag."))

    def test_getallen_normaliseren(self):
        self.assertEqual(taal.getallen("€ 1.500,00 en 1500 en 2,5"), {"1500", "2.5"})
        self.assertTrue(taal.bevat_getal("Het kost € 1.250,-", 1250))
        self.assertEqual(taal.getallen("om 21:00 uur"), {"21"})

    def test_diakrieten_euro_emoji_geen_vreemd_schrift(self):
        r = taal.taalzuiverheid("Café, coördinatie, één, € 12, “aanhalingstekens” 👍 enquête")
        self.assertEqual(r["vreemd_schrift"], 0)
        self.assertEqual(r["emoji"], 1)

    def test_vreemd_schrift_gevonden(self):
        r = taal.taalzuiverheid("De gemeente 计划 een nieuw plein en отличный.")
        self.assertEqual(r["blokken"].get("han"), 2)
        self.assertGreater(r["blokken"].get("cyrillisch", 0), 0)

    def test_engels(self):
        r = taal.taalzuiverheid("Dit is the plan, however het werkt.")
        self.assertEqual(r["engelse_woorden"], ["however", "the"])

    def test_overname(self):
        bron = "de gemeente wil het plein opnieuw inrichten met meer groen"
        self.assertEqual(taal.overname(bron, [bron]), 1.0)
        self.assertEqual(taal.overname("iets heel anders zonder enige overlap hier", [bron]), 0.0)

    def test_procestekst(self):
        self.assertTrue(taal.procestekst("Ik heb nu genoeg informatie. Het antwoord is 5."))
        self.assertTrue(taal.procestekst("Laat me eerst de sprekers controleren."))
        self.assertFalse(taal.procestekst("De openingstijden zijn van 9 tot 17 uur."))

    def test_leesbaarheid_ambtelijk(self):
        r = taal.leesbaarheid("Wij verzoeken u derhalve het formulier te retourneren.", ["derhalve", "retourneren"])
        self.assertEqual(r["ambtelijke_termen"], ["derhalve", "retourneren"])


class TestStats(unittest.TestCase):
    def test_wilson(self):
        lo, hi = stats.wilson(8, 10)
        self.assertTrue(0.4 < lo < 0.5 and 0.9 < hi < 0.97)
        self.assertEqual(stats.wilson(0, 0), (0.0, 0.0))

    def test_fisher_bekende_waarde(self):
        # klassiek voorbeeld (thee-proef): [[3,1],[1,3]] -> p = 0,486
        self.assertAlmostEqual(stats.fisher(3, 1, 1, 3), 0.4857, places=3)
        self.assertEqual(stats.fisher(5, 0, 5, 0), 1.0)

    def test_tekentoets(self):
        self.assertAlmostEqual(stats.tekentoets(9, 1), 0.0215, places=3)
        self.assertEqual(stats.tekentoets(0, 0), 1.0)

    def test_cv_en_mediaan(self):
        self.assertEqual(stats.mediaan([3, 1, 2]), 2)
        self.assertEqual(stats.cv([10, 10, 10]), 0.0)


class TestMeetfout(unittest.TestCase):
    def test_soorten(self):
        self.assertEqual(meetfout.meetfout(client.Antwoord(fout="x", http_status=400)), "http")
        self.assertEqual(meetfout.meetfout(client.Antwoord(content="ab", finish_reason="length")), "afgekapt")
        self.assertEqual(meetfout.meetfout(client.Antwoord(reasoning="denk")), "denken_zonder_antwoord")
        self.assertEqual(meetfout.meetfout(client.Antwoord()), "leeg")
        self.assertIsNone(meetfout.meetfout(client.Antwoord(tool_calls=[{"name": "x", "arguments": "{}"}])))
        self.assertIsNone(meetfout.meetfout(client.Antwoord(content="ok", finish_reason="stop")))


class TestClient(unittest.TestCase):
    def test_splits_denken(self):
        self.assertEqual(client.splits_denken("<think>a</think>b"), ("b", "a", True))
        self.assertEqual(client.splits_denken("a</think>b"), ("b", "a", True))
        self.assertEqual(client.splits_denken("gewoon"), ("gewoon", "", False))

    def test_stream_en_niet_stream_gelijk(self):
        def r(body):
            return {"content": "Hallo wereld, dit is een test.", "reasoning": "denk",
                    "tool_calls": [{"name": "t", "arguments": {"a": 1, "b": [1, 2]}}]}
        with SchijnServer(r) as s:
            arm = client.Arm("x", s.base_url, "schijnmodel")
            a = client.chat(arm, [{"role": "user", "content": "hoi"}])
            b = client.chat(arm, [{"role": "user", "content": "hoi"}], stream=True)
        self.assertEqual(a.content, b.content)
        self.assertEqual(a.reasoning, b.reasoning)
        self.assertEqual(json.loads(a.tool_calls[0]["arguments"]), json.loads(b.tool_calls[0]["arguments"]))
        self.assertIsNotNone(b.ttft_s)
        self.assertTrue(b.usage)

    def test_http_fout_en_sleutel_gemaskeerd(self):
        sleutel = "geheim-" + "x" * 12

        def r(body):
            return {"status": 400, "fout_tekst": "slechte sleutel " + sleutel}
        with SchijnServer(r) as s:
            arm = client.Arm("x", s.base_url, "schijnmodel", sleutel=sleutel)
            a = client.chat(arm, [{"role": "user", "content": "hoi"}])
            self.assertNotIn(sleutel, repr(arm))
            self.assertNotIn("sleutel", json.dumps(arm.publiek()))
        self.assertEqual(a.http_status, 400)
        self.assertNotIn(sleutel, a.fout)

    def test_onbereikbaar(self):
        arm = client.Arm("x", "http://127.0.0.1:9/v1", "m", timeout_s=2)
        a = client.chat(arm, [{"role": "user", "content": "hoi"}], pogingen=1)
        self.assertEqual(meetfout.meetfout(a), "verbinding")

    def test_config_env(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            with open(p, "w") as fh:
                json.dump({"armen": {"a": {"base_url": "http://localhost:8000/v1/", "model": "m",
                                           "sleutel_env": "TEST_EVAL_SLEUTEL"}}}, fh)
            os.environ["TEST_EVAL_SLEUTEL"] = "s3"
            armen, _, _ = client.laad_armen(p)
            self.assertEqual(armen["a"].sleutel, "s3")
            self.assertEqual(armen["a"].base_url, "http://localhost:8000/v1")


class TestRapportEnBlind(unittest.TestCase):
    def _res(self, naam, k):
        arm = client.Arm(naam, "http://localhost:8000/v1", "model-" + naam)
        return rapport.resultaat("proef", arm, {"geslaagd": stats.deel(k, 10)},
                                 items=[{"id": "1", "tekst": f"tekst van {naam}"}])

    def test_geen_endpoint_in_resultaat(self):
        self.assertNotIn("localhost", json.dumps(self._res("a", 5)))

    def test_vergelijk(self):
        md = rapport.vergelijk([self._res("a", 2), self._res("b", 9)])
        self.assertIn("+70 pp", md)
        self.assertIn("p (Fisher)", md)

    def test_blind_rondreis(self):
        class Suite:
            BLIND_CRITERIA = ["juistheid"]

            @staticmethod
            def blind_items(r):
                return [{"id": i["id"], "opdracht": "schrijf iets", "tekst": i["tekst"]} for i in r["items"]]

        with tempfile.TemporaryDirectory() as d:
            n = blind.maak(Suite, self._res("a", 1), self._res("b", 1), d)
            self.assertEqual(n, 2)
            sleutel = json.load(open(os.path.join(d, "SLEUTEL-niet-aan-beoordelaar.json")))
            for pakket, s in sleutel["pakketten"].items():
                inhoud = open(os.path.join(d, pakket + ".md")).read()
                self.assertNotIn("model-a", inhoud)
                # de beoordelaar kiest steeds de tekst van arm b
                kant_b = "X" if s["X"] == "B" else "Y"
                with open(os.path.join(d, pakket.replace("pakket-", "oordeel-") + ".json"), "w") as fh:
                    json.dump({"beoordelaar": "mens", "voorkeur": kant_b,
                               "X": {"cijfers": {"juistheid": 8 if kant_b == "X" else 5}},
                               "Y": {"cijfers": {"juistheid": 8 if kant_b == "Y" else 5}}}, fh)
            uit = blind.tel(d)
            self.assertIn("| voorkeur | 0 | 2 | 0 |", uit)
            self.assertIn("1 van 1 paren", uit)
            self.assertNotIn("MODELOORDEEL", uit)


if __name__ == "__main__":
    unittest.main()
