from datetime import datetime


def _tijd(tekst):
    return datetime.strptime(tekst, "%Y-%m-%d %H:%M")


def vind_overlap(afspraken):
    """Gesorteerde lijst (id_a, id_b) van overlappende afspraken per medewerker."""
    per_medewerker = {}
    for a in afspraken:
        per_medewerker.setdefault(a["medewerker"], []).append((_tijd(a["start"]), _tijd(a["eind"]), a["id"]))
    paren = set()
    for lijst in per_medewerker.values():
        lijst.sort()
        actief = []  # (eind, id) van afspraken die nog lopen
        for start, eind, ident in lijst:
            actief = [(e, i) for e, i in actief if e > start]
            for _, ander in actief:
                paren.add((min(ident, ander), max(ident, ander)))
            actief.append((eind, ident))
    return sorted(paren)
