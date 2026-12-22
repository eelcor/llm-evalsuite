GEWICHTEN = (9, 8, 7, 6, 5, 4, 3, 2, -1)


def is_geldig_bsn(tekst):
    """Elfproef op een burgerservicenummer (spaties en punten worden genegeerd)."""
    if not isinstance(tekst, str):
        return False
    schoon = tekst.replace(" ", "").replace(".", "")
    if len(schoon) != 9 or any(c not in "0123456789" for c in schoon):
        return False
    if schoon == "000000000":
        return False
    som = sum(int(c) * g for c, g in zip(schoon, GEWICHTEN))
    return som % 11 == 0
