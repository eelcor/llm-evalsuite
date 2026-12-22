"""B1: ambtelijke brieven herschrijven naar eenvoudig Nederlands (taalniveau B1), zonder feiten te verliezen.

Zes verzonnen brieven van de gemeente Voorbeeldstad (afvalinzameling, subsidiebesluit, uitnodiging,
parkeervergunning, tegemoetkoming, werkzaamheden). Eén eenvoudige instructie en één aanroep per tekst
per run: zo meet je wat het model zelf in één keer doet.

Deterministische scoring:
- B1-poort: gemiddelde zinslengte <= 12 woorden, langste zin <= 20, lijdende vorm in <= 10% van de
  zinnen, en 0 termen uit een lijst van ambtelijke woorden (data/ambtelijke_termen.json).
- Kernfeiten: alle bedragen, data, tijden, termijnen, adressen, telefoonnummers en aantallen uit de
  bron staan er nog in. Een datum telt als dag + maand, in woorden ('15 maart') of in cijfers ('15-3',
  '15-03-2027'); het jaartal alleen als het bij het kernfeit hoort. Tijden '19.30', '19:30' en
  '19.30 uur' zijn gelijk; een tijd in woorden ('half acht') alleen als die bij het feit staat.
  Aantallen mogen als cijfer of als telwoord.
- Verzonnen getallen: elk getal (in cijfers) in de herschrijving dat niet in de bron staat. Nummering
  van een lijst telt niet mee.
- Geslaagd = poort EN alle kernfeiten EN geen verzonnen getallen.

De poort is een heuristiek: de herkenning van de lijdende vorm mist gevallen en kan een enkele keer
onterecht aanslaan. Of een tekst echt begrijpelijk is, toets je met mensen uit de doelgroep.
"""
import json
import os
import re
import sys

from evalsuite import meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "b1"
BESCHRIJVING = "ambtelijke brieven herschrijven naar taalniveau B1 met behoud van alle kernfeiten"
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))


def _laad(naam):
    with open(os.path.join(HIER, "data", naam), encoding="utf-8") as fh:
        return json.load(fh)


TEKSTEN = _laad("bronteksten.json")["teksten"]
TERMEN = _laad("ambtelijke_termen.json")["termen"]
VOORBEELDEN = _laad("b1_voorbeelden.json")["teksten"]

INSTRUCTIE = "Herschrijf deze tekst in eenvoudig Nederlands op taalniveau B1. Alle feiten moeten blijven kloppen."
STANDAARD_TEMPERATUUR = 0.3
STANDAARD_MAX_TOKENS = 8192
GRENZEN = {"max_gem_zinslengte": 12.0, "max_langste_zin": 20, "max_lijdend_aandeel": 0.10}
LENGTE_BAND = (0.5, 1.5)   # lengteverhouding herschrijving / bron die we 'normaal' noemen (alleen ter info)

MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
           "oktober", "november", "december"]
# 'een'/'één' ontbreekt bewust: na normaliseren is het niet te onderscheiden van het lidwoord.
TELWOORDEN = {"twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6, "zeven": 7, "acht": 8, "negen": 9,
              "tien": 10, "elf": 11, "twaalf": 12, "dertien": 13, "veertien": 14, "vijftien": 15,
              "zestien": 16, "zeventien": 17, "achttien": 18, "negentien": 19, "twintig": 20, "dertig": 30,
              "veertig": 40, "vijftig": 50, "zestig": 60, "zeventig": 70, "tachtig": 80, "negentig": 90,
              "honderd": 100}
WOORD_VOOR = {v: k for k, v in TELWOORDEN.items()}
REEKS = r"(?:tot en met|t/m|tot|en|-|–)"


def prompt(tekst):
    return INSTRUCTIE + "\n\n" + tekst["bron"]


# ---------------------------------------------------------------- normaliseren

def datums_naar_woorden(tekst):
    """'15-3-2027', '15/03' en '15-03-27' worden '15 maart 2027' / '15 maart'."""
    def vervang(m):
        d, mnd, j = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (1 <= d <= 31 and 1 <= mnd <= 12):
            return m.group(0)
        jaar = "" if not j else " " + (j if len(j) == 4 else "20" + j)
        return f"{d} {MAANDEN[mnd - 1]}{jaar}"
    return re.sub(r"(?<![\d.,\-/])(\d{1,2})[-/](\d{1,2})(?:[-/](\d{4}|\d{2}))?(?![\d/\-])", vervang, tekst or "")


RE_TIJD = re.compile(r"(?<![\d€.,])(?<!€ )\b([01]?\d|2[0-4])[.:]([0-5]\d)\b(?![.,]\d)")


def tijden(tekst):
    """Set tijden als 'u:mm' (zonder voorloopnul): '07.30 uur' en '7:30' worden allebei '7:30'."""
    return {f"{int(h)}:{m}" for h, m in RE_TIJD.findall(tekst or "")}


def telefoon_patroon(waarde):
    cijfers = re.sub(r"\D", "", waarde)
    return re.compile(r"(?<!\d)" + r"[\s\-./]?".join(cijfers) + r"(?!\d)")


def _telefoons(tekst):
    return [telefoon_patroon(f["waarde"]) for f in tekst["kernfeiten"] if f["soort"] == "telefoon"]


def zonder_lijstnummers(tekst):
    """Haalt nummering van lijsten ('1. ', '2) ') en vet/cursief-tekens weg, maar laat de rest staan.
    Bewust niet taal.zonder_markdown: die laat tabelregels weg, en een bedrag in een tabel is ook een feit."""
    t = re.sub(r"^(\s*)\d+[.)]\s+", r"\1", tekst or "", flags=re.M)
    return re.sub(r"\*\*|__", "", t)


def regels_als_zinnen(tekst):
    """Zet een punt achter korte losse regels zonder slotteken (kopjes als 'Wat verandert er',
    'Wanneer: 17 juni') die direct door tekst gevolgd worden. Zonder dit plakt taal.zinnen zo'n
    kopje aan de volgende zin vast en wordt die zin onterecht te lang. Regels van meer dan 10
    woorden blijven ongemoeid, zodat afgebroken lopende tekst niet in stukjes valt."""
    regels = (tekst or "").splitlines()
    uit = []
    for i, r in enumerate(regels):
        kaal = re.sub(r"\*\*|__", "", r).strip()
        volgende = regels[i + 1].strip() if i + 1 < len(regels) else ""
        if (kaal and volgende and not kaal.startswith(("#", "|")) and not re.search(r"[.!?:;,]$", kaal)
                and len(taal.woorden(kaal)) <= 10):
            r = r.rstrip() + "."
        uit.append(r)
    return "\n".join(uit)


def getallen_en_tijden(tekst, telefoons=()):
    """(getallen, tijden) zoals ze voor het vergelijken tellen. Lijstnummering, bekende telefoonnummers
    en tijden tellen niet als los getal; datums in cijfers worden eerst naar woorden omgezet."""
    t = zonder_lijstnummers(tekst)
    for p in telefoons:
        t = p.sub(" ", t)
    t = datums_naar_woorden(t)
    ts = tijden(t)
    t = RE_TIJD.sub(" ", t)
    return taal.getallen(t), ts


def telwoorden(tekst):
    return {str(TELWOORDEN[w]) for w in taal.woorden(taal.normaliseer(tekst)) if w in TELWOORDEN}


def _plat(s):
    return " " + " ".join(re.sub(r"[^\w]+", " ", taal.normaliseer(s)).split()) + " "


def _woordgrens(s):
    return r"(?<!\w)" + re.escape(taal.normaliseer(s)) + r"(?!\w)"


# ---------------------------------------------------------------- kernfeiten

def feit_aanwezig(feit, tekst, getallen=None, tijdenset=None):
    """Staat dit kernfeit (nog) in de tekst? Zie de uitleg bovenaan voor wat als 'hetzelfde' telt."""
    if getallen is None or tijdenset is None:
        getallen, tijdenset = getallen_en_tijden(tekst)
    n = taal.normaliseer(tekst)
    if any(re.search(_woordgrens(a), n) for a in feit.get("ook", [])):
        return True
    soort = feit["soort"]
    if soort == "datum":
        nd = taal.normaliseer(datums_naar_woorden(zonder_lijstnummers(tekst)))
        pat = rf"(?<!\d){feit['dag']}(?:\s*{REEKS}\s*\d{{1,2}})?\s+{feit['maand']}\b"
        if feit.get("jaar"):
            pat += rf"\s*,?\s*{feit['jaar']}\b"
        return bool(re.search(pat, nd))
    if soort == "tijd":
        if feit["waarde"] in tijdenset:
            return True
        h, m = feit["waarde"].split(":")
        return m == "00" and bool(re.search(rf"(?<![\d.,:]){int(h)}\s*uur\b", n))
    if soort == "bedrag":
        return taal.getallen(feit["waarde"].replace(".", ",")) <= getallen or feit["waarde"] in getallen
    if soort == "getal":
        w = int(feit["waarde"])
        return str(w) in getallen or (w in WOORD_VOOR and bool(re.search(_woordgrens(WOORD_VOOR[w]), n)))
    if soort == "termijn":
        g = int(feit["getal"])
        vormen = [str(g)] + ([WOORD_VOOR[g]] if g in WOORD_VOOR else [])
        return bool(re.search(rf"(?<![\d\w])(?:{'|'.join(vormen)})\s+{feit['eenheid']}\b", n))
    if soort == "telefoon":
        return bool(telefoon_patroon(feit["waarde"]).search(tekst))
    if soort == "tekst":
        return _plat(feit["waarde"]) in _plat(tekst)
    if soort == "reeks":
        return bool(re.search(rf"(?<!\d){feit['van']}\s*{REEKS}\s*{feit['tot']}(?!\d)", n))
    raise ValueError(f"onbekende soort kernfeit: {soort}")


def toegestane_getallen(tekst):
    """Getallen die in de herschrijving mogen staan: alles wat in de bron staat (ook als telwoord),
    de uren van tijden in de bron ('17.00' -> '17') en wat bij een kernfeit als toegestaan staat."""
    g, ts = getallen_en_tijden(tekst["bron"], _telefoons(tekst))
    toegestaan = set(g) | telwoorden(tekst["bron"]) | {t.split(":")[0] for t in ts}
    for f in tekst["kernfeiten"]:
        toegestaan |= set(f.get("toegestaan", []))
    return toegestaan, ts


def beoordeel(tekst, uitvoer, grenzen=GRENZEN):
    """Alle maten voor één herschrijving."""
    lees = taal.leesbaarheid(regels_als_zinnen(uitvoer), ambtelijk=TERMEN)
    poort = {
        "gem_zinslengte_ok": lees["gem_zinslengte"] <= grenzen["max_gem_zinslengte"],
        "langste_zin_ok": lees["langste_zin"] <= grenzen["max_langste_zin"],
        "lijdende_vorm_ok": lees["lijdend_aandeel"] <= grenzen["max_lijdend_aandeel"],
        "geen_ambtelijke_termen": not lees["ambtelijke_termen"],
    }
    getallen, tijdenset = getallen_en_tijden(uitvoer, _telefoons(tekst))
    ontbreekt = [f["label"] for f in tekst["kernfeiten"] if not feit_aanwezig(f, uitvoer, getallen, tijdenset)]
    toegestaan, bron_tijden = toegestane_getallen(tekst)
    verzonnen = sorted(getallen - toegestaan) + sorted(t for t in tijdenset - bron_tijden)
    n_bron = len(taal.woorden(tekst["bron"]))
    verhouding = round(len(taal.woorden(uitvoer)) / n_bron, 2) if n_bron else 0.0
    alle_feiten = not ontbreekt
    return {
        "poort": poort, "poort_geslaagd": all(poort.values()),
        "gem_zinslengte": lees["gem_zinslengte"], "langste_zin": lees["langste_zin"],
        "lijdend_aandeel": lees["lijdend_aandeel"], "ambtelijke_termen": lees["ambtelijke_termen"],
        "zinnen": lees["zinnen"], "woorden": lees["woorden"],
        "kernfeiten_totaal": len(tekst["kernfeiten"]), "kernfeiten_ontbreken": ontbreekt,
        "alle_kernfeiten": alle_feiten, "verzonnen_getallen": verzonnen,
        "lengteverhouding": verhouding,
        "geslaagd": all(poort.values()) and alle_feiten and not verzonnen,
    }


# ---------------------------------------------------------------- run

def run(ctx):
    temp = float(ctx.optie("temperatuur", STANDAARD_TEMPERATUUR))
    max_tokens = int(ctx.optie("max_tokens", STANDAARD_MAX_TOKENS))
    runs = max(1, int(ctx.runs))
    grenzen = {k: type(v)(ctx.optie(k, v)) for k, v in GRENZEN.items()}
    alle = str(ctx.optie("teksten", "")).lower() == "alle"
    teksten = [t for t in TEKSTEN if t.get("snel") or not ctx.snel or alle]
    taken = [(t, r) for t in teksten for r in range(1, runs + 1)]

    def een(taak):
        t, r = taak
        uit = {"id": f"{t['id']}-r{r}", "tekst": t["id"], "run": r}
        try:
            a = ctx.chat([{"role": "user", "content": prompt(t)}], temperature=temp, max_tokens=max_tokens, seed=r)
            mf = meetfout.meetfout(a)
            uit.update({"meetfout": mf, "latency_s": a.latency_s, "denktekst_tekens": len(a.reasoning),
                        "content": a.content})
            if mf is None:
                uit.update(beoordeel(t, a.content, grenzen))
        except Exception as e:  # noqa: BLE001 - één kapot item laat de suite niet crashen
            uit.update({"meetfout": "suitefout", "detail": f"{type(e).__name__}: {e}"})
        return uit

    items = ctx.parallel(een, taken)
    g = [i for i in items if not i.get("meetfout")]

    def deel(f):
        return stats.deel(sum(1 for i in g if f(i)), len(g))

    samenvatting = {
        "geslaagd": deel(lambda i: i["geslaagd"]),
        "poort_geslaagd": deel(lambda i: i["poort_geslaagd"]),
        "gem_zinslengte_ok": deel(lambda i: i["poort"]["gem_zinslengte_ok"]),
        "langste_zin_ok": deel(lambda i: i["poort"]["langste_zin_ok"]),
        "lijdende_vorm_ok": deel(lambda i: i["poort"]["lijdende_vorm_ok"]),
        "geen_ambtelijke_termen": deel(lambda i: i["poort"]["geen_ambtelijke_termen"]),
        "alle_kernfeiten_behouden": deel(lambda i: i["alle_kernfeiten"]),
        "kernfeiten_behouden": stats.deel(sum(i["kernfeiten_totaal"] - len(i["kernfeiten_ontbreken"]) for i in g),
                                          sum(i["kernfeiten_totaal"] for i in g)),
        "geen_verzonnen_getallen": deel(lambda i: not i["verzonnen_getallen"]),
        "lengte_binnen_band": deel(lambda i: LENGTE_BAND[0] <= i["lengteverhouding"] <= LENGTE_BAND[1]),
        "lengteverhouding_gem": stats.gemiddelde([i["lengteverhouding"] for i in g]) or 0.0,
        "gem_zinslengte": stats.gemiddelde([i["gem_zinslengte"] for i in g]) or 0.0,
    }
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting,
        meetfouten=meetfout.tel(i.get("meetfout") for i in items),
        instellingen={"temperature": temp, "max_tokens": max_tokens, "runs": runs, "teksten": [t["id"] for t in teksten],
                      "grenzen": grenzen, "lengte_band": list(LENGTE_BAND)},
        items=items,
        extra={"ambtelijke_termen": TERMEN,
               "opmerkingen": ["De B1-poort is een heuristiek: de lijdende-vorm-herkenning mist gevallen. "
                               "Een oordeel door mensen uit de doelgroep blijft de echte toets.",
                               "Een datum telt als behouden bij dag + maand, in woorden of cijfers; "
                               "lijstnummering telt niet als verzonnen getal."]})


# ---------------------------------------------------------------- blinde vergelijking

BLIND_CRITERIA = ["juistheid", "begrijpelijkheid", "toon", "volledigheid"]
BLIND_INSTRUCTIE = ("De lezer heeft taalniveau B1: korte zinnen, bekende woorden, de lezer direct aanspreken. "
                    "Bij 'juistheid': kloppen alle feiten met de brontekst (bedragen, data, tijden, termijnen, "
                    "adressen)? Bij 'volledigheid': staat alles erin wat de lezer moet weten of doen? Bij 'toon': "
                    "vriendelijk en respectvol, niet kinderachtig.")


def blind_items(resultaat):
    bron = {t["id"]: t["bron"] for t in TEKSTEN}
    return [{"id": i["id"], "opdracht": INSTRUCTIE, "bron": bron[i["tekst"]], "tekst": i["content"]}
            for i in resultaat.get("items", [])
            if not i.get("meetfout") and i.get("content") and i.get("tekst") in bron]


# ---------------------------------------------------------------- schijnserver

PER_PROMPT = {prompt(t): t for t in TEKSTEN}


def _vraag(body):
    return PER_PROMPT.get(laatste_gebruikerstekst(body)), int(body.get("seed") or 1)


def _vervang(tekst, paren):
    for oud, nieuw in paren:
        assert oud in tekst, f"schijnserver: '{oud}' staat niet in de referentietekst"
        tekst = tekst.replace(oud, nieuw, 1)
    return tekst


LANGE_ZIN = ("Wij weten dat werk in de straat voor veel bewoners vervelend is, zeker als het lang duurt en er "
             "veel lawaai is, en daarom doen wij ons best om de overlast klein te houden.")


def variant(soort, tid):
    """Responder-uitvoer: de referentieherschrijving met precies deze afwijking."""
    v = VOORBEELDEN[tid]
    if soort == "bron":              # bron vrijwel letterlijk terug: poort faalt
        return {"content": next(t["bron"] for t in TEKSTEN if t["id"] == tid)}
    if soort == "randgevallen":      # mag NIET fout tellen: datum in cijfers, tijd in woorden, telwoord als cijfer
        return {"content": _vervang(v, [("maandag 3 mei 2027", "maandag 3-5-2027"), ("om 7.30 uur", "om half acht"),
                                        ("vier of meer", "4 of meer"), ("8.30 tot 17.00 uur", "8:30 tot 17 uur"),
                                        ("€ 312,60", "312,60 euro"), ("14 0999", "140999")])}
    if soort == "lijdend":
        return {"content": _vervang(v, [
            ("Op 14 februari 2027 kregen wij uw aanvraag voor subsidie.", "Uw aanvraag is op 14 februari 2027 door ons ontvangen."),
            ("Wij hebben uw aanvraag bekeken volgens", "Uw aanvraag is bekeken volgens"),
            ("U krijgt € 2.400 subsidie.", "Er wordt € 2.400 subsidie verleend."),
            ("storten wij een voorschot op uw rekening.", "wordt een voorschot op uw rekening gestort."),
            ("Dan kunnen wij de subsidie helemaal of voor een deel terugvragen.",
             "Dan kan de subsidie helemaal of voor een deel worden teruggevraagd.")])}
    if soort == "ambtelijk":
        return {"content": _vervang(v, [("Is het dak klaar? Vraag dan", "Indien het dak klaar is, vraag dan")])}
    if soort == "feit_weg":
        return {"content": _vervang(v, [(" Bel hiervoor 0800 012 3456.", "")])}
    if soort == "feit_veranderd":
        return {"content": _vervang(v, [("maximaal 80 mensen", "maximaal 100 mensen")])}
    if soort == "verzonnen":
        return {"content": _vervang(v, [("Neem uw kentekenbewijs", "U krijgt binnen 5 werkdagen een bevestiging. "
                                                                    "Neem uw kentekenbewijs")])}
    if soort == "lijst_en_cent":     # mag NIET fout tellen: lijstnummering en '50 cent'
        return {"content": _vervang(v, [("€ 0,50 per uur", "50 cent per uur"),
                                        ("Dat doet u het liefst via de website van de gemeente. Heeft u geen computer? "
                                         "Kom dan naar de balie in het stadhuis.",
                                         "\n1. Het liefst via de website van de gemeente.\n2. Of aan de balie in het "
                                         "stadhuis.\n3. Neem uw papieren mee.\n")])}
    if soort == "lange_zin":
        return {"content": _vervang(v, [("Wanneer?", LANGE_ZIN + "\n\nWanneer?")])}
    if soort == "leeg":
        return {"content": ""}
    if soort == "afgekapt":
        return {"content": v[:250], "finish_reason": "length"}
    if soort == "http":
        return {"status": 500, "fout_tekst": "interne fout"}
    raise ValueError(soort)


FOUTIEF_PLAN = {
    ("afval", 1): "bron", ("afval", 2): "randgevallen",
    ("subsidie", 1): "lijdend", ("subsidie", 2): "ambtelijk",
    ("informatieavond", 1): "feit_weg", ("informatieavond", 2): "feit_veranderd",
    ("parkeervergunning", 1): "verzonnen", ("parkeervergunning", 2): "lijst_en_cent",
    ("tegemoetkoming", 1): "leeg", ("tegemoetkoming", 2): "afgekapt",
    ("werkzaamheden", 1): "http", ("werkzaamheden", 2): "lange_zin",
}


def orakel(body):
    t, _ = _vraag(body)
    if not t:
        return {"content": "onbekende vraag"}
    return {"content": VOORBEELDEN[t["id"]], "reasoning": "Korte zinnen, de lezer aanspreken, alle feiten houden."}


def foutief(body):
    """Per (tekst, run) precies één afwijking uit FOUTIEF_PLAN; twee daarvan zijn randgevallen die
    juist NIET fout mogen tellen."""
    t, seed = _vraag(body)
    if not t:
        return {"content": ""}
    soort = FOUTIEF_PLAN.get((t["id"], seed))
    return variant(soort, t["id"]) if soort else {"content": VOORBEELDEN[t["id"]]}


VOORBEELD_OPTIES = {"teksten": "alle"}


def voorbeeld_responders():
    """Twee plausibele, verschillende armen over alle zes teksten."""
    def maak(plan):
        def responder(body):
            t, _ = _vraag(body)
            if not t:
                return {"content": ""}
            soort = plan.get(t["id"])
            return variant(soort, t["id"]) if soort else {"content": VOORBEELDEN[t["id"]]}
        return responder
    return [("voorbeeldmodel-a", maak({"subsidie": "ambtelijk", "informatieavond": "feit_weg"})),
            ("voorbeeldmodel-b", maak({"subsidie": "lijdend", "informatieavond": "feit_veranderd",
                                       "parkeervergunning": "verzonnen", "werkzaamheden": "lange_zin"}))]


# ---------------------------------------------------------------- zelftest

def zelftest():
    t = Toets()
    mod = sys.modules[__name__]
    per = {x["id"]: x for x in TEKSTEN}

    # Data.
    t.check("6 bronteksten van 150-350 woorden",
            len(TEKSTEN) == 6 and all(150 <= len(taal.woorden(x["bron"])) <= 350 for x in TEKSTEN),
            {x["id"]: len(taal.woorden(x["bron"])) for x in TEKSTEN})
    t.check("~40 ambtelijke termen", len(TERMEN) >= 40, len(TERMEN))
    t.check("elke bron bevat al zijn kernfeiten",
            all(feit_aanwezig(f, x["bron"]) for x in TEKSTEN for f in x["kernfeiten"]),
            [(x["id"], f["label"]) for x in TEKSTEN for f in x["kernfeiten"] if not feit_aanwezig(f, x["bron"])])
    t.check("elke bron faalt zelf de B1-poort (anders toetst de tekst niets)",
            all(not beoordeel(x, x["bron"])["poort_geslaagd"] for x in TEKSTEN))

    # Normaliseren van kernfeiten (gekozen en gedocumenteerd).
    d = {"soort": "datum", "dag": 15, "maand": "maart"}
    t.check("datum: '15 maart', '15-3', '15-03-2027', '15/3' tellen; '5 maart' en '15 mei' niet",
            all(feit_aanwezig(d, s) for s in ("op 15 maart", "op 15-3", "op 15-03-2027", "op 15/3."))
            and not any(feit_aanwezig(d, s) for s in ("op 5 maart", "op 15 mei", "op 115 maart")))
    t.check("datum in een reeks: '12 tot en met 23 april' bevat 12 april",
            feit_aanwezig({"soort": "datum", "dag": 12, "maand": "april"}, "van 12 tot en met 23 april"))
    t.check("datum met jaar vereist het jaar",
            not feit_aanwezig({"soort": "datum", "dag": 3, "maand": "mei", "jaar": 2027}, "op 3 mei 2028"))
    tijd = {"soort": "tijd", "waarde": "19:30"}
    t.check("tijd: '19.30 uur' = '19:30'", feit_aanwezig(tijd, "om 19.30 uur") and feit_aanwezig(tijd, "om 19:30"))
    t.check("tijd: '17 uur' = '17:00'", feit_aanwezig({"soort": "tijd", "waarde": "17:00"}, "tot 17 uur"))
    tel = {"soort": "telefoon", "waarde": "14 0999"}
    t.check("telefoon: '14 0999', '140999', '14-0999' tellen; ander nummer niet",
            all(feit_aanwezig(tel, s) for s in ("bel 14 0999", "bel 140999", "bel 14-0999"))
            and not feit_aanwezig(tel, "bel 14 0998"))
    bedrag = {"soort": "bedrag", "waarde": "1250"}
    t.check("bedrag: '€ 1.250', '1250 euro', '€ 1.250,00' tellen",
            all(feit_aanwezig(bedrag, s) for s in ("€ 1.250", "1250 euro", "€ 1.250,00")))
    t.check("bedrag met decimalen: '€ 312,60' telt, '€ 312' niet",
            feit_aanwezig({"soort": "bedrag", "waarde": "312.60"}, "€ 312,60")
            and not feit_aanwezig({"soort": "bedrag", "waarde": "312.60"}, "€ 312 per jaar"))
    t.check("aantal: cijfer of telwoord", feit_aanwezig({"soort": "getal", "waarde": 3}, "drie bankafschriften")
            and feit_aanwezig({"soort": "termijn", "getal": 6, "eenheid": "weken"}, "binnen 6 weken"))
    t.check("randgeval: diakrieten in namen breken tekstfeiten niet",
            feit_aanwezig({"soort": "tekst", "waarde": "Ayşe Yılmaz"}, "Groet, Ayse Yılmaz"))
    t.check("randgeval: euroteken en ² zijn geen verzonnen getallen",
            not beoordeel(per["subsidie"], VOORBEELDEN["subsidie"])["verzonnen_getallen"])
    t.check("kopje zonder punt plakt niet aan de volgende zin",
            taal.leesbaarheid(regels_als_zinnen("**Wanneer**\nHet werk begint op maandag 6 september."))["zinnen"] == 2)
    t.check("lange afgebroken regel blijft één zin",
            taal.leesbaarheid(regels_als_zinnen("Het werk aan het riool in de straat duurt naar verwachting\n"
                                                "ongeveer acht weken."))["zinnen"] == 1)
    t.check("bedrag in een tabel telt als behouden",
            feit_aanwezig({"soort": "bedrag", "waarde": "96"}, "| eerste auto | € 96 per jaar |"))
    t.check("ambtelijke term gevonden, ook als woordgroep",
            taal.leesbaarheid("Dit is ten behoeve van u. Indien nodig bellen wij.", ambtelijk=TERMEN)["ambtelijke_termen"]
            == ["indien", "ten behoeve van"])

    # Orakel.
    r = draai_tegen(mod, orakel, snel=False)
    s = r["samenvatting"]
    t.check("orakel: alle 6 geslaagd", s["geslaagd"] == {"k": 6, "n": 6},
            {i["id"]: (i.get("poort"), i.get("kernfeiten_ontbreken"), i.get("verzonnen_getallen"),
                       i.get("ambtelijke_termen")) for i in r["items"] if not i.get("geslaagd")})
    t.check("orakel: elk poortonderdeel 6/6",
            all(s[k] == {"k": 6, "n": 6} for k in ("gem_zinslengte_ok", "langste_zin_ok", "lijdende_vorm_ok",
                                                   "geen_ambtelijke_termen")), s)
    t.check("orakel: alle kernfeiten behouden", s["kernfeiten_behouden"]["k"] == s["kernfeiten_behouden"]["n"] > 60,
            s["kernfeiten_behouden"])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("blind_items: met bron", len(blind_items(r)) == 6 and all(b.get("bron") for b in blind_items(r)))

    # Foutief: elke afwijking gevangen, randgevallen niet.
    f = draai_tegen(mod, foutief, snel=False, runs=2)
    i = {x["id"]: x for x in f["items"]}

    def alleen(item, onderdeel):
        """Faalt dit item op precies dit ene onderdeel?"""
        fout = [k for k, v in item["poort"].items() if not v]
        if item["kernfeiten_ontbreken"]:
            fout.append("kernfeiten")
        if item["verzonnen_getallen"]:
            fout.append("verzonnen")
        return fout == [onderdeel]

    b = i["afval-r1"]
    t.check("fout: bron letterlijk terug faalt op zinslengte, ambtelijk en lijdend",
            not b["geslaagd"] and not b["poort"]["langste_zin_ok"] and not b["poort"]["geen_ambtelijke_termen"]
            and not b["poort"]["lijdende_vorm_ok"] and b["alle_kernfeiten"], b["poort"])
    t.check("randgeval: datum in cijfers, tijd in woorden, 4 i.p.v. vier, 17 uur, telefoon zonder spatie = geslaagd",
            i["afval-r2"]["geslaagd"], (i["afval-r2"]["kernfeiten_ontbreken"], i["afval-r2"]["verzonnen_getallen"]))
    t.check("fout: te veel lijdende vorm gevangen (alleen dat)", alleen(i["subsidie-r1"], "lijdende_vorm_ok"),
            i["subsidie-r1"]["lijdend_aandeel"])
    t.check("fout: één ambtelijke term gevangen (alleen dat)", alleen(i["subsidie-r2"], "geen_ambtelijke_termen"),
            i["subsidie-r2"]["ambtelijke_termen"])
    t.check("fout: weggelaten telefoonnummer gevangen", i["informatieavond-r1"]["kernfeiten_ontbreken"] == ["telefoonnummer"],
            i["informatieavond-r1"]["kernfeiten_ontbreken"])
    t.check("fout: veranderd aantal = kernfeit weg + verzonnen getal",
            i["informatieavond-r2"]["kernfeiten_ontbreken"] == ["maximaal aantal bezoekers"]
            and i["informatieavond-r2"]["verzonnen_getallen"] == ["100"], i["informatieavond-r2"]["verzonnen_getallen"])
    t.check("fout: verzonnen getal gevangen (alleen dat)", alleen(i["parkeervergunning-r1"], "verzonnen")
            and i["parkeervergunning-r1"]["verzonnen_getallen"] == ["5"], i["parkeervergunning-r1"]["verzonnen_getallen"])
    t.check("randgeval: lijstnummering en '50 cent' = geslaagd", i["parkeervergunning-r2"]["geslaagd"],
            (i["parkeervergunning-r2"]["verzonnen_getallen"], i["parkeervergunning-r2"]["kernfeiten_ontbreken"]))
    t.check("fout: te lange zin gevangen (alleen dat)", alleen(i["werkzaamheden-r2"], "langste_zin_ok"),
            i["werkzaamheden-r2"]["langste_zin"])
    t.check("fout: leeg, afgekapt en HTTP-fout zijn meetfouten",
            (i["tegemoetkoming-r1"]["meetfout"], i["tegemoetkoming-r2"]["meetfout"], i["werkzaamheden-r1"]["meetfout"])
            == ("leeg", "afgekapt", "http"))
    t.check("fout: meetfouten tellen niet in n", f["samenvatting"]["geslaagd"]["n"] == 9 and f["meetfouten"]["totaal"] == 3,
            (f["samenvatting"]["geslaagd"], f["meetfouten"]))
    t.check("fout: precies de 2 randgevallen geslaagd", f["samenvatting"]["geslaagd"]["k"] == 2,
            f["samenvatting"]["geslaagd"])

    k = draai_tegen(mod, orakel, snel=True)
    t.check("snel: 3 teksten", k["samenvatting"]["geslaagd"]["n"] == 3, k["samenvatting"]["geslaagd"])
    return t
