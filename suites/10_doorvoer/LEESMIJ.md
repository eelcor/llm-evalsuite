# 10 doorvoer (snelheid en capaciteit)

**Vraag die deze suite beantwoordt:** hoe snel is het endpoint voor één gebruiker, hoeveel tokens
per seconde levert het als veel gebruikers tegelijk werken, en hoe gedraagt het zich onder druk?

## Wat er gemeten wordt

| onderdeel | wat | uitkomst |
|---|---|---|
| opwarmen | een paar verzoeken die worden weggegooid | eerste en laatste TTFT (ter info) |
| decode | gelijktijdigheid 1, 8 en 32, 18 gevarieerde prompts (`data/prompts.json`), vaste `max_tokens` 400, temperature 0.7, streaming | totale doorvoer (tok/s), decode-snelheid per verzoek, TTFT p50/p95, aandeel dat 400 tokens haalde, CV over runs |
| prefill | lange unieke prompts van 8k en 32k tokens, `max_tokens` 1 | prefill tok/s = prompt_tokens / TTFT |
| verdringing | (optie) decode-stromen lopen terwijl een lange prefill start | decode-tempo tijdens de prefill gedeeld door het tempo ervoor (1 = geen last) |
| KV-gebruik | (informatief) `/metrics` tijdens het hoogste niveau | piek KV-cachegebruik en wachtende verzoeken, of "onbekend" |
| stress | (optie) fasen 1, 2, 4, 8, 16 gelijktijdig met afbreekcriteria | waar en waarom afgebroken |

Met `--snel`: niveaus 1 en 4, prefill 2k, 2 runs. In de samenvatting staan tijden voor één gebruiker
als `..._alleen_c1` en onder last als `..._onder_last_c8` / `..._c32`: dat zijn verschillende vragen.

## Belangrijk voor wie meet

1. **Draai alleen en op een rustig moment.** Ander verkeer op de server vertekent alles. De suite neemt
   een exclusief slot, maar dat beschermt alleen tegen andere runs uit deze map, niet tegen collega's,
   andere applicaties of geplande taken op dezelfde server.
2. **Opwarmen.** Het eerste verzoek na een herstart is vaak veel trager (caches, voorbereiding van de
   rekenkernels). Dat meet je niet mee: de suite gooit de eerste verzoeken weg.
3. **Vaste `max_tokens`.** Uitslagen met verschillende `max_tokens` zijn onderling niet vergelijkbaar.
   Korte uitvoer bij c1 meet vooral de opstarttijd (TTFT), niet de decode-snelheid.
4. **Gevarieerde prompts.** Eén herhaalde prompt bij temperature 0 flatteert speculatieve decodering
   sterk: het model voorspelt dan steeds dezelfde tekst. Daarom 18 verschillende prompts en temperature 0.7.
5. **Meerdere runs en CV.** Elk niveau draait minstens 3 keer (`--runs N` voor meer). De variatiecoëfficiënt
   (CV) laat zien hoe stabiel de meting is; boven ongeveer 0,1 is het verschil tussen twee armen pas
   betekenisvol als het groot is.
6. **`ignore_eos`.** Met `--optie ignore_eos=true` stopt het model pas bij `max_tokens`; dan zijn alle
   verzoeken even lang. Niet elke server kent die parameter: bij HTTP 400 gaat de suite zonder verder
   en meldt dat. Zonder `ignore_eos` zegt `max_tokens_gehaald` hoeveel verzoeken eerder stopten.
7. **Prefill-dekking.** Een prefill-meting telt alleen als `usage.prompt_tokens` minstens 95% van het doel
   is. Kapt de server de prompt af, dan staat er "ongeldig (dekking)".
8. **Verdringing: tel tokens, kijk niet naar de mediaan.** Valt decode tijdens een lange prefill even stil,
   dan verandert de mediaan van de tijd tussen tokens nauwelijks, maar het aantal tokens in dat venster wel.
   De suite telt daarom tokens in het venster en toont ook het langste gat. Gebruik hier bij voorkeur
   `ignore_eos=true`, zodat de stromen het hele venster blijven lopen.
9. **Meetfouten tellen niet als snelheid.** Mislukte verzoeken staan apart; hun tokens tellen niet mee.

## Een stresstest veilig houden op een productieserver

- Standaard staat de stresstest **uit** (`--optie stress=true` om hem aan te zetten).
- Houd de bovengrens laag: standaard 16 gelijktijdig. Hoger kan alleen met een expliciete
  `--optie stress_max=N`, en dat staat dan in de opmerkingen.
- Afbreekcriteria: foutpercentage boven 5% (`stress_foutgrens`), p95-latency boven 120 s (`stress_p95_s`),
  of een serverfout (HTTP 5xx of verbroken verbinding). De suite stopt dan direct, meldt bij welke
  gelijktijdigheid en waarom, en controleert of de server daarna nog reageert.
- Kies een korte fase (`stress_fase_s`, standaard 60 s) en draai buiten kantoortijd, met iemand van
  beheer op de hoogte en de monitoring open.

## Opties

| optie | standaard | betekenis |
|---|---|---|
| `niveaus` | `[1,8,32]` | gelijktijdigheidsniveaus |
| `max_gelijktijdig` | 32 | hoogste toegestane niveau (wordt gelogd); `--max-parallel` geldt hier niet |
| `max_tokens` | 400 | vast tokenbudget per verzoek |
| `ignore_eos` | false | stuurt `ignore_eos` mee |
| `opwarmen` | 3 | aantal weggegooide verzoeken |
| `golven` | 2 | verzoeken per run = gelijktijdigheid x golven (minimaal 4) |
| `prefill_lengtes` | `[8000,32000]` | doellengtes in tokens |
| `verdringing`, `verdringing_stromen` | false, 4 | decode tijdens prefill meten |
| `metrics_kv`, `metrics_wachtend` | (bekende namen) | eigen metrieknamen voor `/metrics` |
| `stress`, `stress_max`, `stress_fase_s` | false, 16, 60 | stresstest |
| `onderdelen` | alle | bijv. `["decode","prefill"]` |

## Voorbeeld

```
python3 run.py run doorvoer --arm model-a --snel
python3 run.py run doorvoer --arm model-a --runs 3 --optie ignore_eos=true --optie verdringing=true
```

Voorbeelduitslagen (schijnserver, geen echt model) staan in `voorbeelden/10_doorvoer/`.
