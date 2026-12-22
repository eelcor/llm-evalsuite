# Een suite schrijven

Elke suite is een map `suites/NN_naam/` met een `suite.py`. Kijk naar `00_rook/suite.py` als
uitgewerkt voorbeeld. Alleen de standaardbibliotheek van Python 3.10+; testdata staat in de map
van de suite (bijvoorbeeld `data/*.json`).

## Wat `suite.py` moet leveren

| naam | wat |
|---|---|
| `NAAM` | korte naam, bijv. `"nl-taal"` |
| `BESCHRIJVING` | één zin |
| `EXCLUSIEF` | `True` als de suite alleen moet draaien (lange context, doorvoer) |
| `VERSIE` | verhoog bij elke wijziging in data of scoring: uitslagen van verschillende versies zijn niet vergelijkbaar |
| `run(ctx)` | voert de suite uit en geeft `rapport.resultaat(...)` terug |
| `orakel(body)` | responder voor de schijnserver: het perfecte antwoord op elk verzoek |
| `foutief(body)` | responder met typische fouten die de suite moet vangen |
| `zelftest()` | lijst `(naam, ok, detail)`; draait de suite tegen orakel en foutief |

Optioneel:

| naam | wat |
|---|---|
| `blind_items(resultaat)` | `[{"id", "opdracht", "bron"?, "tekst"}]` voor de blinde paarvergelijking |
| `BLIND_CRITERIA` | lijst cijfercriteria voor de beoordelaar, bijv. `["juistheid", "taal"]` |
| `BLIND_INSTRUCTIE` | extra aanwijzing voor de beoordelaar |
| `voorbeeld_responders()` | `[("voorbeeldmodel-a", fn), ("voorbeeldmodel-b", fn)]` voor `run.py voorbeelden` |
| `VOORBEELD_OPTIES`, `VOORBEELD_SERVER`, `VOORBEELD_RUNS` | opties en schijnserver-instellingen voor de voorbeelden |
| `markdown_extra(resultaat)` | extra markdown (bijv. een tabel per instelling) onder de samenvatting in het .md-rapport |

## De context `ctx`

- `ctx.chat(messages, stream=False, **params)` geeft een `Antwoord` met `content`, `reasoning`,
  `tool_calls`, `finish_reason`, `usage`, `latency_s`, `ttft_s` en `fout`. Content en denktekst zijn
  altijd gescheiden; een `<think>`-blok in de content wordt eruit gehaald (`denk_in_content=True`).
- `ctx.parallel(fn, items)` voert verzoeken parallel uit (maximaal `ctx.max_parallel`).
- `ctx.runs` is het aantal herhalingen, `ctx.snel` vraagt om een kleine variant, en
  `ctx.optie(naam, standaard)` leest `--optie naam=waarde`.

## Afspraken

1. **Meetfout is geen score.** Gebruik `meetfout.meetfout(antwoord)` en tel apart met `meetfout.tel`.
2. **Tel aandelen als `stats.deel(k, n)`**, zodat een vergelijking er een interval en een exacte toets op kan zetten.
3. **Leg sampling vast in `instellingen`**, zodat zichtbaar is of twee armen gelijk zijn ingesteld.
4. **Deterministisch eerst.** Een oordeel van een taalmodel komt er alleen naast, via de blinde
   paarvergelijking, en heet altijd MODELOORDEEL.
5. **Orakel-zelftest.** Haalt het orakel de maximale score niet, of glipt een fout antwoord erdoor,
   dan is de toets fout. Voeg pas items toe als de zelftest groen is.
6. **Geen echte data.** Alles is verzonnen (zie `_gedeeld/voorbeeldstad.json`). Geen echte personen,
   geen bestaande documenten of foto's, en geen namen van interne systemen.
