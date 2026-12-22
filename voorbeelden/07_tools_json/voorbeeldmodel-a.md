# tools-json — voorbeeldmodel-a (voorbeeldmodel-a)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.0, "max_tokens": 8192, "tool_choice": "auto", "runs": 1, "snel": true}`

## Samenvatting

| maat | waarde |
|---|---|
| geslaagd_totaal | 13/14 (93%, 95%-bi 68–99%) |
| json_object_met_tools | 3/4 (75%, 95%-bi 30–95%) |
| json_object_onterechte_toolaanroep | 1/4 (25%, 95%-bi 5–70%) |
| toolaanroepen | 4/4 (100%, 95%-bi 51–100%) |
| toolaanroepen_stream | 3/4 (75%, 95%-bi 30–95%) |
| json_schema | 6/6 (100%, 95%-bi 61–100%) |
| stuurtekens_in_json | 0 |
| stream_afwijkingen | 2/4 (50%, 95%-bi 15–85%) |
| stream_afwijkingen_parameter_zonder_type | 2 |
| server_open_object_gesloten | ja |
| server_strict_false_genegeerd | ja |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- geslaagd_totaal = json_object + toolaanroepen (zonder stream) + json_schema; stream en servereigenschappen tellen niet mee.
- stream_afwijkingen, stream_afwijkingen_parameter_zonder_type en de regels server_* zijn GEEN modelscore: ze zeggen iets over de server (toolparser, grammatica-engine). Stel dat vast door dezelfde test via een andere server of parser te draaien.
- Stream wijkt af van niet-stream bij: b_melding_raster: locatie (zonder type op het hoogste niveau); b_rapport_kwartaal: periode (zonder type op het hoogste niveau).
- De server liet een gevraagd extra veld weg onder json_schema terwijl het schema dat toestaat (geen additionalProperties): objecten worden als gesloten behandeld.
- Ook met strict:false werd het extra veld weggelaten: strict:false lijkt genegeerd.

