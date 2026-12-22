# Burgerservicenummer controleren met de elfproef

Schrijf een functie `is_geldig_bsn(tekst)` die controleert of een (fictief) burgerservicenummer de elfproef doorstaat. Geef `True` of `False` terug.

Regels:
- Spaties en punten in de tekst worden genegeerd (bijv. `"1234.56.782"` of `" 1234 56 782 "`). Elk ander teken maakt het nummer ongeldig.
- Daarna moeten er precies 9 cijfers (0-9) overblijven.
- Elfproef: vermenigvuldig de cijfers van links naar rechts met 9, 8, 7, 6, 5, 4, 3, 2 en **-1**, en tel de uitkomsten op. Het nummer is geldig als die som deelbaar is door 11.
- Het nummer 000000000 is ongeldig, ook al is de som 0.

Voorbeelden:

>>> is_geldig_bsn("123456782")
True
>>> is_geldig_bsn("1234.56.782")
True
>>> is_geldig_bsn("123456789")
False
>>> is_geldig_bsn("12345678")
False
