def overboekingen(reserveringen, capaciteit):
    """Maximale aaneengesloten periodes met bezetting > capaciteit, als (start, eind, piek)."""
    verschil = {}
    for start, eind, aantal in reserveringen:
        if start > eind:
            raise ValueError("start ligt na eind")
        if start == eind or aantal == 0:
            continue
        verschil[start] = verschil.get(start, 0) + aantal
        verschil[eind] = verschil.get(eind, 0) - aantal
    uit = []
    bezetting = 0
    open_start, piek = None, 0
    for t in sorted(verschil):
        bezetting += verschil[t]  # geldt vanaf t tot het volgende tijdstip
        if bezetting > capaciteit:
            if open_start is None:
                open_start, piek = t, bezetting
            else:
                piek = max(piek, bezetting)
        elif open_start is not None:
            uit.append((open_start, t, piek))
            open_start = None
    return uit
