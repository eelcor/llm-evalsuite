def tel_werkdagen(start, eind, feestdagen):
    """Aantal werkdagen (ma-vr, geen feestdag) van start tot en met eind."""
    if start > eind:
        raise ValueError("start ligt na eind")
    dagen = (eind - start).days + 1
    weken, rest = divmod(dagen, 7)
    aantal = weken * 5
    for i in range(rest):
        if (start.weekday() + i) % 7 < 5:
            aantal += 1
    for f in set(feestdagen):
        if start <= f <= eind and f.weekday() < 5:
            aantal -= 1
    return aantal
