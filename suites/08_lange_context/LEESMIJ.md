# 08 lange context (naald in een hooiberg)

**Vraag die deze suite beantwoordt:** kan het model een feit terugvinden dat ergens in een lange
tekst staat, en hoe hangt dat af van de lengte van de tekst en de plek van het feit?

## Wat er gebeurt

Elk verzoek bevat een lange tekst van zelfgeschreven alinea's over de fictieve gemeente Voorbeeldstad
(de *hooiberg*, `data/alineas.txt`). Ergens in die tekst staat een *naald*: een verzonnen feit dat
niet te raden is, zoals een codewoord voor een archiefkast (`data/naalden.json`). Daarna volgt een vraag.

Drie varianten:

| variant | wat het model moet doen |
|---|---|
| enkel | één feit ophalen |
| twee | twee feiten combineren; het antwoord moet beide bevatten (het eerste deel staat op de gekozen diepte, het tweede 35 procentpunt verderop of eerder) |
| afleider | eerder in de tekst (op 40% van de gekozen diepte) staat een bijna-gelijke foute variant; de juiste staat op de gekozen diepte als correctie |

Raster: lengtes 8k, 32k, 64k, 128k en 200k tokens (met `--snel`: 4k en 16k) maal dieptes 10%, 50% en
90% (hoe ver in de tekst de naald staat) maal de drie varianten. Lengtes die niet passen binnen de
contextgrens van de server (`max_model_len` uit `/v1/models`, of `--optie max_context=N`) worden
overgeslagen en als zodanig gemeld.

**Score:** exacte ophaling na normaliseren (hoofdletters, leestekens en accenten tellen niet).
Bij de afleider telt alleen het juiste antwoord zonder de vervallen variant. Een leeg of afgekapt
antwoord is een *meetfout* en telt niet mee in de score (wel apart gemeld).

## Lees de uitslag zo

- `geslaagd`: alle cellen samen; daaronder per lengte, per diepte en per variant.
- `langste_lengte_100pct`: de grootste lengte waarop alles goed ging.
- `afleider_gekozen`: hoe vaak het model de vervallen variant noemde.
- `dekking_binnen_10pct`: hoeveel prompts echt de bedoelde lengte hadden (zie kalibratie).
- `tijd_totaal_s` en tijd per verzoek: indicatief. Voor prefill-snelheid is suite 10 (doorvoer) bedoeld.

## Belangrijk voor wie meet

1. **Draai deze suite alleen.** Ander verkeer vertekent de tijden en lange prompts kunnen het geheugen
   van de server laten vollopen. De suite neemt daarom een exclusief slot; dat beschermt alleen tegen
   andere runs uit deze map, niet tegen collega's of andere tools op dezelfde server.
2. **Het kan lang duren.** Bij 128k en 200k tokens kan één verzoek minuten duren; het hele raster
   (45 verzoeken) soms uren. De suite logt vooraf het aantal verzoeken en na de eerste lengte een
   tijdsschatting. Begin met `--snel` of `--optie lengtes=[8000,32000]`.
3. **Schakel denken uit.** Standaard stuurt de suite `chat_template_kwargs.enable_thinking=false` mee
   (`--optie extra_zonder_denken=...` om dat aan te passen). Anders meet je de denkstap, en die eet het
   kleine antwoordbudget (200 tokens) op. Weigert de server die parameter (HTTP 400), dan herhaalt de
   suite zonder en staat dat in de opmerkingen.
4. **Naalden zijn fictief**, zodat het model ze niet uit zijn training kan kennen. Een goed antwoord
   bewijst dus dat het model de tekst echt gebruikt.
5. **"Het past" is iets anders dan "het model gebruikt het".** Dat de server een prompt van 128k tokens
   zonder fout accepteert, zegt niets over of het model het feit in het midden nog vindt. Juist de
   diepte 50% bij lange teksten laat vaak het verschil zien.
6. **Kalibratie.** Tokens zijn geen tekens. De suite stuurt eerst twee korte metingen (max_tokens 1)
   om tekens per token te schatten, bouwt dan de prompt en controleert achteraf `usage.prompt_tokens`.
   Wijkt een lengte meer dan 10% af, dan staat dat als *dekking* in de uitslag en wordt één keer
   bijgesteld. Geeft de server geen usage terug, dan is de dekking onbekend.
7. **Vergelijk eerlijk.** Gebruik bij twee modellen dezelfde suiteversie, dezelfde lengtes en dezelfde
   instellingen. De hooiberg is deterministisch (vaste seed); alleen de lengte in tekens verschilt per
   tokenizer.

## Opties

| optie | standaard | betekenis |
|---|---|---|
| `lengtes` | `[8000,32000,64000,128000,200000]` | doellengtes in tokens |
| `dieptes` | `[10,50,90]` | plek van de naald in procenten |
| `varianten` | `["enkel","twee","afleider"]` | welke varianten |
| `max_context` | (server) | eigen contextgrens; de kleinste van server en optie geldt |
| `max_tokens` | 200 | antwoordbudget |
| `extra_zonder_denken` | `{"chat_template_kwargs":{"enable_thinking":false}}` | extra parameters om denken uit te zetten; `{}` = niets meesturen |
| `timeout_s` | ruim, groeit met de lengte | time-out per verzoek |
| `seed` | 0 | andere keuze van naalden per cel |

`--runs` heeft hier geen effect: met temperature 0 levert herhalen weinig op.

## Voorbeeld

```
python3 run.py run lange-context --arm model-a --snel
python3 run.py run lange-context --arm model-a --optie lengtes=[8000,32000,64000]
```

Voorbeelduitslagen (schijnserver, geen echt model) staan in `voorbeelden/08_lange_context/`.
