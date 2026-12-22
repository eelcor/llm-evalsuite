# Bedrag in euro's netjes weergeven

Schrijf een functie `formatteer_bedrag(centen)` die een bedrag in hele centen (een `int`) weergeeft zoals in een Nederlandse brief.

Regels:
- Begin met het euroteken en een spatie: `€ `.
- Scheid duizendtallen met een punt en de centen met een komma. Er staan altijd twee cijfers achter de komma.
- Een negatief bedrag krijgt een minteken direct voor het getal, bijv. `€ -12,50`.
- Nul is `€ 0,00`.

Voorbeelden:

>>> formatteer_bedrag(123456)
'€ 1.234,56'
>>> formatteer_bedrag(5)
'€ 0,05'
>>> formatteer_bedrag(100000000)
'€ 1.000.000,00'
