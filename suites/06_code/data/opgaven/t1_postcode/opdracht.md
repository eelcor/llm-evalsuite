# Postcode normaliseren en controleren

Schrijf een functie `normaliseer_postcode(tekst)` die een Nederlandse postcode controleert en in de standaardvorm teruggeeft.

Regels:
- Een postcode bestaat uit vier cijfers (0-9) gevolgd door twee letters (A-Z). Het eerste cijfer is nooit 0.
- De lettercombinaties SA, SD en SS worden niet gebruikt en zijn dus ongeldig.
- Hoofd- of kleine letters maken niet uit. Witruimte aan het begin en eind wordt genegeerd. Tussen de cijfers en de letters mag witruimte staan (spaties, tabs), maar geen ander teken.
- Geldig: geef de postcode terug in de vorm `"1234 AB"` (cijfers, één spatie, hoofdletters).
- Ongeldig: geef `None` terug.

Voorbeelden:

>>> normaliseer_postcode("1234ab")
'1234 AB'
>>> normaliseer_postcode("  9876  zx ")
'9876 ZX'
>>> normaliseer_postcode("0123 AB") is None
True
>>> normaliseer_postcode("1234 A") is None
True
