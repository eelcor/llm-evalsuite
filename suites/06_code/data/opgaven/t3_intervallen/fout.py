def overboekingen(reserveringen, capaciteit):
    # Plausibele fout: elk stuk tussen twee tijdstippen wordt apart teruggegeven; aansluitende
    # overboekte stukken worden niet samengevoegd.
    tijden = sorted({t for s, e, _ in reserveringen if s < e for t in (s, e)})
    uit = []
    for a, b in zip(tijden, tijden[1:]):
        bezetting = sum(n for s, e, n in reserveringen if s <= a < e)
        if bezetting > capaciteit:
            uit.append((a, b, bezetting))
    return uit
