# 11 reasoning — wat levert extra denken op, en wat kost het?

**Voor wie:** beleid en IT die moeten kiezen hoe "diep" een model mag nadenken. Veel modellen
hebben een denkstap vóór het antwoord, met een instelbare stand (uit, low, medium, high).
Meer denken kan juister zijn, maar kost altijd tijd en tokens (en dus capaciteit en energie).

## Wat er gemeten wordt

Zes taken met precies één juist antwoord, allemaal verzonnen (gemeente Voorbeeldstad):

| taak | soort | typische valkuil |
|---|---|---|
| logisch | logische puzzel (wie werkt waar) | één voorwaarde over het hoofd zien |
| rekenen | rekenvraagstuk in woorden | een uitzondering (woensdag, vrijdag) vergeten |
| rooster | roosterpuzzel met voorwaarden | een oplossing die niet aan alle voorwaarden voldoet |
| datum | termijn tellen over de jaarwisseling, met weekendregel | de weekendregel vergeten |
| regeling | fictieve subsidieregeling met voorwaarden en een maximum | het maximum vergeten |
| strikvraag | het intuïtieve antwoord is fout | het intuïtieve antwoord geven |

Elke taak draait bij elke denkstand. Het antwoord moet eindigen op `Eindantwoord: ...`. Dat wordt
ruim gelezen (markdown, euroteken, `1.500,-`, datums als `3 januari 2028`, `3-1-2028` of
`2028-01-03`); zonder die regel valt het terug op de laatste regel, en dat staat apart als
`formaat_gevolgd` in de items.

Per stand: juistheid, meetfouten (leeg antwoord na denken, afgekapt op `max_tokens`), denktokens,
totale tokens en tijd. Denktokens komen uit `usage.completion_tokens_details.reasoning_tokens`
als de server die meldt; anders is het een **schatting** (tekens denktekst / 4), en dat staat erbij
(`denktokens_bron`).

## De uitslag lezen

- `juistheid_<stand>` (bovenaan): aandeel juist, met 95%-interval. Meetfouten tellen niet mee.
- `meetfouten_<stand>`, `denktokens_mediaan_<stand>`, `latency_mediaan_s_<stand>`.
- `laagste_stand_gelijk_aan_beste`: de laagste stand die even vaak juist is als de beste stand.
- `krap_budget_leeg_demonstratie`: zie valkuilen. Geen score.
- Onder de samenvatting in het .md-rapport (en in de items van de JSON) staat per stand een tabel
  met elke taak: eindantwoord, juist, finish_reason, denktokens, tokens en tijd. Zo zie je wélke
  taak van extra denken profiteert.
- "niet ondersteund (HTTP 400)": de server of het chatsjabloon weigert die stand. Geen score, geen meetfout.

## Advies

1. **Denken kost tijd en tokens.** Kies de laagste stand die volstaat voor jullie taak.
2. **Vergelijk modellen bij dezelfde stand.** Een model op high tegen een ander op uit meet de stand, niet het model.
3. **Houd content en denktekst apart.** Beoordeel alleen het antwoord; de denktekst is geen antwoord
   (en kan in een andere taal staan).
4. Bij zes taken zegt een verschil van één taak weinig: herhaal met `--runs 3` en kijk naar de intervallen.

## Valkuilen

- **Krap budget + hoge denkstand = leeg antwoord.** Het model denkt tot `max_tokens` op is en
  komt niet aan het antwoord toe. De suite laat dit zien met een demonstratie (standaard: stand
  high, `max_tokens` 512). Gebruik ruim `max_tokens` (standaard 16000) om het model te meten in plaats van het budget.
- **Een stand instellen verschilt per server.** Sommige servers kennen `reasoning_effort`, andere
  een sjabloonoptie, weer andere negeren het stil. Komt er bij "uit" toch denktekst, dan meldt de
  suite dat. Sommige chatsjablonen weigeren bepaalde waarden met HTTP 400.
- **Zet geen denkinstelling in de arm-configuratie** (`extra`) voor deze suite: die kan de standen
  overschrijven. De suite waarschuwt als dat zo is.
- Latency is gemeten met de taken van één stand tegelijk (tot `--max-parallel`). Voor de tijd van
  één gebruiker: `--max-parallel 1`.

## Draaien

```
python3 run.py zelftest 11
python3 run.py run 11 --arm model-a --runs 3
python3 run.py run 11 --arm model-a --snel          # 3 taken in plaats van 6
```

Opties (standaard tussen haakjes):
- `instellingen` — `{naam: {extra body-parameters}}`, standaard
  `{"uit": {"chat_template_kwargs": {"enable_thinking": false}}, "low": {"reasoning_effort": "low"}, "medium": {"reasoning_effort": "medium"}, "high": {"reasoning_effort": "high"}}`.
  Voorbeeld: `--optie 'instellingen={"uit": {"reasoning_effort": "none"}, "hoog": {"reasoning_effort": "high"}}'`
- `max_tokens` (16000), `temperature` (0.6), `krap_budget` (512; 0 = geen demonstratie),
  `krap_stand` (high; valt terug op de hoogste ondersteunde stand).
