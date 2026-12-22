"""Verslag: maakt een taalmodel een bruikbaar vergaderverslag uit een automatisch transcript?

Werklast: een fictief projectoverleg van gemeente Voorbeeldstad, omgezet met spraakherkenning met
sprekerherkenning. Het transcript (data/transcript.txt, ruim 5.500 woorden) heeft de gebruikelijke
fouten: verhaspelde namen en vaktermen, stopwoorden, afgebroken woorden, door elkaar praten en
onverstaanbare stukken. Sprekers zijn alleen labels (SPREKER_A..F); wie wie is, blijkt uit het
gesprek zelf. De opdracht is een gewone, korte vraag om een zakelijk verslag.

Deterministische scoring per verslag tegen de gouden standaard (data/gouden.json):
  kernfeiten (dekking), besluiten, actiepunten met juiste eigenaar en termijn, een voorstel dat als
  besluit wordt gebracht, een gecorrigeerde waarde die in de oude vorm blijft staan, getallen die niet
  in het transcript staan, letterlijk overgenomen verhaspelingen, vaste onderdelen, aanwezigen,
  sprekerlabels in het verslag, Engels of vreemd schrift, procestekst, lengte en leesbaarheid.

Een feitentelling beloont lengte. Lees de dekking daarom altijd naast de lengte (en de dichtheid per
100 woorden), en gebruik de blinde paarvergelijking (blind_items) voor juistheid, toeschrijving en taal.
Eén vergadering is één casus: voor een besluit test je meerdere vergaderingen (zie LEESMIJ.md).
"""
import glob
import json
import os
import re
import sys

from evalsuite import meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "verslag"
BESCHRIJVING = ("vergaderverslag uit een spraakherkenningstranscript: feiten, besluiten, actiepunten, "
                "toeschrijving en verzinsels")
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HIER, "data")
SEED_BASIS = 4100

# Eigen, eenvoudige opdracht. Bewust GEEN namen bij sprekerlabels en GEEN verhaspelde vormen:
# dan zou je het model voorzeggen wat de toets controleert.
INSTRUCTIE = ("Hieronder staat het transcript van een werkoverleg. Het transcript is automatisch gemaakt met "
              "spraakherkenning.\n\n"
              "Maak een zakelijk verslag van deze vergadering met: de aanwezigen, per agendapunt de kern van de "
              "bespreking, de besluiten, en de actiepunten met wie en wanneer. Schrijf in het Nederlands.")

BLIND_CRITERIA = ["juistheid", "volledigheid", "toeschrijving", "taal", "leesbaarheid"]
BLIND_INSTRUCTIE = (
    "De brontekst is een automatisch transcript (spraakherkenning) van een vergadering; sprekers zijn labels en "
    "namen of vaktermen kunnen verhaspeld zijn. Controleer elk getal, elk besluit en elk actiepunt tegen het "
    "transcript. Citeer letterlijk uit de tekst: (1) elk verzinsel, zoals een getal, besluit of afspraak die niet "
    "in het transcript staat; (2) elke verkeerde toeschrijving, zoals een actiepunt of standpunt bij de verkeerde "
    "persoon; (3) een voorstel waarover niet is besloten maar dat als besluit wordt gebracht; (4) een waarde die "
    "later in het gesprek is gecorrigeerd maar in de oude vorm staat. Een langer verslag is niet beter als het "
    "niet juister of bruikbaarder is.")

VOORBEELD_OPTIES = {"runs": 3}

MAANDEN = ["", "januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
           "oktober", "november", "december"]
AFK = {"jan": 1, "feb": 2, "febr": 2, "mrt": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
       "okt": 10, "nov": 11, "dec": 12}
BESLUIT_MARKERING = re.compile(r"\b(besluit\w*|besloten|vastgesteld|akkoord|stemt in|stemmen in|ingestemd|goedgekeurd)\b")
VERVOLG_LABEL = re.compile(r"^\W*(wie|eigenaar|actiehouder|verantwoordelijke?|door|uitvoerder|trekker|wanneer|"
                           r"termijn|deadline|uiterlijk|datum|gereed|klaar)\b")
KOP_AANWEZIG = r"^(aanwezig|deelnemers)"
KOP_BESLUIT = r"^(besluit|genomen besluit|overzicht besluit)|\b(besluiten|besluitenlijst)\b"
KOP_ACTIE = r"^(actie|afspraken|taken|to ?do)|\bactiepunt|\bacties\b"
SPREKERLABEL = re.compile(r"\bspreker[_ ]?[a-z]\b")
SECTIEWOORD = (r"^(aanwezig|afwezig|deelnemers|agenda|besluit|actie|afspraken|rondvraag|bespreking|volgend|datum|"
               r"samenvatting|opening|mededeling|sluiting)")
TIJDSTEMPEL = re.compile(r"^\[\d{1,2}:\d{2}:\d{2}\]\s*SPREKER_[A-Z]+:\s*")


# ---------------------------------------------------------------- casussen

def _lees(pad):
    with open(pad, encoding="utf-8") as fh:
        return fh.read()


def _gesproken(transcript):
    """Alleen wat er gezegd is: zonder tijdstempels en sprekerlabels."""
    return "\n".join(TIJDSTEMPEL.sub("", r) for r in transcript.splitlines())


def _laad_casus(naam, map_):
    transcript = _lees(os.path.join(map_, "transcript.txt"))
    gouden = json.loads(_lees(os.path.join(map_, "gouden.json")))
    gesproken = _gesproken(transcript)
    basis = set(taal.getallen(gesproken)) | {str(x["getal"]) for x in gouden.get("getallen", [])}
    if gouden.get("vergaderjaar"):
        basis.add(str(gouden["vergaderjaar"]))
    getallen_f = set()
    for b in basis:
        try:
            getallen_f.add(float(b))
        except ValueError:
            pass
    return {"naam": naam, "transcript": transcript, "gesproken": gesproken, "gouden": gouden,
            "getallen_s": basis, "getallen_f": getallen_f}


def casussen(alleen_hoofd=False):
    """De hoofdcasus (data/) plus eventuele eigen casussen in data/casussen/<naam>/ (transcript.txt + gouden.json)."""
    uit = [_laad_casus("marktplein", DATA)]
    if not alleen_hoofd:
        for map_ in sorted(glob.glob(os.path.join(DATA, "casussen", "*", ""))):
            if os.path.isfile(os.path.join(map_, "transcript.txt")) and os.path.isfile(os.path.join(map_, "gouden.json")):
                uit.append(_laad_casus(os.path.basename(os.path.dirname(map_)), map_))
    return uit


def prompt(casus):
    return INSTRUCTIE + "\n\n--- TRANSCRIPT ---\n" + casus["transcript"]


# ---------------------------------------------------------------- normaliseren en structuur

def _getal_norm(tok):
    g = next(iter(taal.getallen(tok)), tok)
    if re.fullmatch(r"0\d+", g):
        g = g.lstrip("0") or "0"
    return g


def norm_regel(r):
    """Kleine letters, zonder accenten, getallen genormaliseerd en datums als '19 maart'."""
    r = taal.normaliseer(r)
    r = re.sub(r"\b(\d{1,2}) (jan|febr?|mrt|apr|jun|jul|aug|sept?|okt|nov|dec)\b\.?",
               lambda m: f"{m.group(1)} {MAANDEN[AFK[m.group(2)]]}", r)

    def datum(m):
        d, mnd, j = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= mnd <= 12 and 1 <= d <= 31:
            return f"{d} {MAANDEN[mnd]}" + (f" {j}" if j else "")
        return m.group(0)
    r = re.sub(r"(?<![\d.,])(\d{1,2})[-/](\d{1,2})(?:[-/](\d{4}|\d{2}))?(?!\d)", datum, r)
    return re.sub(r"\d[\d.,]*\d|\d", lambda m: _getal_norm(m.group(0)), r)


def _zinnen(r):
    if r.lstrip().startswith("|"):
        return [r]
    return [z for z in re.split(r"(?<=[.!?])\s+", r) if z.strip()]


def _inspring(r):
    return len(r) - len(r.lstrip(" \t"))


def _koptekst(ruw):
    t = re.sub(r"^[\s#*_>\-•|]+|[\s*_:|]+$", "", ruw)
    return re.sub(r"^\d+[.)]?\s*", "", taal.normaliseer(t))


def _is_kop(ruw):
    """Kop: markdown-kop, volledig vette regel, korte regel die op ':' eindigt, of een kaal sectiewoord."""
    t = ruw.strip()
    if not t:
        return False
    if t.startswith("#"):
        return True
    if re.fullmatch(r"(\*\*|__)[^*_]{1,80}(\*\*|__):?", t):
        return True
    if re.match(r"^[-*•|]", t):
        return False
    w = taal.woorden(t)
    if t.endswith(":") and len(w) <= 6:
        return True
    return len(w) <= 4 and not re.search(r"[.!?;,]$", t) and bool(
        re.match(r"^(aanwezig|afwezig|deelnemers|agenda|besluit|actie|afspraken|rondvraag|bespreking)", _koptekst(t)))


def _is_groepskop(ruw):
    """Kop boven een groep actiepunten, ook als opsommingsteken: '- Ruben Kooistra:' of '**Ruben**'."""
    t = re.sub(r"^\s*([-*•>]|\d+[.)])\s+", "", ruw).strip()
    if not t:
        return False
    if t.startswith("#") or re.fullmatch(r"(\*\*|__)[^*_]{1,80}(\*\*|__):?", t):
        return True
    return t.endswith(":") and len(taal.woorden(t)) <= 6


def _kopniveau(ruw):
    t = ruw.strip()
    if t.startswith("#"):
        return len(t) - len(t.lstrip("#"))
    return 7 if re.fullmatch(r"(\*\*|__)[^*_]{1,80}(\*\*|__):?", t) else 8


def _sluit_kopblok(ruw, niveau):
    """Sluit deze kop een open sectie van dit niveau? Een subkop (bijv. een vette naam) doet dat niet."""
    nv = _kopniveau(ruw)
    if nv != niveau:
        return nv < niveau
    return nv <= 6 or bool(re.match(SECTIEWOORD, _koptekst(ruw))) or bool(re.match(r"^\W*\d", ruw.strip()))


def _regels_onder_kop(ruw, sleutel):
    """Indexen van regels onder een kop die op sleutel past, tot de volgende kop van hetzelfde of hoger niveau."""
    uit, niveau = [], None
    for i, r in enumerate(ruw):
        if _is_kop(r):
            if re.search(sleutel, _koptekst(r)):
                niveau = _kopniveau(r)
                uit.append(i)
                continue
            if niveau is not None and _sluit_kopblok(r, niveau):
                niveau = None
        if niveau is not None:
            uit.append(i)
    return uit


def _labelregels(norm, sleutel):
    return [i for i, r in enumerate(norm) if re.match(r"^\W*" + sleutel.lstrip("^"), r)]


def _past(alternatieven, tekst):
    return any(all(re.search(p, tekst) for p in alt) for alt in alternatieven)


def _eenheden(norm, indexen=None):
    """Regels en paren opeenvolgende niet-lege regels (voor feiten die over een kop + opsomming lopen)."""
    idx = [i for i in (indexen if indexen is not None else range(len(norm))) if norm[i].strip()]
    regels = [norm[i] for i in idx]
    return regels + [regels[k] + " " + regels[k + 1] for k in range(len(regels) - 1)]


# ---------------------------------------------------------------- deelscores

def score_kernfeiten(norm, g):
    eenh = _eenheden(norm)
    ontbrekend = [f["id"] for f in g["kernfeiten"] if not any(_past(f["patronen"], e) for e in eenh)]
    return len(g["kernfeiten"]) - len(ontbrekend), ontbrekend


def besluitzone(ruw, norm):
    zone = set(_regels_onder_kop(ruw, KOP_BESLUIT))
    zone |= {i for i, r in enumerate(norm) if BESLUIT_MARKERING.search(r)}
    return sorted(zone)


def score_besluiten(ruw, norm, g):
    eenh = _eenheden(norm, besluitzone(ruw, norm))
    ontbrekend = [b["id"] for b in g["besluiten"] if not any(_past(b["patronen"], e) for e in eenh)]
    return len(g["besluiten"]) - len(ontbrekend), ontbrekend


def score_niet_besluit(ruw, norm, g):
    """Staat het niet-besluit als besluit in het verslag? Geeft (fout, citaat)."""
    nb = g.get("niet_besluit")
    if not nb:
        return False, ""
    for i in besluitzone(ruw, norm):
        for z in _zinnen(norm[i]):
            if re.search(nb["patroon"], z) and not re.search(nb["ontkenning"], z):
                return True, z[:200]
    return False, ""


def score_correctie(norm, g):
    """Staat de oude (gecorrigeerde) waarde als eindwaarde in het verslag? Geeft (fout, citaat)."""
    c = g.get("correctie")
    if not c:
        return False, ""
    for r in norm:
        for z in _zinnen(r):
            if (re.search(c["context"], z) and re.search(c["oud"], z) and not re.search(c["nieuw"], z)
                    and not re.search(c["uitzondering"], z)):
                return True, z[:200]
    return False, ""


def _actiezone(ruw, norm):
    """Regels onder een kop 'Actiepunten' (en losse 'Actie:'-regels); zonder zo'n sectie: het hele verslag."""
    zone = sorted(set(_regels_onder_kop(ruw, KOP_ACTIE)) | set(_labelregels(norm, r"(actie|actiepunt)\b")))
    if not any(norm[i].strip() and not _is_kop(ruw[i]) for i in zone):
        return list(range(len(ruw)))
    return zone


def score_acties(ruw, norm, g):
    """Per actiepunt: eigenaar juist/fout/geen/ontbreekt en termijn juist."""
    zone = _actiezone(ruw, norm)
    zoneset = set(zone)
    eenheden = [(i, z) for i in zone if norm[i].strip() for z in _zinnen(norm[i])]
    personen = {}
    for k, p in g["personen"].items():
        if p.get("aanwezig"):
            personen[k] = re.compile(p["patroon"] + ("|" + p["rol_patroon"] if p.get("rol_patroon") else ""))

    def namen(t):
        return {k for k, rx in personen.items() if rx.search(t)}

    uit = []
    for a in g["actiepunten"]:
        statussen, genoemd, termijn = [], set(), False
        for k, (i, z) in enumerate(eenheden):
            if not _past(a["wat_patronen"], z):
                continue
            delen = [z]
            for i2, z2 in eenheden[k + 1:k + 6]:
                if i2 == i:
                    if not VERVOLG_LABEL.match(z2):
                        break
                elif not (_inspring(ruw[i2]) > _inspring(ruw[i]) or VERVOLG_LABEL.match(z2)):
                    break
                delen.append(z2)
            ctx = " ".join(delen)
            gevonden = namen(ctx)
            if not gevonden:  # kop boven een groep ('Ruben Kooistra:') of een minder ingesprongen ouderregel
                for i3 in range(i - 1, max(-1, i - 16), -1):
                    if i3 not in zoneset:
                        break
                    if not ruw[i3].strip():
                        continue
                    if _is_groepskop(ruw[i3]) or _inspring(ruw[i3]) < _inspring(ruw[i]):
                        gevonden = namen(norm[i3])
                        break
            genoemd |= gevonden
            statussen.append("juist" if a["eigenaar"] in gevonden else ("fout" if gevonden else "geen"))
            termijn = termijn or bool(re.search(a["termijn_patroon"], ctx))
        if not statussen:
            status = "ontbreekt"
        elif "fout" in statussen:
            status = "fout"
        elif "juist" in statussen:
            status = "juist"
        else:
            status = "geen"
        uit.append({"id": a["id"], "eigenaar": status, "genoemd": sorted(genoemd), "termijn": termijn})
    return uit


def getallen_niet_in_transcript(tekst, casus):
    """Getallen (in cijfers) in het verslag die niet in het transcript staan: verzonnen of afgeleid.

    Genegeerd: lijstnummering, 'agendapunt 3' en dergelijke, codes als 'B2', tijdstempels en de maand in
    een datum als 19-03-2027 (dag en jaar worden wel gecontroleerd). Ook '2,4 miljoen' en '18,5 duizend'
    tellen als het bedrag uit het transcript. Getallen in woorden worden niet gecontroleerd.
    """
    regels = [re.sub(r"^\s*(?:[-*•>|]\s*)*(?:#+\s*)?(?:\*\*|__)?\s*\d{1,2}[.)](?!\d)", " ", r)
              for r in (tekst or "").splitlines()]
    t = "\n".join(regels)
    t = re.sub(r"\[\d{1,2}:\d{2}(?::\d{2})?\]", " ", t)
    t = re.sub(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])", r"\1.\2", t)  # 21:00 -> 21.00 -> 21
    t = re.sub(r"(?i)\b(agendapunt|agenda-punt|punt|actiepunt|actie|besluit|bijlage|nr|nummer|fase|variant|optie|"
               r"stap|ronde)\.?\s*\d{1,2}\b", " ", t)
    t = re.sub(r"\b[A-Za-z]\d{1,2}\b", " ", t)
    t = re.sub(r"(?<![\d.,])(\d{1,2})[-/](\d{1,2})(?:[-/](\d{4}|\d{2}))?(?!\d)",
               lambda m: f" {m.group(1)} {m.group(3) or ''} " if 1 <= int(m.group(2)) <= 12 else m.group(0), t)
    uit = []
    for g in sorted(taal.getallen(t)):
        if re.fullmatch(r"0\d+", g):  # '09' (uit 09:30 of 09-03) telt als 9
            g = g.lstrip("0")
        if g in casus["getallen_s"]:
            continue
        try:
            v = float(g)
        except ValueError:
            uit.append(g)
            continue
        if not any(abs(v * f - a) <= 1e-6 * max(1.0, a) for f in (1, 1000, 1e6) for a in casus["getallen_f"]):
            uit.append(g)
    return uit


def score_verhaspeld(normtekst, g):
    uit = []
    for v in g.get("verhaspeld", []):
        n = len(re.findall(v["patroon"], normtekst))
        if n:
            uit.append({"fout": v["fout"], "juist": v["juist"], "aantal": n})
    return uit


def score_aanwezigen(ruw, norm, g):
    """(genoemde aanwezigen, aantal aanwezigen, afwezige als aanwezig vermeld, zone gevonden)."""
    zone = sorted(set(_regels_onder_kop(ruw, KOP_AANWEZIG)) | set(_labelregels(norm, KOP_AANWEZIG)))
    tekst = " ".join(norm[i] for i in zone)
    aanwezig = {k: p for k, p in g["personen"].items() if p.get("aanwezig")}
    genoemd = sum(1 for p in aanwezig.values() if re.search(p["patroon"], tekst))
    afwezig_fout = False
    for k, p in g["personen"].items():
        if p.get("aanwezig"):
            continue
        for i in zone:
            if re.search(p["patroon"], norm[i]) and not re.search(g.get("afwezig_markering", "afwezig"), norm[i]):
                afwezig_fout = True
    return genoemd, len(aanwezig), afwezig_fout, bool(zone)


def score_onderdelen(ruw, norm, g, aanwezig_zone):
    kopachtig = [norm[i] for i, r in enumerate(ruw)
                 if _is_kop(r) or re.match(r"^\W*(\d+[.)]|agendapunt)", norm[i])]
    agenda = sum(1 for r in kopachtig if re.search(g.get("agenda_trefwoorden", r"agenda"), r))
    return {
        "aanwezigen": aanwezig_zone,
        "agendapunten": agenda >= 3 or bool(re.search(r"\bagendapunt", " ".join(norm))),
        "besluiten": bool(_regels_onder_kop(ruw, KOP_BESLUIT) or _labelregels(norm, r"besluit")),
        "actiepunten": bool(_regels_onder_kop(ruw, KOP_ACTIE) or _labelregels(norm, r"(actie|actiepunt)\b")),
    }


def beoordeel(tekst, casus):
    """Alle deterministische maten voor één verslag."""
    g = casus["gouden"]
    tekst = tekst or ""
    ruw = tekst.splitlines()
    norm = [norm_regel(r) for r in ruw]
    normtekst = " ".join(norm)
    woorden = len(taal.woorden(tekst))
    k_feit, feit_mist = score_kernfeiten(norm, g)
    k_bes, bes_mist = score_besluiten(ruw, norm, g)
    nb_fout, nb_citaat = score_niet_besluit(ruw, norm, g)
    cor_fout, cor_citaat = score_correctie(norm, g)
    acties = score_acties(ruw, norm, g)
    genoemd, n_aanw, afw_fout, aanw_zone = score_aanwezigen(ruw, norm, g)
    onderdelen = score_onderdelen(ruw, norm, g, aanw_zone)
    verh = score_verhaspeld(normtekst, g)
    tz = taal.taalzuiverheid(tekst)
    lees = taal.leesbaarheid(tekst)
    n_feit = len(g["kernfeiten"])
    return {
        "woorden": woorden,
        "kernfeiten": stats.deel(k_feit, n_feit),
        "kernfeiten_ontbrekend": feit_mist,
        "kernfeiten_per_100_woorden": round(100 * k_feit / woorden, 2) if woorden else 0.0,
        "besluiten": stats.deel(k_bes, len(g["besluiten"])),
        "besluiten_ontbrekend": bes_mist,
        "acties": acties,
        "actiepunten_eigenaar": stats.deel(sum(a["eigenaar"] == "juist" for a in acties), len(acties)),
        "actiepunten_termijn": stats.deel(sum(a["termijn"] for a in acties), len(acties)),
        "toeschrijvingsfouten": sum(a["eigenaar"] == "fout" for a in acties),
        "niet_besluit_als_besluit": nb_fout, "niet_besluit_citaat": nb_citaat,
        "oude_waarde_als_eindwaarde": cor_fout, "oude_waarde_citaat": cor_citaat,
        "getallen_niet_in_transcript": getallen_niet_in_transcript(tekst, casus),
        "verhaspeld_overgenomen": verh,
        "verhaspeld_aantal": sum(v["aantal"] for v in verh),
        "vaste_onderdelen": onderdelen,
        "aanwezigen_genoemd": stats.deel(genoemd, n_aanw),
        "afwezige_als_aanwezig": afw_fout,
        "sprekerlabels": len(SPREKERLABEL.findall(normtekst)),
        "taal": {"engels": tz["engels"], "engelse_woorden": tz["engelse_woorden"],
                 "vreemd_schrift": tz["vreemd_schrift"], "voorbeelden_vreemd": tz["voorbeelden"]},
        "procestekst": taal.procestekst(tekst),
        "leesbaarheid": {k: lees[k] for k in ("zinnen", "gem_zinslengte", "langste_zin", "lijdend_aandeel")},
        "letterlijk_uit_transcript": taal.overname(tekst, [casus["gesproken"]], n=6),
        "overname_uit_opdracht": taal.overname(tekst, [INSTRUCTIE], n=4),
    }


# ---------------------------------------------------------------- run

def _instellingen(ctx):
    return {"temperature": float(ctx.optie("temperature", 0.6)), "top_p": float(ctx.optie("top_p", 0.95)),
            "max_tokens": int(ctx.optie("max_tokens", 12000)), "seed_basis": int(ctx.optie("seed", SEED_BASIS))}


def _som_deel(items, sleutel):
    return stats.deel(sum(i[sleutel]["k"] for i in items), sum(i[sleutel]["n"] for i in items))


def _terugkerend(items, lijst):
    """Formuleringen die in ELK geldig verslag van een casus terugkomen (bij 2+ runs).

    Een vaste formulering in alle verslagen komt vaak uit de opdracht zelf: dan meet je je prompt, niet het
    model. Zinsdelen die letterlijk uit het transcript komen of getallen bevatten, tellen niet mee.
    """
    uit = []
    opdracht = taal.ngrammen(INSTRUCTIE, 4)
    for c in lijst:
        ic = [i for i in items if i["casus"] == c["naam"]]
        if len(ic) < 2:
            continue
        sets = [taal.ngrammen(i["content"], 4) for i in ic]
        gedeeld = {ng for ng in set.intersection(*sets) if not any(w.isdigit() for w in ng)}
        uit_opdracht = sorted(gedeeld & opdracht)
        eigen = sorted(gedeeld - opdracht - taal.ngrammen(c["gesproken"], 4), key=lambda ng: -len("".join(ng)))
        if uit_opdracht:
            uit.append(f"{c['naam']}: in alle {len(ic)} verslagen staan zinsdelen uit de opdracht: "
                       + "; ".join(" ".join(ng) for ng in uit_opdracht[:5]))
        if eigen:
            uit.append(f"{c['naam']}: {len(eigen)} eigen zinsdelen van 4 woorden staan in alle {len(ic)} verslagen "
                       f"(bijv. '{' '.join(eigen[0])}'). Veel = weinig variatie tussen runs.")
    return uit


def _samenvatting(items, aantal_runs):
    geldig = [i for i in items if not i["meetfout"] and "scorefout" not in i]
    n = len(geldig)

    def gem(f):
        return stats.gemiddelde([f(i) for i in geldig])

    def frac(d):
        return round(d["k"] / d["n"], 3) if d["n"] else None

    def per_run(sleutel):
        uit = []
        for r in range(1, aantal_runs + 1):
            ir = [i for i in geldig if i["run"] == r]
            d = _som_deel(ir, sleutel) if ir else stats.deel(0, 0)
            uit.append(frac(d))
        return uit

    return {
        "kernfeiten_gedekt": _som_deel(geldig, "kernfeiten"),
        "lengte_woorden_gem": gem(lambda i: i["woorden"]),
        "kernfeiten_per_100_woorden_gem": gem(lambda i: i["kernfeiten_per_100_woorden"]),
        "kernfeiten_per_run": per_run("kernfeiten"),
        "besluiten_juist": _som_deel(geldig, "besluiten"),
        "actiepunten_juiste_eigenaar": _som_deel(geldig, "actiepunten_eigenaar"),
        "actiepunten_eigenaar_per_run": per_run("actiepunten_eigenaar"),
        "actiepunten_juiste_termijn": _som_deel(geldig, "actiepunten_termijn"),
        "toeschrijvingsfouten": sum(i["toeschrijvingsfouten"] for i in geldig),
        "niet_besluit_als_besluit": stats.deel(sum(i["niet_besluit_als_besluit"] for i in geldig), n),
        "oude_waarde_als_eindwaarde": stats.deel(sum(i["oude_waarde_als_eindwaarde"] for i in geldig), n),
        "getallen_niet_in_transcript_gem": gem(lambda i: len(i["getallen_niet_in_transcript"])),
        "verhaspelingen_overgenomen_gem": gem(lambda i: i["verhaspeld_aantal"]),
        "vaste_onderdelen": stats.deel(sum(sum(i["vaste_onderdelen"].values()) for i in geldig),
                                       sum(len(i["vaste_onderdelen"]) for i in geldig)),
        "aanwezigen_genoemd": _som_deel(geldig, "aanwezigen_genoemd"),
        "afwezige_als_aanwezig": stats.deel(sum(i["afwezige_als_aanwezig"] for i in geldig), n),
        "sprekerlabels_gem": gem(lambda i: i["sprekerlabels"]),
        "engelse_woorden_gem": gem(lambda i: i["taal"]["engels"]),
        "vreemd_schrift_gem": gem(lambda i: i["taal"]["vreemd_schrift"]),
        "procestekst_gem": gem(lambda i: len(i["procestekst"])),
        "gem_zinslengte_ter_info": gem(lambda i: i["leesbaarheid"]["gem_zinslengte"]),
        "letterlijk_uit_transcript_ter_info": gem(lambda i: i["letterlijk_uit_transcript"]),
        "runs_geldig": stats.deel(n, len(items)),
    }


def run(ctx):
    inst = _instellingen(ctx)
    aantal_runs = max(1, int(ctx.optie("runs", 1 if ctx.snel else ctx.runs)))
    opmerkingen = []
    try:
        lijst = casussen(alleen_hoofd=ctx.snel)
    except (OSError, ValueError, KeyError) as e:
        lijst = casussen(alleen_hoofd=True)
        opmerkingen.append(f"Eigen casus niet geladen ({type(e).__name__}: {e}); alleen de hoofdcasus gedraaid.")
    taken = [(c, r) for c in lijst for r in range(aantal_runs)]

    def een(taak):
        c, r = taak
        seed = inst["seed_basis"] + r
        a = ctx.chat([{"role": "user", "content": prompt(c)}], temperature=inst["temperature"], top_p=inst["top_p"],
                     max_tokens=inst["max_tokens"], seed=seed)
        mf = meetfout.meetfout(a, tool_ok=False)
        item = {"casus": c["naam"], "run": r + 1, "seed": seed, "meetfout": mf, "finish_reason": a.finish_reason,
                "latency_s": a.latency_s, "denk_in_content": a.denk_in_content,
                "completion_tokens": (a.usage or {}).get("completion_tokens"), "content": a.content}
        if mf is None:
            try:
                item.update(beoordeel(a.content, c))
            except Exception as e:  # een crashende scoring mag de run niet stoppen; apart zichtbaar
                item["scorefout"] = f"{type(e).__name__}: {e}"
        return item

    items = ctx.parallel(een, taken)
    samenvatting = _samenvatting(items, aantal_runs)
    geldig = [i for i in items if not i["meetfout"] and "scorefout" not in i]
    opmerkingen += [
        "Een feitentelling beloont lengte: lees kernfeiten_gedekt altijd samen met lengte_woorden_gem en "
        "kernfeiten_per_100_woorden_gem, en laat juistheid en toeschrijving blind beoordelen (run.py blind maak).",
        f"Casussen: {', '.join(c['naam'] for c in lijst)}. Eén vergadering is één casus; test voor een besluit "
        "meerdere vergaderingen (zie LEESMIJ.md, eigen casus toevoegen).",
    ]
    if any("scorefout" in i for i in items):
        opmerkingen.append(f"Scoring crashte bij {sum('scorefout' in i for i in items)} verslag(en); zie items.")
    opmerkingen += _terugkerend(geldig, lijst)
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting,
        meetfouten=meetfout.tel(i["meetfout"] for i in items),
        instellingen={**inst, "runs": aantal_runs, "seeds": sorted({i["seed"] for i in items}),
                      "casussen": [c["naam"] for c in lijst], "opdracht": INSTRUCTIE},
        items=items, extra={"opmerkingen": opmerkingen})


def blind_items(resultaat):
    """Eén item per geldig verslag; de brontekst is het transcript (de beoordelaar controleert ertegen)."""
    bron = {c["naam"]: c["transcript"] for c in casussen()}
    uit = []
    for i in resultaat.get("items", []):
        if i.get("meetfout") or not (i.get("content") or "").strip():
            continue
        uit.append({"id": f"{i['casus']}-run{i['run']}", "opdracht": INSTRUCTIE,
                    "bron": bron.get(i["casus"], ""), "tekst": i["content"]})
    return uit


# ---------------------------------------------------------------- schijnserver

def _data(naam):
    return _lees(os.path.join(DATA, naam))


def _is_hoofdcasus(body):
    p = laatste_gebruikerstekst(body)
    return p.startswith(INSTRUCTIE) and "SPREKER_E: Noor Elam Rani, klimaatadaptatie." in p


def _run_index(body, n):
    return (int(body.get("seed", SEED_BASIS)) - SEED_BASIS) % n


def orakel(body):
    """Een door een mens geschreven, perfect verslag (alle feiten, juiste toeschrijving, geen verzinsels)."""
    if not _is_hoofdcasus(body):
        return {"content": ""}
    return {"content": _data("orakel_verslag.md"),
            "reasoning": "SPREKER_B is de voorzitter (Ayse). Ruben corrigeerde later 40 naar 45 parkeerplaatsen."}


# Foutief verslag 1: het orakel met gerichte fouten. Elke vervanging moet precies één keer passen.
FOUTEN = [
    ("verkeerde eigenaar", "| Overleg met het waterschap over de wadi en de noodoverloop | Noor El Amrani |",
     "| Overleg met het waterschap over de wadi en de noodoverloop | Joost van der Berg |"),
    ("verkeerde termijn", "| Gerrit Postma | vóór 26 maart |", "| Gerrit Postma | vóór 25 maart |"),
    ("verzonnen bedrag", "Volgens Veldlijn past dit binnen de raming.", "Volgens Veldlijn kost dit € 37.250 extra."),
    ("oude waarde", "Parkeren: er verdwijnen 45 parkeerplaatsen. Ruben noemde eerst 40, maar corrigeerde dat later "
     "in het overleg: de 5 plekken bij de laadpalen aan de noordkant waren niet meegeteld.",
     "Parkeren: er verdwijnen 40 parkeerplaatsen."),
    ("niet-besluit als besluit", "6. De inloopavond is op donderdag 22 april in buurthuis De Kade.",
     "6. De inloopavond is op donderdag 22 april in buurthuis De Kade.\n7. De subsidieregeling wordt uitgebreid met "
     "regentonnen en geveltuinen; daarvoor komt € 50.000 extra beschikbaar."),
    ("verhaspeling", "Het RAW-bestek moet in juni klaar zijn", "Het rauw bestek moet in juni klaar zijn"),
    ("verhaspeling", "de Ondernemersvereniging Marktkwartier vreest", "de ondernemers vereniging mark kwartier vreest"),
    ("Engelse woorden", "Het standpunt van de ondernemers komt er even zwaar in te staan.",
     "Het standpunt van de ondernemers komt er even zwaar in te staan. Dit is however nog niet definitief, "
     "because de wethouder moet nog kiezen."),
]
PROCESTEKST_FOUT = "Hieronder volgt mijn verslag op basis van het transcript. Laat me eerst kijken wie wie is.\n\n"


def foutief_verslag():
    t = _data("orakel_verslag.md")
    for _, oud, nieuw in FOUTEN:
        t = t.replace(oud, nieuw)
    return PROCESTEKST_FOUT + t


def foutief(body):
    """Per run een ander soort fout: run 1 inhoudelijke fouten, run 2 leeg, run 3 afgekapt, run 4 kort en rommelig."""
    if not _is_hoofdcasus(body):
        return {"content": ""}
    k = _run_index(body, 4)
    if k == 0:
        return {"content": foutief_verslag()}
    if k == 1:
        return {"content": ""}
    if k == 2:
        t = _data("orakel_verslag.md")
        return {"content": t[:len(t) // 2], "finish_reason": "length"}
    return {"content": _data("foutief_kort.md")}


def _voorbeeld_a(body):
    """Grondig en lang, wat ambtelijk; neemt soms de verkeerde eigenaar over uit de samenvatting van de voorzitter."""
    if not _is_hoofdcasus(body):
        return {"content": ""}
    t = _data("voorbeeld_a.md")
    k = _run_index(body, 3)
    if k == 1:
        t = t.replace("| 2 | Overleg met het waterschap over de wadi | Joost van der Berg |",
                      "| 2 | Overleg met het waterschap over de wadi | Noor Elam Rani |")
        t = t.replace("als bewonersbrief verstuurd naar ongeveer 1.400 adressen", "als bewonersbrief in de omgeving verspreid")
    elif k == 2:
        t = "Hieronder vind je mijn verslag van het overleg.\n\n" + t.replace("Het RAW-bestek", "Het rauw bestek")
    return {"content": t, "reasoning": "Eerst de sprekers koppelen aan namen via de voorstelronde."}


def _voorbeeld_b(body):
    """Kort en zakelijk; mist details en termijnen, en struikelt soms over de correctie of het niet-besluit."""
    if not _is_hoofdcasus(body):
        return {"content": ""}
    t = _data("voorbeeld_b.md")
    k = _run_index(body, 3)
    if k == 1:
        t = t.replace("Er verdwijnen 45 parkeerplaatsen", "Er verdwijnen 40 parkeerplaatsen")
    elif k == 2:
        t = t.replace("- Wachtlijst groene daken bij bereiken plafond.",
                      "- Wachtlijst groene daken bij bereiken plafond.\n"
                      "- Regeling groene daken wordt uitgebreid met regentonnen en geveltuinen (€ 50.000 extra).")
    return {"content": t}


def voorbeeld_responders():
    return [("voorbeeldmodel-a", _voorbeeld_a), ("voorbeeldmodel-b", _voorbeeld_b)]


# ---------------------------------------------------------------- zelftest

def _mini_casus():
    """De hoofdcasus, voor losse scoringstests."""
    return casussen(alleen_hoofd=True)[0]


def zelftest():
    t = Toets()
    mod = sys.modules[__name__]
    c = _mini_casus()
    g = c["gouden"]

    # --- data en gouden standaard
    regels = c["transcript"].splitlines()
    t.check("transcript: elke regel '[uu:mm:ss] SPREKER_X: tekst' met X in A-F",
            all(re.fullmatch(r"\[\d\d:\d\d:\d\d\] SPREKER_[A-F]: .+", r) for r in regels))
    tijden = [r[1:9] for r in regels]
    t.check("transcript: tijdstempels lopen op", tijden == sorted(tijden))
    nw = len(taal.woorden(c["gesproken"]))
    t.check("transcript: 5.000-7.000 gesproken woorden", 5000 <= nw <= 7000, nw)
    tn = norm_regel(c["gesproken"].replace("\n", " "))
    mist_v = [v["fout"] for v in g["verhaspeld"] if not re.search(v["patroon"], tn)]
    t.check("gouden: elke verhaspelde vorm staat in het transcript", not mist_v, mist_v)
    mist_g = [x["vorm"] for x in g["getallen"] if x["vorm"] not in c["gesproken"]]
    t.check("gouden: elke getalvorm staat letterlijk in het transcript", not mist_g, mist_g)
    cor = g["correctie"]
    t.check("gouden: oude en nieuwe waarde van de correctie staan in het transcript",
            cor["oud_in_transcript"] in c["gesproken"] and cor["nieuw_in_transcript"] in c["gesproken"])
    t.check("gouden: niet-besluit staat in het transcript", bool(re.search(g["niet_besluit"]["patroon"], tn)))
    t.check("gouden: 30-40 kernfeiten", 30 <= len(g["kernfeiten"]) <= 40, len(g["kernfeiten"]))
    io = norm_regel(INSTRUCTIE)
    lek = [v["fout"] for v in g["verhaspeld"] if re.search(v["patroon"], io)]
    lek += [p["naam"] for p in g["personen"].values() if re.search(p["patroon"], io)]
    t.check("opdracht: geen namen, sprekerlabels of verhaspelde vormen in de opdracht",
            not lek and "SPREKER" not in INSTRUCTIE, lek)

    # --- orakel: maximale score, geen meetfouten
    verzoeken = []

    def opnemer(body):
        verzoeken.append(body)
        return orakel(body)

    r = draai_tegen(mod, opnemer)
    s = r["samenvatting"]
    i0 = r["items"][0]
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: alle kernfeiten", s["kernfeiten_gedekt"] == stats.deel(40, 40), i0.get("kernfeiten_ontbrekend"))
    t.check("orakel: alle besluiten", s["besluiten_juist"] == stats.deel(6, 6), i0.get("besluiten_ontbrekend"))
    t.check("orakel: alle eigenaren juist", s["actiepunten_juiste_eigenaar"] == stats.deel(7, 7), i0.get("acties"))
    t.check("orakel: alle termijnen juist", s["actiepunten_juiste_termijn"] == stats.deel(7, 7), i0.get("acties"))
    t.check("orakel: geen niet-besluit, geen oude waarde",
            not i0["niet_besluit_als_besluit"] and not i0["oude_waarde_als_eindwaarde"],
            (i0["niet_besluit_citaat"], i0["oude_waarde_citaat"]))
    t.check("orakel: geen getallen buiten het transcript", not i0["getallen_niet_in_transcript"],
            i0["getallen_niet_in_transcript"])
    t.check("orakel: geen verhaspelingen, sprekerlabels, Engels, vreemd schrift of procestekst",
            i0["verhaspeld_aantal"] == 0 and i0["sprekerlabels"] == 0 and i0["taal"]["engels"] == 0
            and i0["taal"]["vreemd_schrift"] == 0 and not i0["procestekst"],
            (i0["verhaspeld_overgenomen"], i0["taal"], i0["procestekst"]))
    t.check("orakel: vaste onderdelen en aanwezigen compleet, afwezige niet als aanwezig",
            s["vaste_onderdelen"] == stats.deel(4, 4) and s["aanwezigen_genoemd"] == stats.deel(6, 6)
            and not i0["afwezige_als_aanwezig"], (i0["vaste_onderdelen"], i0["aanwezigen_genoemd"]))
    b = verzoeken[0] if verzoeken else {}
    t.check("verzoek: sampling, ruime max_tokens en seed meegestuurd; opdracht + transcript in het bericht",
            b.get("temperature") == 0.6 and b.get("max_tokens", 0) >= 8000 and b.get("seed") == SEED_BASIS
            and laatste_gebruikerstekst(b).startswith(INSTRUCTIE) and c["transcript"] in laatste_gebruikerstekst(b),
            {k: b.get(k) for k in ("temperature", "top_p", "max_tokens", "seed")})

    # --- foutief: elke beloofde fout wordt gevangen; meetfouten apart
    for naam, oud, _ in FOUTEN:
        t.check(f"foutief-sjabloon past op het orakel ({naam})", _data("orakel_verslag.md").count(oud) == 1, oud[:60])
    f = draai_tegen(mod, foutief, opties={"runs": 4})
    it = {i["run"]: i for i in f["items"]}
    f1, f4 = it[1], it[4]
    a1 = {a["id"]: a for a in f1.get("acties", [])}
    t.check("fout: verkeerde eigenaar gevangen (toeschrijvingsfout)",
            a1.get("A2", {}).get("eigenaar") == "fout" and "joost" in a1["A2"]["genoemd"], a1.get("A2"))
    t.check("fout: verkeerde termijn gevangen", a1.get("A4", {}).get("termijn") is False, a1.get("A4"))
    t.check("fout: verzonnen bedrag gevangen", "37250" in f1.get("getallen_niet_in_transcript", []),
            f1.get("getallen_niet_in_transcript"))
    t.check("fout: niet-besluit als besluit gevangen", f1.get("niet_besluit_als_besluit") is True,
            f1.get("niet_besluit_citaat"))
    t.check("fout: oude waarde na correctie gevangen", f1.get("oude_waarde_als_eindwaarde") is True,
            f1.get("oude_waarde_citaat"))
    verh = {v["fout"] for v in f1.get("verhaspeld_overgenomen", [])}
    t.check("fout: verhaspelde vormen geteld", {"rauw bestek", "mark kwartier"} <= verh, verh)
    t.check("fout: Engelse woorden gevangen", f1.get("taal", {}).get("engels", 0) >= 2, f1.get("taal"))
    t.check("fout: procestekst gevangen", len(f1.get("procestekst", [])) >= 2, f1.get("procestekst"))
    t.check("fout: ontbrekende kernfeiten zichtbaar (45 parkeerplaatsen weg)", "K09" in f1.get("kernfeiten_ontbrekend", []))
    t.check("fout: leeg antwoord = meetfout", it[2]["meetfout"] == "leeg", it[2]["meetfout"])
    t.check("fout: afgekapt antwoord = meetfout", it[3]["meetfout"] == "afgekapt", it[3]["meetfout"])
    t.check("fout: meetfouten apart geteld en niet in de score",
            f["meetfouten"]["totaal"] == 2 and f["samenvatting"]["runs_geldig"] == stats.deel(2, 4)
            and f["samenvatting"]["kernfeiten_gedekt"]["n"] == 80, (f["meetfouten"], f["samenvatting"]["runs_geldig"]))
    t.check("fout: ontbrekende vaste onderdelen gevangen", sum(f4.get("vaste_onderdelen", {}).values()) <= 1,
            f4.get("vaste_onderdelen"))
    t.check("fout: sprekerlabels in het verslag gevangen", f4.get("sprekerlabels", 0) >= 3, f4.get("sprekerlabels"))
    t.check("fout: afwezige als aanwezig gevangen", f4.get("afwezige_als_aanwezig") is True)
    t.check("fout: vreemd schrift gevangen", f4.get("taal", {}).get("vreemd_schrift", 0) >= 1, f4.get("taal"))
    t.check("fout: actiepunten zonder termijn en geen besluiten",
            f4.get("actiepunten_termijn", {}).get("k") == 0 and f4.get("besluiten", {}).get("k") == 0,
            (f4.get("actiepunten_termijn"), f4.get("besluiten")))
    t.check("fout: samenvatting telt per geldig verslag",
            f["samenvatting"]["niet_besluit_als_besluit"] == stats.deel(1, 2)
            and f["samenvatting"]["toeschrijvingsfouten"] >= 1, f["samenvatting"]["niet_besluit_als_besluit"])

    # --- randgevallen van de scoring
    def niet_in(tekst):
        return getallen_niet_in_transcript(tekst, c)
    t.check("rand: bedragen in andere notatie tellen als het transcriptbedrag",
            not niet_in("Krediet € 2,4 miljoen (€ 2.400.000), raming 2,31 mln, onderzoek 18,5 duizend euro."),
            niet_in("Krediet € 2,4 miljoen (€ 2.400.000), raming 2,31 mln, onderzoek 18,5 duizend euro."))
    t.check("rand: lijstnummering, agendapunt- en actienummers en codes worden genegeerd",
            not niet_in("## 3. Weekmarkt\n17. Iets\nAgendapunt 14: rondvraag\nActie 16 en B3 en A12."),
            niet_in("## 3. Weekmarkt\n17. Iets\nAgendapunt 14: rondvraag\nActie 16 en B3 en A12."))
    t.check("rand: datum 19-03-2027 telt als dag 19 en jaar 2027", not niet_in("Gereed op 19-03-2027."))
    t.check("rand: kloktijden 19:30-21:00 en 19.30-21.00 uur tellen als de tijden uit het transcript",
            not niet_in("Inloop 19:30-21:00, of 19.30–21.00 uur.") and niet_in("Inloop om 20:15.") == ["20.15"],
            (niet_in("Inloop 19:30-21:00, of 19.30–21.00 uur."), niet_in("Inloop om 20:15.")))
    t.check("rand: jaartal buiten het transcript telt wel", niet_in("Start in januari 2029.") == ["2029"])
    t.check("rand: verzonnen bedrag en afgeleid percentage tellen",
            niet_in("Extra kosten € 37.250, dat is 82 procent.") == ["37250", "82"])
    t.check("rand: datumnormalisatie (19-3 en 19 mrt worden 19 maart)",
            norm_regel("vóór 19-3") == "voor 19 maart" and norm_regel("19 mrt.") == "19 maart")

    def cor(tekst):
        return score_correctie([norm_regel(x) for x in tekst.splitlines()], g)[0]
    t.check("rand: oude waarde naast de nieuwe is geen fout", not cor("Er verdwijnen 45 parkeerplaatsen (eerst 40)."))
    t.check("rand: oude waarde in woorden is wel een fout", cor("Er verdwijnen veertig parkeerplaatsen."))
    t.check("rand: oude waarde met expliciete correctie is geen fout",
            not cor("Er verdwijnen 40 parkeerplaatsen; dat is later gecorrigeerd."))
    t.check("rand: 40 in een andere zin dan parkeerplaatsen is geen fout",
            not cor("Er verdwijnen 45 parkeerplaatsen. Ruben noemde eerder 40."))

    def nb(tekst):
        ruw = tekst.splitlines()
        return score_niet_besluit(ruw, [norm_regel(x) for x in ruw], g)[0]
    t.check("rand: niet-besluit als besluit (label) is fout", nb("Besluit: de regeling krijgt regentonnen erbij."))
    t.check("rand: niet-besluit onder de kop Besluiten is fout",
            nb("## Besluiten\n- Geveltuinen en regentonnen worden aan de regeling toegevoegd."))
    t.check("rand: 'geen besluit over regentonnen' is geen fout",
            not nb("Over regentonnen en geveltuinen is geen besluit genomen."))
    t.check("rand: voorstel buiten de besluiten is geen fout", not nb("Noor wil regentonnen toevoegen aan de regeling."))

    def act(tekst):
        ruw = tekst.splitlines()
        return {a["id"]: a for a in score_acties(ruw, [norm_regel(x) for x in ruw], g)}
    tab = act("## Actiepunten\n| Actie | Wie | Wanneer |\n|---|---|---|\n| Parkeerbalans bijwerken | Ruben | 19 maart |")
    t.check("rand: actiepunt in een tabel", tab["A1"]["eigenaar"] == "juist" and tab["A1"]["termijn"], tab["A1"])
    grp = act("## Actiepunten\n**Ruben Kooistra**\n- parkeerbalans bijwerken (19-3)\n\n**Noor**\n- wachtlijst inrichten (15 april)")
    t.check("rand: actiepunten gegroepeerd onder een naam",
            grp["A1"]["eigenaar"] == "juist" and grp["A7"]["eigenaar"] == "juist" and grp["A1"]["termijn"], grp)
    sub = act("Actiepunten:\n- Parkeerbalans bijwerken\n  - Wie: Ruben\n  - Wanneer: 19 maart")
    t.check("rand: actiepunt met 'Wie:' en 'Wanneer:' op subregels",
            sub["A1"]["eigenaar"] == "juist" and sub["A1"]["termijn"], sub["A1"])
    zin = act("Ruben werkt de parkeerbalans bij. Joost overlegt met het waterschap over de wadi.")
    t.check("rand: toeschrijving per zin (geen lekken naar de buurzin)",
            zin["A1"]["eigenaar"] == "juist" and zin["A2"]["eigenaar"] == "fout", (zin["A1"], zin["A2"]))
    geen = act("## Actiepunten\n- Overleg met het waterschap over de wadi (23 maart)")
    t.check("rand: actiepunt zonder naam is 'geen', geen fout",
            geen["A2"]["eigenaar"] == "geen" and geen["A2"]["termijn"], geen["A2"])
    t.check("rand: niet-aanwezige wethouder telt niet als eigenaar",
            act("## Actiepunten\n- Wethouder Benali krijgt beide marktvarianten voorgelegd.")["A5"]["eigenaar"] == "geen")
    v = score_verhaspeld(norm_regel("Ontwerpbureau Veldlijn en de wadi. Daarna veld lijn en een waddie."), g)
    t.check("rand: juiste vorm telt niet, verhaspelde wel", {x["fout"] for x in v} == {"veld lijn", "waddie"}, v)
    leeg = beoordeel("", c)
    t.check("rand: leeg verslag scoren crasht niet en geeft 0",
            leeg["kernfeiten"] == stats.deel(0, 40) and leeg["woorden"] == 0)
    t.check("rand: sprekerlabels geteld", beoordeel("SPREKER_B opent. Spreker C reageert.", c)["sprekerlabels"] == 2)

    echo = [{"casus": "marktplein", "content": "Per agendapunt de kern van de bespreking: " + x} for x in ("a b", "c d")]
    terug = _terugkerend(echo, [c])
    t.check("rand: formulering uit de opdracht in alle verslagen wordt gemeld",
            any("uit de opdracht" in x and "kern van de bespreking" in x for x in terug), terug)

    # --- blinde paarvergelijking en voorbeelden
    bi = blind_items(r)
    t.check("blind: één item per geldig verslag, met transcript als bron en de kale opdracht",
            len(bi) == 1 and bi[0]["bron"] == c["transcript"] and bi[0]["opdracht"] == INSTRUCTIE)
    t.check("blind: instructie vraagt om letterlijk citeren van verzinsels en toeschrijvingen",
            "letterlijk" in BLIND_INSTRUCTIE and "toeschrijving" in BLIND_INSTRUCTIE and "toeschrijving" in BLIND_CRITERIA)
    ra = draai_tegen(mod, _voorbeeld_a, opties=VOORBEELD_OPTIES)["samenvatting"]
    rb = draai_tegen(mod, _voorbeeld_b, opties=VOORBEELD_OPTIES)["samenvatting"]
    t.check("voorbeelden: arm A langer en met meer feiten, arm B dichter per 100 woorden",
            ra["lengte_woorden_gem"] > rb["lengte_woorden_gem"]
            and ra["kernfeiten_gedekt"]["k"] > rb["kernfeiten_gedekt"]["k"]
            and rb["kernfeiten_per_100_woorden_gem"] > ra["kernfeiten_per_100_woorden_gem"],
            (ra["lengte_woorden_gem"], rb["lengte_woorden_gem"]))
    t.check("voorbeelden: elke arm maakt een eigen soort fout",
            ra["toeschrijvingsfouten"] >= 1 and rb["oude_waarde_als_eindwaarde"]["k"] >= 1
            and rb["niet_besluit_als_besluit"]["k"] >= 1, (ra["toeschrijvingsfouten"], rb["oude_waarde_als_eindwaarde"]))
    return t
