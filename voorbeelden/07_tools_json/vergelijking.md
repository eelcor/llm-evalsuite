# Vergelijking: tools-json

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

| maat | voorbeeldmodel-a | voorbeeldmodel-b | Δ (B−A) | p (Fisher) |
|---|---|---|---|---|
| geslaagd_totaal | 13/14 (93%, 95%-bi 68–99%) | 10/14 (71%, 95%-bi 45–88%) | -21 pp | 0.3259 |
| json_object_met_tools | 3/4 (75%, 95%-bi 30–95%) | 3/4 (75%, 95%-bi 30–95%) | +0 pp | 1.0 |
| json_object_onterechte_toolaanroep | 1/4 (25%, 95%-bi 5–70%) | 0/4 (0%, 95%-bi 0–49%) | -25 pp | 1.0 |
| toolaanroepen | 4/4 (100%, 95%-bi 51–100%) | 2/4 (50%, 95%-bi 15–85%) | -50 pp | 0.4286 |
| toolaanroepen_stream | 3/4 (75%, 95%-bi 30–95%) | 2/4 (50%, 95%-bi 15–85%) | -25 pp | 1.0 |
| json_schema | 6/6 (100%, 95%-bi 61–100%) | 5/6 (83%, 95%-bi 44–97%) | -17 pp | 1.0 |
| stuurtekens_in_json | 0 | 0 | +0 |  |
| stream_afwijkingen | 2/4 (50%, 95%-bi 15–85%) | 0/4 (0%, 95%-bi 0–49%) | -50 pp | 0.4286 |
| stream_afwijkingen_parameter_zonder_type | 2 | 0 | -2 |  |
| server_open_object_gesloten | ja | nee |  |  |
| server_strict_false_genegeerd | ja | nee |  |  |

Meetfouten (totaal): voorbeeldmodel-a 0, voorbeeldmodel-b 0

