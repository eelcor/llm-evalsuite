"""Kleine JSON-API voor meldingen openbare ruimte (fictieve gemeente Voorbeeldstad).

Alleen standaardbibliotheek: http.server + sqlite3.
Start: python meldingen_api.py --poort 8000 --db meldingen.db
"""
import argparse
import json
import os
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CATEGORIEEN = {"afval", "verlichting", "groen", "wegdek", "overlast"}
STATUSSEN = {"nieuw", "in_behandeling", "afgehandeld", "afgewezen"}
OVERGANGEN = {("nieuw", "in_behandeling"), ("nieuw", "afgewezen"),
              ("in_behandeling", "afgehandeld"), ("in_behandeling", "afgewezen")}
VELDEN = ("id", "categorie", "omschrijving", "locatie", "status")


class Opslag:
    def __init__(self, pad):
        self.slot = threading.Lock()
        self.db = sqlite3.connect(pad, check_same_thread=False)
        with self.slot, self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS meldingen ("
                            "id INTEGER PRIMARY KEY AUTOINCREMENT, categorie TEXT NOT NULL, "
                            "omschrijving TEXT NOT NULL, locatie TEXT, status TEXT NOT NULL)")

    def _rij(self, rij):
        return dict(zip(VELDEN, rij)) if rij else None

    def nieuw(self, categorie, omschrijving, locatie):
        with self.slot, self.db:
            cur = self.db.execute("INSERT INTO meldingen (categorie, omschrijving, locatie, status) "
                                  "VALUES (?, ?, ?, 'nieuw')", (categorie, omschrijving, locatie))
            return self.een(cur.lastrowid, slot=False)

    def een(self, ident, slot=True):
        sql = "SELECT id, categorie, omschrijving, locatie, status FROM meldingen WHERE id = ?"
        if not slot:
            return self._rij(self.db.execute(sql, (ident,)).fetchone())
        with self.slot:
            return self._rij(self.db.execute(sql, (ident,)).fetchone())

    def lijst(self, status=None):
        sql = "SELECT id, categorie, omschrijving, locatie, status FROM meldingen"
        args = ()
        if status is not None:
            sql, args = sql + " WHERE status = ?", (status,)
        with self.slot:
            return [self._rij(r) for r in self.db.execute(sql + " ORDER BY id", args).fetchall()]

    def zet_status(self, ident, status):
        with self.slot, self.db:
            self.db.execute("UPDATE meldingen SET status = ? WHERE id = ?", (status, ident))
            return self.een(ident, slot=False)


def maak_handler(opslag):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _stuur(self, code, data):
            ruw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(ruw)))
            self.end_headers()
            self.wfile.write(ruw)

        def _fout(self, code, tekst):
            self._stuur(code, {"fout": tekst})

        def _lees_object(self):
            lengte = int(self.headers.get("Content-Length") or 0)
            ruw = self.rfile.read(lengte) if lengte else b""
            try:
                data = json.loads(ruw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None
            return data if isinstance(data, dict) else None

        def _melding_id(self, pad):
            delen = pad.strip("/").split("/")
            if len(delen) == 2 and delen[0] == "meldingen" and delen[1].isdigit() and delen[1].isascii():
                return int(delen[1])
            return None

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path.rstrip("/") == "/meldingen":
                status = parse_qs(url.query).get("status")
                if status is not None:
                    if status[0] not in STATUSSEN:
                        return self._fout(400, "onbekende status")
                    return self._stuur(200, opslag.lijst(status[0]))
                return self._stuur(200, opslag.lijst())
            if url.path.startswith("/meldingen/"):
                ident = self._melding_id(url.path)
                melding = opslag.een(ident) if ident is not None else None
                if melding is None:
                    return self._fout(404, "melding niet gevonden")
                return self._stuur(200, melding)
            return self._fout(404, "onbekend pad")

        def do_POST(self):
            if urlsplit(self.path).path.rstrip("/") != "/meldingen":
                return self._fout(404, "onbekend pad")
            data = self._lees_object()
            if data is None:
                return self._fout(400, "verwacht een JSON-object")
            if data.get("categorie") not in CATEGORIEEN:
                return self._fout(400, "onbekende categorie")
            omschrijving = data.get("omschrijving")
            if not isinstance(omschrijving, str) or not omschrijving.strip():
                return self._fout(400, "omschrijving is verplicht")
            locatie = data.get("locatie")
            if locatie is not None and not isinstance(locatie, str):
                return self._fout(400, "locatie moet tekst of null zijn")
            self._stuur(201, opslag.nieuw(data["categorie"], omschrijving, locatie))

        def do_PATCH(self):
            url = urlsplit(self.path)
            if not url.path.startswith("/meldingen/"):
                return self._fout(404, "onbekend pad")
            ident = self._melding_id(url.path)
            melding = opslag.een(ident) if ident is not None else None
            if melding is None:
                return self._fout(404, "melding niet gevonden")
            data = self._lees_object()
            if data is None or data.get("status") not in STATUSSEN:
                return self._fout(400, "onbekende of ontbrekende status")
            if (melding["status"], data["status"]) not in OVERGANGEN:
                return self._fout(409, f"overgang {melding['status']} -> {data['status']} is niet toegestaan")
            self._stuur(200, opslag.zet_status(ident, data["status"]))

    return Handler


def main():
    p = argparse.ArgumentParser(description="JSON-API voor meldingen openbare ruimte")
    p.add_argument("--poort", type=int, default=int(os.environ.get("MELDINGEN_POORT", "8000")))
    p.add_argument("--db", default=os.environ.get("MELDINGEN_DB", "meldingen.db"))
    args = p.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.poort), maak_handler(Opslag(args.db)))
    server.daemon_threads = True
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
