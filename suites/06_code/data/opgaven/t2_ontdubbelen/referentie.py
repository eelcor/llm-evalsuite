import unicodedata


def _naam(tekst):
    t = unicodedata.normalize("NFKD", tekst or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return "".join(c for c in t if "a" <= c <= "z")


def _zonder_witruimte(tekst):
    return "".join((tekst or "").split())


def _leeg(waarde):
    return waarde is None or (isinstance(waarde, str) and not waarde.strip())


def ontdubbel(records):
    """Eerste record van elke groep dubbelen, aangevuld met latere niet-lege waarden."""
    uit, plek = [], {}
    for r in records:
        sleutel = (_naam(r.get("naam")), _zonder_witruimte(r.get("postcode")).upper(),
                   _zonder_witruimte(r.get("huisnummer")).lower())
        if sleutel not in plek:
            plek[sleutel] = len(uit)
            uit.append(dict(r))
            continue
        doel = uit[plek[sleutel]]
        for k, v in r.items():
            if _leeg(doel.get(k)) and not _leeg(v):
                doel[k] = v
    return uit
