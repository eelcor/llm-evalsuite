# Overboekingen in zaalreserveringen vinden

Schrijf een functie `overboekingen(reserveringen, capaciteit)` die de periodes vindt waarin in een zaal meer mensen verwacht worden dan er passen.

- `reserveringen` is een lijst tuples `(start, eind, aantal)` met gehele getallen: tijden in seconden en `aantal` personen (≥ 0). Een reservering loopt van `start` tot (niet tot en met) `eind`. Een reservering met `start == eind` telt niet mee; bij `start > eind` gooi je een `ValueError`.
- De bezetting op een moment is de som van `aantal` over alle reserveringen die op dat moment lopen. Een moment is overboekt als de bezetting groter is dan `capaciteit` (een geheel getal ≥ 0).
- Geef een gesorteerde lijst tuples `(start, eind, piek)`: de grootst mogelijke aaneengesloten overboekte periodes, met `piek` de hoogste bezetting binnen die periode. Overboekte stukken die op elkaar aansluiten, vormen samen één periode.
- Tijden kunnen groot zijn (seconden sinds 1970) en er kunnen tienduizenden reserveringen zijn.

Voorbeelden:

>>> overboekingen([(0, 60, 10), (30, 90, 15), (60, 120, 10)], 20)
[(30, 90, 25)]
>>> overboekingen([(0, 60, 15), (60, 120, 15)], 20)
[]
>>> overboekingen([(0, 100, 30), (20, 40, 5)], 20)
[(0, 100, 35)]
