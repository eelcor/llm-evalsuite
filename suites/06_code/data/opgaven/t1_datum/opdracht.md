# Nederlandse datum inlezen

Schrijf een functie `parse_datum(tekst)` die een datum als `"3 maart 2027"` omzet naar een `datetime.date`.

Regels:
- Vorm: dag, maand en jaar, gescheiden door witruimte (één of meer spaties). Witruimte aan het begin en eind wordt genegeerd.
- De dag bestaat uit één of twee cijfers (een voorloopnul mag: `"03"`). Het jaar heeft precies vier cijfers.
- De maand is de volledige naam (januari … december) of een van deze afkortingen: jan, feb, mrt, apr, jun, jul, aug, sep, sept, okt, nov, dec. Een afkorting mag eindigen op een punt (`"okt."`). Hoofdletters maken niet uit.
- Er mag een weekdag voor staan (maandag … zondag, bijv. `"woensdag 3 maart 2027"`). Die wordt genegeerd en niet gecontroleerd.
- Bij een onbekende maand, een datum die niet bestaat (31 april) of een andere vorm: gooi een `ValueError`.

Voorbeelden:

>>> parse_datum("3 maart 2027")
datetime.date(2027, 3, 3)
>>> parse_datum("woensdag 17 Feb 2027")
datetime.date(2027, 2, 17)
>>> parse_datum("31 april 2027")
Traceback (most recent call last):
    ...
ValueError: ...
