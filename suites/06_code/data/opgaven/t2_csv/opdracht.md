# Meldingen uit een CSV-export groeperen

Schrijf een functie `groepeer_meldingen(tekst)` die een CSV-export (als één string) inleest en per wijk het aantal meldingen en het totaalbedrag teruggeeft.

Het bestand:
- Het scheidingsteken is de puntkomma `;`. Velden kunnen tussen dubbele aanhalingstekens staan; daarbinnen kunnen puntkomma's, regeleinden en verdubbelde aanhalingstekens (`""` betekent `"`) voorkomen.
- De eerste regel is de kop. Daarin staan in elk geval de kolommen `wijk` en `bedrag` (hoofdletters en witruimte rond de kolomnaam maken niet uit). De volgorde van de kolommen ligt niet vast en er kunnen andere kolommen zijn.
- Het bedrag staat in Nederlandse notatie: een komma voor de centen en eventueel punten als scheiding van duizendtallen, bijv. `1.234,50`, `12,5` of `40`. Een leeg bedrag telt als 0.
- Witruimte rond de wijknaam en rond het bedrag wordt genegeerd. Lege regels worden overgeslagen. Regeleinden kunnen `\n` of `\r\n` zijn.

Geef een dict terug: wijknaam → `{"aantal": int, "totaal_centen": int}`.

Voorbeeld:

>>> tekst = 'nummer;wijk;bedrag\n1;Oosterhaven;12,50\n2;"De Weiden";"1.000"\n3;Oosterhaven;7,5\n'
>>> groepeer_meldingen(tekst)
{'Oosterhaven': {'aantal': 2, 'totaal_centen': 2000}, 'De Weiden': {'aantal': 1, 'totaal_centen': 100000}}
