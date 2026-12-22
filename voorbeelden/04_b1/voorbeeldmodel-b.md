# b1 — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.3, "max_tokens": 8192, "runs": 1, "teksten": ["afval", "subsidie", "informatieavond", "parkeervergunning", "tegemoetkoming", "werkzaamheden"], "grenzen": {"max_gem_zinslengte": 12.0, "max_langste_zin": 20, "max_lijdend_aandeel": 0.1}, "lengte_band": [0.5, 1.5]}`

## Samenvatting

| maat | waarde |
|---|---|
| geslaagd | 2/6 (33%, 95%-bi 10–70%) |
| poort_geslaagd | 4/6 (67%, 95%-bi 30–90%) |
| gem_zinslengte_ok | 6/6 (100%, 95%-bi 61–100%) |
| langste_zin_ok | 5/6 (83%, 95%-bi 44–97%) |
| lijdende_vorm_ok | 5/6 (83%, 95%-bi 44–97%) |
| geen_ambtelijke_termen | 6/6 (100%, 95%-bi 61–100%) |
| alle_kernfeiten_behouden | 5/6 (83%, 95%-bi 44–97%) |
| kernfeiten_behouden | 74/75 (99%, 95%-bi 93–100%) |
| geen_verzonnen_getallen | 4/6 (67%, 95%-bi 30–90%) |
| lengte_binnen_band | 6/6 (100%, 95%-bi 61–100%) |
| lengteverhouding_gem | 0.998 |
| gem_zinslengte | 7.02 |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- De B1-poort is een heuristiek: de lijdende-vorm-herkenning mist gevallen. Een oordeel door mensen uit de doelgroep blijft de echte toets.
- Een datum telt als behouden bij dag + maand, in woorden of cijfers; lijstnummering telt niet als verzonnen getal.

