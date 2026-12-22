# tools-json — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.0, "max_tokens": 8192, "tool_choice": "auto", "runs": 1, "snel": true}`

## Samenvatting

| maat | waarde |
|---|---|
| geslaagd_totaal | 10/14 (71%, 95%-bi 45–88%) |
| json_object_met_tools | 3/4 (75%, 95%-bi 30–95%) |
| json_object_onterechte_toolaanroep | 0/4 (0%, 95%-bi 0–49%) |
| toolaanroepen | 2/4 (50%, 95%-bi 15–85%) |
| toolaanroepen_stream | 2/4 (50%, 95%-bi 15–85%) |
| json_schema | 5/6 (83%, 95%-bi 44–97%) |
| stuurtekens_in_json | 0 |
| stream_afwijkingen | 0/4 (0%, 95%-bi 0–49%) |
| stream_afwijkingen_parameter_zonder_type | 0 |
| server_open_object_gesloten | nee |
| server_strict_false_genegeerd | nee |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- geslaagd_totaal = json_object + toolaanroepen (zonder stream) + json_schema; stream en servereigenschappen tellen niet mee.
- stream_afwijkingen, stream_afwijkingen_parameter_zonder_type en de regels server_* zijn GEEN modelscore: ze zeggen iets over de server (toolparser, grammatica-engine). Stel dat vast door dezelfde test via een andere server of parser te draaien.

