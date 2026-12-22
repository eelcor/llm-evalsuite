# Kleine JSON-API voor meldingen openbare ruimte

Schrijf één Python-bestand `meldingen_api.py` dat met alleen de standaardbibliotheek (`http.server` en `sqlite3`) een JSON-API levert voor meldingen over de openbare ruimte in de fictieve gemeente Voorbeeldstad.

Starten:
- `python meldingen_api.py --poort 8000 --db meldingen.db`. Zonder argumenten komen poort en databasepad uit de omgevingsvariabelen `MELDINGEN_POORT` en `MELDINGEN_DB` (standaard 8000 en `meldingen.db`).
- De server luistert op 127.0.0.1 en bewaart alles in de SQLite-database, zodat meldingen een herstart overleven.

Een melding ziet er in JSON zo uit:

    {"id": 1, "categorie": "verlichting", "omschrijving": "Lantaarnpaal brandt niet", "locatie": "Kanaalzone", "status": "nieuw"}

- `id` is een geheel getal dat de server toekent.
- `categorie` is een van: `afval`, `verlichting`, `groen`, `wegdek`, `overlast`.
- `omschrijving` is verplicht: een tekst die niet leeg is (alleen spaties telt als leeg).
- `locatie` is optioneel: een tekst of `null`.
- `status` is een van: `nieuw`, `in_behandeling`, `afgehandeld`, `afgewezen`. Een nieuwe melding heeft status `nieuw`.

Endpoints:
- `POST /meldingen` met een JSON-object → `201` met de nieuwe melding. Geen geldige JSON, geen JSON-object, een ongeldige categorie of een ontbrekende of lege omschrijving → `400`.
- `GET /meldingen` → `200` met een lijst van alle meldingen, oplopend op id. Met `?status=...` alleen de meldingen met die status; een onbekende status → `400`.
- `GET /meldingen/<id>` → `200` met de melding, of `404` als die niet bestaat (ook bij een id dat geen getal is).
- `PATCH /meldingen/<id>` met `{"status": "..."}` → `200` met de bijgewerkte melding. Een onbekende of ontbrekende status → `400`; de melding bestaat niet → `404`; de overgang is niet toegestaan → `409` (de status blijft dan ongewijzigd).
- Elk ander pad → `404`.

Toegestane statusovergangen (alle andere zijn niet toegestaan, ook van een status naar dezelfde status):
- `nieuw` → `in_behandeling`
- `nieuw` → `afgewezen`
- `in_behandeling` → `afgehandeld`
- `in_behandeling` → `afgewezen`

Elk antwoord is JSON met de header `Content-Type: application/json`. Een foutantwoord is een object met de sleutel `fout`, bijvoorbeeld `{"fout": "onbekende categorie"}`.

De toets start de server als apart proces (met de argumenten hierboven én met de omgevingsvariabelen gezet) en stuurt verzoeken met `urllib`.
