"""Leges omgevingsvergunning, onderdeel bouwen (fictieve legesverordening Voorbeeldstad 2027).

Artikel 2.3 van de verordening:
  1. De leges zijn een percentage van de bouwkosten, berekend per schijf (zoals bij een
     belastingtarief): elk deel van de bouwkosten valt in precies één schijf en wordt belast
     tegen het tarief van die schijf.
         schijf 1: tot en met EUR 10.000                    3,0%
         schijf 2: boven EUR 10.000 tot en met EUR 50.000    2,5%
         schijf 3: boven EUR 50.000 tot en met EUR 250.000   2,0%
         schijf 4: boven EUR 250.000                         1,5%
  2. De leges bedragen ten minste EUR 150 en ten hoogste EUR 25.000.
  3. Bij bouwkosten van EUR 0 zijn geen leges verschuldigd.
  4. Het bedrag wordt afgerond op hele centen; een halve cent wordt naar boven afgerond.

Alle bedragen in deze module zijn in hele centen.
"""

# (bovengrens van de schijf in centen, of None voor de laatste schijf; tarief in promille)
SCHIJVEN = [
    (1_000_000, 30),
    (5_000_000, 25),
    (25_000_000, 20),
    (None, 15),
]
MINIMUM = 15_000
MAXIMUM = 2_500_000


def afronden(teller, noemer):
    """Rondt teller / noemer af op een geheel getal."""
    return (2 * teller + noemer) // (2 * noemer)


def bereken_leges(bouwkosten):
    """Leges in centen voor bouwkosten in centen."""
    if bouwkosten < 0:
        raise ValueError("bouwkosten kunnen niet negatief zijn")
    if bouwkosten == 0:
        return 0
    teller = 0  # bedrag x promille
    ondergrens = 0
    for bovengrens, promille in SCHIJVEN:
        if bovengrens is None or bouwkosten <= bovengrens:
            teller += (bouwkosten - ondergrens) * promille
            break
        teller += (bovengrens - ondergrens) * promille
        ondergrens = bovengrens
    leges = afronden(teller, 1000)
    return min(max(leges, MINIMUM), MAXIMUM)


def formatteer(centen):
    """Bedrag in centen als '€ 1.234,56'."""
    euro, cent = divmod(centen, 100)
    return "€ " + f"{euro:,}".replace(",", ".") + f",{cent:02d}"


def leges_regel(bouwkosten):
    """Regel voor op de beschikking."""
    return "Leges bouwen: " + formatteer(bereken_leges(bouwkosten))
