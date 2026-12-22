def ontdubbel(records):
    # Plausibele fout: de sleutel haalt geen accenten of leestekens weg, het huisnummer houdt
    # zijn spaties, en dubbele records vullen het eerste record niet aan.
    gezien, uit = set(), []
    for r in records:
        sleutel = (r["naam"].lower().strip(), r["postcode"].replace(" ", "").upper(), r["huisnummer"].lower())
        if sleutel not in gezien:
            gezien.add(sleutel)
            uit.append(dict(r))
    return uit
