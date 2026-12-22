# Eenvoudige tokenizer

Schrijf een functie `tokeniseer(tekst)` die een Nederlandse tekst opdeelt in tokens, bijvoorbeeld als voorbereiding op een zoekfunctie.

Regels:
- Een woord-token is een reeks letters en cijfers (alles waarvoor `str.isalnum()` waar is, dus ook letters met accenten). Binnen zo'n reeks mag ook
  - een koppelteken `-` of een apostrof `'` staan, als er direct links en rechts een letter of cijfer staat (`e-mail`, `auto's`);
  - een komma `,` of een punt `.` staan, als er direct links en rechts een cijfer staat (`12,50`, `1.000.000`).
- Elk ander teken dat geen witruimte is, is een token van één teken (leestekens, haakjes, de underscore `_`, emoji, enzovoort).
- Witruimte scheidt tokens en is zelf geen token.
- Alle tokens zijn in kleine letters.

Voorbeelden:

>>> tokeniseer("De auto's staan bij de e-mail-balie.")
['de', "auto's", 'staan', 'bij', 'de', 'e-mail-balie', '.']
>>> tokeniseer("Prijs: 1.250,50 euro (incl. btw)!")
['prijs', ':', '1.250,50', 'euro', '(', 'incl', '.', 'btw', ')', '!']
