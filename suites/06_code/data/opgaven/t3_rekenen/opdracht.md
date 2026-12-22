# Rekenexpressies uitrekenen zonder eval

Schrijf een functie `bereken(expressie)` die een rekenexpressie uitrekent en het resultaat exact teruggeeft als `fractions.Fraction`.

- Getallen zijn gehele getallen of decimale getallen met een punt (`2.5`).
- Operatoren: `+`, `-`, `*` en `/`, met de gewone voorrang (eerst `*` en `/`, dan `+` en `-`). Bij gelijke voorrang wordt van links naar rechts gerekend. Haakjes mogen genest worden.
- Een unaire min of plus mag voor een getal of haakje staan: `-3`, `-(2 + 1)`, `2 * -3`, `--4`.
- Witruimte mag overal tussen staan.
- Delen door nul: gooi een `ZeroDivisionError`.
- Een ongeldige expressie gooit een `ValueError`: een onbekend teken, een ontbrekend of overtollig haakje, twee getallen achter elkaar, een `*` of `/` zonder getal ervoor of erna, of een lege tekst.
- Gebruik geen `eval`, `exec` of `compile`.

Voorbeelden:

>>> bereken("2 + 3 * 4")
Fraction(14, 1)
>>> bereken("(2 + 3) * 4")
Fraction(20, 1)
>>> bereken("1/3 + 1/6")
Fraction(1, 2)
>>> bereken("2.5 * -2")
Fraction(-5, 1)
>>> bereken("(1 + 2")
Traceback (most recent call last):
    ...
ValueError: ...
