def vind_overlap(afspraken):
    # Plausibele fout: na sorteren alleen opeenvolgende afspraken vergelijken. Een lange afspraak
    # die meerdere latere afspraken overlapt, wordt dan gemist.
    per = {}
    for a in afspraken:
        per.setdefault(a["medewerker"], []).append(a)
    paren = []
    for lijst in per.values():
        lijst.sort(key=lambda a: a["start"])
        for x, y in zip(lijst, lijst[1:]):
            if y["start"] < x["eind"]:
                paren.append(tuple(sorted((x["id"], y["id"]))))
    return sorted(paren)
