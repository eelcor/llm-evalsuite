import csv
import io


def _centen(bedrag):
    b = bedrag.strip().replace(".", "")
    if not b:
        return 0
    euro, _, cent = b.partition(",")
    cent = (cent + "00")[:2]
    return int(euro or "0") * 100 + int(cent)


def groepeer_meldingen(tekst):
    """Per wijk het aantal meldingen en het totaalbedrag in centen."""
    lezer = csv.reader(io.StringIO(tekst, newline=""), delimiter=";", quotechar='"')
    kop = None
    uit = {}
    for rij in lezer:
        if not rij or all(not veld.strip() for veld in rij):
            continue
        if kop is None:
            kop = [k.strip().lower() for k in rij]
            i_wijk, i_bedrag = kop.index("wijk"), kop.index("bedrag")
            continue
        wijk = rij[i_wijk].strip() if i_wijk < len(rij) else ""
        bedrag = rij[i_bedrag] if i_bedrag < len(rij) else ""
        groep = uit.setdefault(wijk, {"aantal": 0, "totaal_centen": 0})
        groep["aantal"] += 1
        groep["totaal_centen"] += _centen(bedrag)
    return uit
