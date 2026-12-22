# Werkdagen tellen

Schrijf een functie `tel_werkdagen(start, eind, feestdagen)` die het aantal werkdagen telt van `start` tot en met `eind` (beide een `datetime.date`). Zo kan een afdeling nagaan of een beslistermijn is verstreken.

- Werkdagen zijn maandag tot en met vrijdag, behalve de data in `feestdagen` (een lijst, tuple of set met `datetime.date`).
- Een feestdag in het weekend of buiten de periode telt niet extra mee. Een datum die dubbel in `feestdagen` staat, telt één keer.
- `start` en `eind` tellen allebei mee. Ligt `start` na `eind`, gooi dan een `ValueError`.
- De periode kan tientallen jaren beslaan.

Voorbeelden (1 maart 2027 is een maandag):

>>> from datetime import date
>>> tel_werkdagen(date(2027, 3, 1), date(2027, 3, 7), [])
5
>>> tel_werkdagen(date(2027, 3, 1), date(2027, 3, 7), [date(2027, 3, 3)])
4
