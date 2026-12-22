def groepeer_meldingen(tekst):
    # Plausibele fout: zelf splitsen op regels en puntkomma's. Dat breekt op puntkomma's en
    # regeleinden binnen aanhalingstekens.
    regels = [r for r in tekst.splitlines() if r.strip()]
    kop = [k.strip().lower() for k in regels[0].split(";")]
    i_wijk, i_bedrag = kop.index("wijk"), kop.index("bedrag")
    uit = {}
    for regel in regels[1:]:
        velden = [v.strip().strip('"') for v in regel.split(";")]
        wijk = velden[i_wijk]
        b = velden[i_bedrag].replace(".", "").replace(",", ".") or "0"
        g = uit.setdefault(wijk, {"aantal": 0, "totaal_centen": 0})
        g["aantal"] += 1
        g["totaal_centen"] += round(float(b) * 100)
    return uit
