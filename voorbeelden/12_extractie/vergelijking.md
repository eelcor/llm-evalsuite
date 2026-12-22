# Vergelijking: extractie

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

| maat | voorbeeldmodel-a | voorbeeldmodel-b | Δ (B−A) | p (Fisher) |
|---|---|---|---|---|
| f1_gemiddeld | 0.979 | 0.76 | -0.219 |  |
| geldige_json | 5/5 (100%, 95%-bi 57–100%) | 4/5 (80%, 95%-bi 38–96%) | -20 pp | 1.0 |
| entiteit_recall | 81/81 (100%, 95%-bi 96–100%) | 65/81 (80%, 95%-bi 70–88%) | -20 pp | 0.0 |
| entiteit_precisie | 81/83 (98%, 95%-bi 92–99%) | 65/66 (98%, 95%-bi 92–100%) | +1 pp | 1.0 |
| entiteit_precisie_mild | 81/82 (99%, 95%-bi 93–100%) | 65/66 (98%, 95%-bi 92–100%) | -0 pp | 1.0 |
| type_correct | 80/81 (99%, 95%-bi 93–100%) | 63/65 (97%, 95%-bi 90–99%) | -2 pp | 0.5855 |
| verzonnen_entiteiten | 0 | 1 | +1 |  |
| extra_entiteiten_in_bron | 1 | 0 | -1 |  |
| dubbele_entiteiten | 1 | 0 | -1 |  |
| relatie_recall | 68/72 (94%, 95%-bi 87–98%) | 55/72 (76%, 95%-bi 65–85%) | -18 pp | 0.0037 |
| relatie_precisie | 68/68 (100%, 95%-bi 95–100%) | 55/58 (95%, 95%-bi 86–98%) | -5 pp | 0.0948 |
| predicaat_buiten_lijst | 0 | 1 | +1 |  |
| f1_entiteiten_gem | 0.987 | 0.777 | -0.21 |  |
| f1_relaties_gem | 0.972 | 0.742 | -0.23 |  |
| ongeldige_json | 0 | 1 | +1 |  |
| schema_afwijkingen | 0 | 0 | +0 |  |

Meetfouten (totaal): voorbeeldmodel-a 0, voorbeeldmodel-b 0

