# Dubbele afspraken in een rooster vinden

Schrijf een functie `vind_overlap(afspraken)` die per medewerker de afspraken vindt die elkaar overlappen.

- `afspraken` is een lijst dicts met de sleutels `id` (str), `medewerker` (str), `start` en `eind` (tekst `"JJJJ-MM-DD UU:MM"`; `eind` ligt na `start`).
- Twee afspraken overlappen als ze van dezelfde medewerker zijn en er een moment is dat in allebei valt. Afspraken die precies op elkaar aansluiten (het eind van de een is de start van de ander) overlappen niet.
- Geef een lijst tuples `(id_a, id_b)` terug met `id_a < id_b` (gewone stringvergelijking), gesorteerd. Elk overlappend paar komt precies één keer voor.
- De invoer is niet gesorteerd en kan duizenden afspraken bevatten.

Voorbeeld:

>>> rooster = [
...     {"id": "a1", "medewerker": "Thijs", "start": "2027-03-03 09:00", "eind": "2027-03-03 10:00"},
...     {"id": "a2", "medewerker": "Thijs", "start": "2027-03-03 09:30", "eind": "2027-03-03 11:00"},
...     {"id": "a3", "medewerker": "Thijs", "start": "2027-03-03 11:00", "eind": "2027-03-03 12:00"},
...     {"id": "b1", "medewerker": "Lotte", "start": "2027-03-03 09:15", "eind": "2027-03-03 09:45"},
... ]
>>> vind_overlap(rooster)
[('a1', 'a2')]
