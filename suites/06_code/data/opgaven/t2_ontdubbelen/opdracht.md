# Dubbele inschrijvingen samenvoegen

Schrijf een functie `ontdubbel(records)` die dubbele inschrijvingen uit een lijst haalt.

- Elk record is een dict met in elk geval de sleutels `naam`, `postcode` en `huisnummer` (strings). Andere sleutels kunnen voorkomen.
- Twee records zijn dubbel als hun sleutel gelijk is. De sleutel bestaat uit:
  - de naam in kleine letters, zonder accenten (é → e, ë → e), waarvan alleen de letters a-z overblijven (spaties, punten, koppeltekens en apostroffen vallen weg);
  - de postcode zonder witruimte, in hoofdletters;
  - het huisnummer zonder witruimte, in kleine letters (`"12 A"` en `"12a"` zijn gelijk).
- Houd van elke groep dubbelen het eerste record; de volgorde van de invoer blijft behouden. Vul in dat eerste record lege of ontbrekende velden aan met de waarde uit een later dubbel record (de eerste niet-lege waarde wint). Een waarde is leeg als die `None` is of een string die na `strip()` leeg is.
- Pas de invoer niet aan; geef nieuwe dicts terug.

Voorbeelden (alle gegevens zijn verzonnen):

>>> records = [
...     {"naam": "Zoë de Vries", "postcode": "1234 AB", "huisnummer": "12a", "telefoon": ""},
...     {"naam": "Thijs Hoekstra", "postcode": "1234 AB", "huisnummer": "14", "telefoon": "0600000001"},
...     {"naam": "zoe de vries", "postcode": "1234ab", "huisnummer": "12 A", "telefoon": "0600000002"},
... ]
>>> [r["naam"] for r in ontdubbel(records)]
['Zoë de Vries', 'Thijs Hoekstra']
>>> ontdubbel(records)[0]["telefoon"]
'0600000002'
