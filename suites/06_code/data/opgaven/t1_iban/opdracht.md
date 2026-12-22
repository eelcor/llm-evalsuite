# IBAN controleren

Schrijf een functie `is_geldige_iban(tekst)` die `True` of `False` teruggeeft.

Regels:
- Spaties worden genegeerd en hoofd- of kleine letters maken niet uit. Elk ander teken dan een letter A-Z, een cijfer 0-9 of een spatie maakt de IBAN ongeldig.
- Vorm: twee letters (landcode), twee cijfers (controlegetal), daarna alleen letters en cijfers. De totale lengte (zonder spaties) is 15 tot en met 34 tekens.
- Voor landcode NL geldt bovendien: precies 18 tekens, met na het controlegetal 4 letters (bankcode) en 10 cijfers (rekeningnummer).
- Controle (mod-97): zet de eerste vier tekens achteraan, vervang elke letter door een getal (A=10, B=11, …, Z=35) en lees het geheel als één groot getal. De IBAN is geldig als dat getal modulo 97 gelijk is aan 1.

De rekeningnummers in de voorbeelden zijn verzonnen.

>>> is_geldige_iban("NL85 VBST 0123 4567 89")
True
>>> is_geldige_iban("nl85vbst0123456789")
True
>>> is_geldige_iban("NL86 VBST 0123 4567 89")
False
