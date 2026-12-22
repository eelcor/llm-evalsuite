"""Verborgen tests voor de meldingen-API: start de server als apart proces en praat er via urllib mee."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HIER, "meldingen_api.py")


def vrije_poort():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(poort, db):
    env = dict(os.environ, MELDINGEN_POORT=str(poort), MELDINGEN_DB=db)
    proc = subprocess.Popen([sys.executable, "-B", SERVER, "--poort", str(poort), "--db", db],
                            cwd=os.path.dirname(db), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    grens = time.time() + 10
    while time.time() < grens:
        if proc.poll() is not None:
            raise RuntimeError(f"server stopte meteen (exitcode {proc.returncode})")
        try:
            with socket.create_connection(("127.0.0.1", poort), timeout=0.5):
                return proc
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("server luistert na 10 s nog niet")


def stop_server(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


class Basis(unittest.TestCase):
    poort = None

    def verzoek(self, methode, pad, data=None, ruw=None):
        """Geeft (status, content_type, json_of_None). Status None als de server geen antwoord gaf."""
        body = ruw if ruw is not None else (json.dumps(data).encode() if data is not None else None)
        req = urllib.request.Request(f"http://127.0.0.1:{self.poort}{pad}", data=body, method=methode)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                status, soort, inhoud = r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            status, soort, inhoud = e.code, e.headers.get("Content-Type", ""), e.read()
        except (urllib.error.URLError, ConnectionError, socket.timeout, TimeoutError) as e:
            return None, "", f"geen antwoord: {e}"
        try:
            return status, soort, json.loads(inhoud.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return status, soort, None

    def nieuw(self, categorie="verlichting", omschrijving="Lantaarnpaal brandt niet", **extra):
        data = {"categorie": categorie, "omschrijving": omschrijving}
        data.update(extra)
        status, _, melding = self.verzoek("POST", "/meldingen", data)
        self.assertEqual(status, 201, melding)
        return melding


class TestApi(Basis):
    @classmethod
    def setUpClass(cls):
        cls.map = tempfile.mkdtemp()
        cls.poort = vrije_poort()
        cls.proc = start_server(cls.poort, os.path.join(cls.map, "meldingen.db"))

    @classmethod
    def tearDownClass(cls):
        stop_server(cls.proc)
        shutil.rmtree(cls.map, ignore_errors=True)

    def test_post_geldig(self):
        status, soort, m = self.verzoek("POST", "/meldingen", {"categorie": "afval", "omschrijving": "Volle container",
                                                              "locatie": "Kanaalzone"})
        self.assertEqual(status, 201)
        self.assertIn("application/json", soort)
        self.assertIsInstance(m["id"], int)
        self.assertEqual((m["categorie"], m["omschrijving"], m["locatie"], m["status"]),
                         ("afval", "Volle container", "Kanaalzone", "nieuw"))

    def test_post_zonder_locatie(self):
        m = self.nieuw(categorie="groen", omschrijving="Boom hangt over het fietspad")
        self.assertIsNone(m.get("locatie"))

    def test_post_ongeldige_categorie(self):
        status, _, m = self.verzoek("POST", "/meldingen", {"categorie": "parkeren", "omschrijving": "Auto op de stoep"})
        self.assertEqual(status, 400)
        self.assertIn("fout", m)

    def test_post_lege_of_ontbrekende_omschrijving(self):
        for data in ({"categorie": "afval", "omschrijving": "   "}, {"categorie": "afval"},
                     {"categorie": "afval", "omschrijving": 12}):
            status, _, _ = self.verzoek("POST", "/meldingen", data)
            self.assertEqual(status, 400, data)

    def test_post_geen_json_of_geen_object(self):
        status, _, _ = self.verzoek("POST", "/meldingen", ruw=b"dit is geen json")
        self.assertEqual(status, 400)
        status, _, _ = self.verzoek("POST", "/meldingen", ruw=b'["afval", "kapot"]')
        self.assertEqual(status, 400)

    def test_get_een(self):
        m = self.nieuw(categorie="wegdek", omschrijving="Gat in de weg")
        status, soort, terug = self.verzoek("GET", f"/meldingen/{m['id']}")
        self.assertEqual(status, 200)
        self.assertIn("application/json", soort)
        self.assertEqual(terug, m)

    def test_get_onbekend_id(self):
        status, _, m = self.verzoek("GET", "/meldingen/999999")
        self.assertEqual(status, 404)
        self.assertIn("fout", m)

    def test_get_id_geen_getal(self):
        status, _, _ = self.verzoek("GET", "/meldingen/abc")
        self.assertEqual(status, 404)

    def test_get_lijst_oplopend(self):
        a = self.nieuw(omschrijving="Eerste")
        b = self.nieuw(omschrijving="Tweede")
        status, _, lijst = self.verzoek("GET", "/meldingen")
        self.assertEqual(status, 200)
        ids = [m["id"] for m in lijst]
        self.assertEqual(ids, sorted(ids))
        self.assertIn(a["id"], ids)
        self.assertIn(b["id"], ids)

    def test_get_lijst_filter_status(self):
        m = self.nieuw(categorie="overlast", omschrijving="Geluidsoverlast")
        self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "in_behandeling"})
        status, _, lijst = self.verzoek("GET", "/meldingen?status=in_behandeling")
        self.assertEqual(status, 200)
        self.assertIn(m["id"], [x["id"] for x in lijst])
        self.assertTrue(all(x["status"] == "in_behandeling" for x in lijst))
        status, _, lijst = self.verzoek("GET", "/meldingen?status=nieuw")
        self.assertNotIn(m["id"], [x["id"] for x in lijst])

    def test_get_lijst_onbekende_status(self):
        status, _, _ = self.verzoek("GET", "/meldingen?status=klaar")
        self.assertEqual(status, 400)

    def test_patch_toegestane_overgangen(self):
        m = self.nieuw()
        status, _, terug = self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "in_behandeling"})
        self.assertEqual(status, 200)
        self.assertEqual(terug["status"], "in_behandeling")
        status, _, terug = self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "afgehandeld"})
        self.assertEqual(status, 200)
        self.assertEqual(terug["status"], "afgehandeld")
        _, _, opgehaald = self.verzoek("GET", f"/meldingen/{m['id']}")
        self.assertEqual(opgehaald["status"], "afgehandeld")

    def test_patch_nieuw_naar_afgewezen(self):
        m = self.nieuw()
        status, _, terug = self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "afgewezen"})
        self.assertEqual(status, 200)
        self.assertEqual(terug["status"], "afgewezen")

    def test_patch_overgang_niet_toegestaan(self):
        m = self.nieuw()
        status, _, terug = self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "afgehandeld"})
        self.assertEqual(status, 409)
        self.assertIn("fout", terug)
        _, _, opgehaald = self.verzoek("GET", f"/meldingen/{m['id']}")
        self.assertEqual(opgehaald["status"], "nieuw")

    def test_patch_naar_dezelfde_status(self):
        m = self.nieuw()
        status, _, _ = self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "nieuw"})
        self.assertEqual(status, 409)

    def test_patch_vanuit_eindstatus(self):
        m = self.nieuw()
        self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "afgewezen"})
        status, _, _ = self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "in_behandeling"})
        self.assertEqual(status, 409)

    def test_patch_onbekende_of_ontbrekende_status(self):
        m = self.nieuw()
        for data in ({"status": "klaar"}, {}, {"staat": "nieuw"}):
            status, _, _ = self.verzoek("PATCH", f"/meldingen/{m['id']}", data)
            self.assertEqual(status, 400, data)

    def test_patch_onbekend_id(self):
        status, _, _ = self.verzoek("PATCH", "/meldingen/999999", {"status": "in_behandeling"})
        self.assertEqual(status, 404)

    def test_onbekend_pad(self):
        status, _, m = self.verzoek("GET", "/onbekend")
        self.assertEqual(status, 404)
        self.assertIn("fout", m)

    def test_foutantwoord_is_json(self):
        status, soort, m = self.verzoek("GET", "/meldingen/999999")
        self.assertIn("application/json", soort)
        self.assertIsInstance(m, dict)


class TestPersistentie(Basis):
    def test_melding_overleeft_herstart(self):
        map_ = tempfile.mkdtemp()
        db = os.path.join(map_, "meldingen.db")
        proc = None
        try:
            self.poort = vrije_poort()
            proc = start_server(self.poort, db)
            m = self.nieuw(categorie="groen", omschrijving="Gras te hoog")
            self.verzoek("PATCH", f"/meldingen/{m['id']}", {"status": "in_behandeling"})
            stop_server(proc)
            self.poort = vrije_poort()
            proc = start_server(self.poort, db)
            status, _, terug = self.verzoek("GET", f"/meldingen/{m['id']}")
            self.assertEqual(status, 200)
            self.assertEqual(terug["omschrijving"], "Gras te hoog")
            self.assertEqual(terug["status"], "in_behandeling")
        finally:
            stop_server(proc)
            shutil.rmtree(map_, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
