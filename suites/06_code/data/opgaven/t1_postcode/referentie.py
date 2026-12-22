import re

_PATROON = re.compile(r"([1-9][0-9]{3})\s*([A-Za-z]{2})")


def normaliseer_postcode(tekst):
    """Geeft de postcode als '1234 AB', of None als hij ongeldig is."""
    if not isinstance(tekst, str):
        return None
    m = _PATROON.fullmatch(tekst.strip())
    if not m:
        return None
    letters = m.group(2).upper()
    if letters in ("SA", "SD", "SS"):
        return None
    return f"{m.group(1)} {letters}"
