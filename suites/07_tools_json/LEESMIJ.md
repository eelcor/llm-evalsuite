# 07 tools-json — toolaanroepen en gestructureerde uitvoer

**Voor wie:** beleid en IT die een taalmodel willen koppelen aan formulieren, zaaksystemen of
andere software. Zo'n koppeling werkt alleen als het model betrouwbaar de juiste functie (tool)
aanroept met geldige argumenten, of netjes JSON teruggeeft dat aan een afgesproken schema voldoet.

**Belangrijk:** deze suite toetst deels de **server** (de toolparser en de grammatica-engine die
JSON afdwingt), niet alleen het model. Hetzelfde model kan achter een andere server anders scoren.

## Wat er gemeten wordt

| onderdeel | wat | goed is |
|---|---|---|
| a) tools + json_object | 10 vragen waarvan het antwoord in de prompt staat; tools staan aan (`tool_choice: auto`) en `response_format` is `json_object` | direct geldig JSON met de juiste waarden, **geen** toolaanroep |
| b) toolaanroepen | 8 opdrachten met zes verzonnen tools (afspraak, melding, adres, rapport, bestelling, herinnering), elk zonder en met streaming, temperature 0 | juiste tool, argumenten geldige JSON, geldig volgens het toolschema, verwachte waarden |
| c) json_schema | 6 schema's (enum, genest object, lijst met minimum aantal, gesloten object, typelijst/anyOf, open object) | geldig volgens het schema, juiste waarden, geen stuurtekens of speciale tokens in strings |

De parameters in b) zijn bewust gevarieerd: integer, boolean, enum, een lijst van objecten, een
genest object, en parameters met `anyOf` of `oneOf` **zonder type op het hoogste niveau**.
Het schema wordt gecontroleerd met een eigen kleine validator (alleen de gebruikte subset).

## De uitslag lezen

- `geslaagd_totaal` (bovenaan): a + b (zonder stream) + c samen. Dit is de modelmaat.
- `json_object_met_tools`, `toolaanroepen`, `json_schema`: slagingsaandeel per onderdeel.
- `json_object_onterechte_toolaanroep`: hoe vaak het model (of de server) een tool aanriep waar
  JSON gevraagd was. Leeg zonder toolaanroep is een meetfout; leeg mét toolaanroep is fout.
- `toolaanroepen_stream`: dezelfde opdrachten, gestreamd.
- `stream_afwijkingen`: in hoeveel paren het gestreamde antwoord (geparsed) verschilt van het
  niet-gestreamde. **Geen modelscore** maar een server/parser-signaal.
  `stream_afwijkingen_parameter_zonder_type` telt de afwijkingen waarbij zo'n parameter betrokken is.
- `server_open_object_gesloten` en `server_strict_false_genegeerd`: informatieve
  servereigenschappen (`ja`, `nee`, `onbepaald`, `wisselend`). Zie hieronder.
- `stuurtekens_in_json`: antwoorden met ruwe stuurtekens (U+0000 tot U+001F) of tokens als `<|...|>` in een string.
- Meetfouten (leeg, afgekapt, HTTP-fout) tellen niet als score maar staan apart.

In de items staat per antwoord welke fout het was (`onterechte_toolaanroep`, `geen_toolaanroep`,
`verkeerde_tool`, `ongeldige_json`, `codeblok`, `schema`, `waarde`, `stuurteken`).

## Model of server? Zo stel je het vast

1. **Stream wijkt af van niet-stream.** Sommige servers parsen toolargumenten van een parameter
   zonder type op het hoogste niveau (alleen `anyOf`/`oneOf`) in een stream anders, bijvoorbeeld als
   tekst in plaats van als getal of object. Dat ligt dan aan de server, niet aan het model.
2. **Objecten zonder `additionalProperties`.** Volgens JSON Schema mag zo'n object extra velden
   hebben. De suite vraagt in de prompt om één extra veld en vergelijkt drie varianten: schema met
   strict true, schema met strict false, en dezelfde vraag zonder schema (`json_object`). Valt het
   veld alleen onder het schema weg, dan sluit de grammatica-engine het object (`ja`). Gebeurt dat
   ook bij strict false, dan wordt strict false genegeerd. Gevolg in de praktijk: een schema dat
   strenger is dan de prompt laat het model stil velden weglaten, of het ontspoort.
3. **Vaststellen:** draai dezelfde test via een andere server of een andere toolparser met
   hetzelfde model. Verdwijnt het verschil, dan was het de server. Herhaal met `--runs 3`: een
   afwijking die steeds bij dezelfde parameter terugkomt, is geen toeval.

## Valkuilen

- Sommige servers weigeren `tools` samen met `response_format` (HTTP 400): dat is een meetfout, geen score.
- JSON in een codeblok (```) is hier fout: software die JSON verwacht kan er niets mee.
- Een denkend model kan zijn budget opmaken vóór de toolaanroep; houd `max_tokens` ruim.

## Draaien

```
python3 run.py zelftest 07                 # zonder netwerk: bewijst dat de suite meet wat hij zegt
python3 run.py run 07 --arm model-a        # tegen een echte arm uit config.lokaal.json
python3 run.py run 07 --arm model-a --snel --runs 3
```

Opties: `--optie max_tokens=8192` (standaard 8192), `--optie temperature=0` (standaard 0).
`--snel` gebruikt 4 vragen in a) en 4 opdrachten in b); c) blijft volledig.
Alle testdata is verzonnen (gemeente Voorbeeldstad) en staat in `data/`.
