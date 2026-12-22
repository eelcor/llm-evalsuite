import string

_TOEGESTAAN = set(string.ascii_uppercase + string.digits)


def is_geldige_iban(tekst):
    """Controleert vorm en mod-97 van een IBAN (spaties genegeerd)."""
    if not isinstance(tekst, str):
        return False
    s = tekst.replace(" ", "").upper()
    if not 15 <= len(s) <= 34 or any(c not in _TOEGESTAAN for c in s):
        return False
    if not (s[:2].isalpha() and s[2:4].isdigit()):
        return False
    if s[:2] == "NL":
        if len(s) != 18 or not s[4:8].isalpha() or not s[8:].isdigit():
            return False
    herschikt = s[4:] + s[:4]
    getal = "".join(str(int(c, 36)) for c in herschikt)
    return int(getal) % 97 == 1
