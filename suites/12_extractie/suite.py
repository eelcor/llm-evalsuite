"""Extractie: entiteiten en relaties uit beleidsteksten halen als JSON.

Vijf fictieve beleidsnotities van Voorbeeldstad (data/notities/*.md) met personen, organisaties,
regelingen, locaties en projecten, inclusief naamvarianten (afkortingen, 'de woningcorporatie' na een
eerdere volledige naam). Het model krijgt per notitie een vaste prompt met vaste typen en predicaten en
geeft een JSON-object terug. De suite vergelijkt dat deterministisch met een gouden lijst (data/gouden.json).

Scoring per notitie:
- geldige JSON (ongeldig = 0 voor die notitie, apart geteld, GEEN meetfout);
- entiteiten: recall, precisie (streng en mild), type correct, verzonnen (naam staat nergens in de tekst),
  extra (staat wel in de tekst maar niet in de gouden lijst), dubbel (twee namen voor dezelfde entiteit);
- relaties: recall en precisie; richting telt, behalve bij werkt_samen_met; subject en object worden
  via aliassen herkend; predicaten buiten de lijst tellen als fout;
- F1 per notitie = gemiddelde van F1-entiteiten en F1-relaties; samenvatting = gemiddelde over notities.

De suite meet alleen de extractie naar een vast JSON-formaat.
"""
import glob
import json
import os
import re
import sys

from evalsuite import client, meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "extractie"
BESCHRIJVING = "entiteiten en relaties uit beleidsnotities halen als JSON, vergeleken met een gouden lijst"
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HIER, "data")


def _lees_notities():
    uit = {}
    for p in sorted(glob.glob(os.path.join(DATA, "notities", "*.md"))):
        with open(p, encoding="utf-8") as fh:
            uit[os.path.splitext(os.path.basename(p))[0]] = fh.read().strip()
    return uit


with open(os.path.join(DATA, "gouden.json"), encoding="utf-8") as _fh:
    GOUD = json.load(_fh)
NOTITIES = _lees_notities()
TYPEN = GOUD["typen"]
PREDICATEN = GOUD["predicaten"]
SYMMETRISCH = set(GOUD["symmetrisch"])

PROMPT = """Lees de beleidsnotitie aan het eind van dit bericht en haal er de entiteiten en relaties uit.

Entiteittypen (gebruik alleen deze):
- persoon: een met naam genoemde persoon
- organisatie: een organisatie, instelling, bedrijf, afdeling of overlegorgaan
- regeling: een regeling, programma, convenant, plan of intentieverklaring
- locatie: een wijk, gebied, gebouw of plaats
- project: een concreet project, deelproject of pilot

Predicaten (gebruik alleen deze, in deze richting):
- financiert: subject betaalt (mee aan) object
- voert_uit: subject voert object uit
- valt_onder: subject is onderdeel van object
- is_verantwoordelijk_voor: subject is bestuurlijk of ambtelijk verantwoordelijk voor object
- werkt_samen_met: subject en object werken samen (de richting maakt niet uit)
- ligt_in: subject ligt in object
- vervangt: subject komt in de plaats van object

Regels:
- Noem elke entiteit een keer, met de volledigste naam uit de tekst. Een afkorting of een verwijzing
  zoals 'de woningcorporatie' is geen aparte entiteit.
- Gebruik in de relaties dezelfde namen als in de lijst met entiteiten.
- Neem alleen op wat in de tekst staat. Bedragen, datums en functies zijn geen entiteiten.

Antwoord met een JSON-object en verder niets, in deze vorm:
{{"entiteiten": [{{"naam": "...", "type": "..."}}], "relaties": [{{"subject": "...", "predikaat": "...", "object": "..."}}]}}

Beleidsnotitie:

{notitie}"""


def prompt_voor(nid):
    return PROMPT.format(notitie=NOTITIES[nid])


# ================================================================ normaliseren en matchen

LIDWOORDEN = {"de", "het", "een", "dhr", "mevr", "mevrouw", "mw", "heer"}
FUNCTIEWOORDEN = {"wethouder", "burgemeester", "gemeentesecretaris", "directeur", "bestuurder", "projectleider",
                  "informatieadviseur", "afdelingshoofd", "coordinator", "adviseur", "portefeuillehouder",
                  "ambtelijk", "opdrachtgever"}


def sleutel(s):
    """Vergelijkingssleutel voor een naam: zonder accenten, haakjes, leestekens en voorloop-lidwoord."""
    s = str(s or "").replace("ı", "i").replace("İ", "I")
    s = taal.normaliseer(s)
    s = re.sub(r"\([^)]*\)", " ", s)
    s = s.replace("&", " en ")
    w = re.sub(r"[^0-9a-z]+", " ", s).split()
    while w and w[0] in LIDWOORDEN:
        w = w[1:]
    return " ".join(w)


def kandidaten(naam):
    """Sleutels om te proberen: de naam zelf, het deel voor een komma, en zonder functie ervoor."""
    uit = []
    for basis in (str(naam or ""), str(naam or "").split(",")[0]):
        k = sleutel(basis)
        w = k.split()
        while w and w[0] in FUNCTIEWOORDEN:
            w = w[1:]
        for x in (k, " ".join(w)):
            if x and x not in uit:
                uit.append(x)
    return uit


def bron_sleutel(tekst):
    return " " + " ".join(re.sub(r"[^0-9a-z]+", " ", taal.normaliseer(str(tekst).replace("ı", "i"))).split()) + " "


def aliaskaart(goud):
    """{sleutel: canonieke naam} voor namen en aliassen van een notitie."""
    kaart = {}
    for e in goud["entiteiten"]:
        for n in [e["naam"]] + e.get("aliassen", []):
            kaart.setdefault(sleutel(n), e["naam"])
    return kaart


def zoek_entiteit(naam, kaart):
    for k in kandidaten(naam):
        if k in kaart:
            return kaart[k]
    return None


def in_bron(naam, bron):
    return any(f" {k} " in bron for k in kandidaten(naam))


def norm_predikaat(p):
    return re.sub(r"[\s\-]+", "_", taal.normaliseer(str(p or ""))).strip("_")


def norm_type(t):
    return taal.normaliseer(str(t or "")).strip()


# ================================================================ JSON uit het antwoord

def haal_json(content, json_modus):
    """Geeft (object, None) of (None, reden). In JSON-modus moet de content zelf geldige JSON zijn;
    zonder JSON-modus zoekt de suite ook in een codeblok of tussen de eerste '{' en de laatste '}'."""
    t = (content or "").strip()
    obj = None
    if json_modus:
        try:
            obj = json.loads(t)
        except json.JSONDecodeError:
            return None, "geen geldige JSON"
    else:
        pogingen = []
        m = re.search(r"```(?:json|JSON)?\s*(.*?)```", t, re.S)
        if m:
            pogingen.append(m.group(1).strip())
        pogingen.append(t)
        i, j = t.find("{"), t.rfind("}")
        if 0 <= i < j:
            pogingen.append(t[i:j + 1])
        for p in pogingen:
            try:
                obj = json.loads(p)
                break
            except json.JSONDecodeError:
                continue
        if obj is None:
            return None, "geen JSON gevonden"
    if not isinstance(obj, dict):
        return None, "geen JSON-object"
    return obj, None


def structuur(obj):
    """Geeft (entiteiten, relaties, schema_afwijkingen): onbruikbare elementen worden overgeslagen en geteld."""
    afw = 0
    ents, rels = obj.get("entiteiten"), obj.get("relaties")
    if not isinstance(ents, list):
        ents, afw = [], afw + 1
    if not isinstance(rels, list):
        rels, afw = [], afw + 1
    e_ok = [e for e in ents if isinstance(e, dict) and isinstance(e.get("naam"), str) and e["naam"].strip()]
    r_ok = [r for r in rels if isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k].strip()
                                                         for k in ("subject", "predikaat", "object"))]
    afw += (len(ents) - len(e_ok)) + (len(rels) - len(r_ok))
    return e_ok, r_ok, afw


# ================================================================ scoring

def f1(p, r):
    return round(2 * p * r / (p + r), 3) if (p + r) else 0.0


def _rel_sleutel(s, p, o):
    return (p, frozenset((s, o))) if p in SYMMETRISCH else (p, s, o)


def score_notitie(nid, entiteiten, relaties):
    goud = GOUD["notities"][nid]
    kaart = aliaskaart(goud)
    bron = bron_sleutel(NOTITIES[nid])
    gtype = {e["naam"]: e["type"] for e in goud["entiteiten"]}

    gevonden, dubbel, verzonnen, extra = {}, [], [], []
    for e in entiteiten:
        g = zoek_entiteit(e["naam"], kaart)
        if g is None:
            (extra if in_bron(e["naam"], bron) else verzonnen).append(e["naam"])
        elif g in gevonden:
            dubbel.append(e["naam"])
        else:
            gevonden[g] = norm_type(e.get("type"))
    n_pred = len(entiteiten)
    tp = len(gevonden)
    type_goed = sum(1 for g, t in gevonden.items() if t == gtype[g])
    ep = tp / n_pred if n_pred else 0.0
    ep_mild = tp / (n_pred - len(extra)) if (n_pred - len(extra)) else 0.0
    er = tp / len(goud["entiteiten"])

    gold_rel = {_rel_sleutel(r["subject"], r["predikaat"], r["object"]) for r in goud["relaties"]}
    voorspeld, buiten = set(), []
    for r in relaties:
        p = norm_predikaat(r["predikaat"])
        s = zoek_entiteit(r["subject"], kaart) or "?" + sleutel(r["subject"])
        o = zoek_entiteit(r["object"], kaart) or "?" + sleutel(r["object"])
        if p not in PREDICATEN:
            buiten.append(r["predikaat"])
            voorspeld.add(("buiten_lijst", p, s, o))
            continue
        voorspeld.add(_rel_sleutel(s, p, o))
    rtp = len(voorspeld & gold_rel)
    rp = rtp / len(voorspeld) if voorspeld else 0.0
    rr = rtp / len(gold_rel)
    gemist = sorted(" {} ".format(x[0]).join(sorted(x[1])) if x[0] in SYMMETRISCH else f"{x[1]} {x[0]} {x[2]}"
                    for x in gold_rel - voorspeld)
    return {
        "entiteiten": {"goud": len(goud["entiteiten"]), "voorspeld": n_pred, "juist": tp, "type_goed": type_goed,
                       "recall": round(er, 3), "precisie": round(ep, 3), "precisie_mild": round(ep_mild, 3),
                       "f1": f1(ep, er), "verzonnen": verzonnen, "extra_in_bron": extra, "dubbel": dubbel,
                       "gemist": sorted(set(gtype) - set(gevonden)),
                       "type_fout": sorted(g for g, t in gevonden.items() if t != gtype[g])},
        "relaties": {"goud": len(gold_rel), "voorspeld": len(voorspeld), "juist": rtp, "recall": round(rr, 3),
                     "precisie": round(rp, 3), "f1": f1(rp, rr), "buiten_lijst": buiten, "gemist": gemist[:20]},
        "f1": round((f1(ep, er) + f1(rp, rr)) / 2, 3),
    }


def nul_score(nid):
    goud = GOUD["notities"][nid]
    return {"entiteiten": {"goud": len(goud["entiteiten"]), "voorspeld": 0, "juist": 0, "type_goed": 0, "recall": 0.0,
                           "precisie": 0.0, "precisie_mild": 0.0, "f1": 0.0, "verzonnen": [], "extra_in_bron": [],
                           "dubbel": [], "gemist": [], "type_fout": []},
            "relaties": {"goud": len(goud["relaties"]), "voorspeld": 0, "juist": 0, "recall": 0.0, "precisie": 0.0,
                         "f1": 0.0, "buiten_lijst": [], "gemist": []},
            "f1": 0.0}


def beoordeel(nid, antwoord, json_modus):
    mf = meetfout.meetfout(antwoord)
    item = {"id": nid, "meetfout": mf, "content": antwoord.content}
    if mf:
        return item
    obj, reden = haal_json(antwoord.content, json_modus)
    if obj is None:
        item.update({"geldige_json": False, "json_fout": reden, "schema_afwijkingen": 0, **nul_score(nid)})
        return item
    ents, rels, afw = structuur(obj)
    item.update({"geldige_json": True, "json_fout": None, "schema_afwijkingen": afw, **score_notitie(nid, ents, rels)})
    return item


# ================================================================ run

def _som(items, deel, veld):
    return sum(i[deel][veld] for i in items)


def _samenvatting(items):
    g = [i for i in items if not i.get("meetfout")]
    s = {"f1_gemiddeld": stats.gemiddelde([i["f1"] for i in g]),
         "geldige_json": stats.deel(sum(1 for i in g if i["geldige_json"]), len(g)),
         "entiteit_recall": stats.deel(_som(g, "entiteiten", "juist"), _som(g, "entiteiten", "goud")),
         "entiteit_precisie": stats.deel(_som(g, "entiteiten", "juist"), _som(g, "entiteiten", "voorspeld")),
         "entiteit_precisie_mild": stats.deel(_som(g, "entiteiten", "juist"),
                                              _som(g, "entiteiten", "voorspeld") - sum(len(i["entiteiten"]["extra_in_bron"]) for i in g)),
         "type_correct": stats.deel(_som(g, "entiteiten", "type_goed"), _som(g, "entiteiten", "juist")),
         "verzonnen_entiteiten": sum(len(i["entiteiten"]["verzonnen"]) for i in g),
         "extra_entiteiten_in_bron": sum(len(i["entiteiten"]["extra_in_bron"]) for i in g),
         "dubbele_entiteiten": sum(len(i["entiteiten"]["dubbel"]) for i in g),
         "relatie_recall": stats.deel(_som(g, "relaties", "juist"), _som(g, "relaties", "goud")),
         "relatie_precisie": stats.deel(_som(g, "relaties", "juist"), _som(g, "relaties", "voorspeld")),
         "predicaat_buiten_lijst": sum(len(i["relaties"]["buiten_lijst"]) for i in g),
         "f1_entiteiten_gem": stats.gemiddelde([i["entiteiten"]["f1"] for i in g]),
         "f1_relaties_gem": stats.gemiddelde([i["relaties"]["f1"] for i in g]),
         "ongeldige_json": sum(1 for i in g if not i["geldige_json"]),
         "schema_afwijkingen": sum(i["schema_afwijkingen"] for i in g)}
    return s


def run(ctx):
    json_modus = ctx.optie("json_modus", True)
    if isinstance(json_modus, str):
        json_modus = json_modus.strip().lower() not in ("false", "0", "nee", "uit", "no")
    json_modus = bool(json_modus)
    params = {"temperature": float(ctx.optie("temperature", 0.0)), "max_tokens": int(ctx.optie("max_tokens", 4096))}
    extra = {"response_format": {"type": "json_object"}} if json_modus else {}
    runs = 1 if ctx.snel else max(1, int(ctx.runs or 1))
    taken = [(r, nid) for r in range(runs) for nid in NOTITIES]

    def een(taak):
        r, nid = taak
        try:
            a = ctx.chat([{"role": "user", "content": prompt_voor(nid)}], **params, **extra)
        except Exception as e:  # client.chat gooit niet, maar een suite moet robuust zijn
            a = client.Antwoord(fout=f"{type(e).__name__}: {e}")
        try:
            it = beoordeel(nid, a, json_modus)
        except Exception as e:
            it = {"id": nid, "meetfout": "suitefout", "detail": f"{type(e).__name__}: {e}", "content": a.content}
        it["run"] = r
        return it

    items = ctx.parallel(een, taken)
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE,
        samenvatting=_samenvatting(items),
        meetfouten=meetfout.tel(i.get("meetfout") for i in items),
        instellingen={**params, "json_modus": json_modus, "runs": runs},
        items=items)


# ================================================================ schijnserver

def _herken(body):
    u = laatste_gebruikerstekst(body)
    for nid, tekst in NOTITIES.items():
        if tekst.splitlines()[0] in u:
            return nid
    return None


def goud_antwoord(nid):
    g = GOUD["notities"][nid]
    return {"entiteiten": [{"naam": e["naam"], "type": e["type"]} for e in g["entiteiten"]],
            "relaties": [dict(r) for r in g["relaties"]]}


def _json(o):
    return json.dumps(o, ensure_ascii=False)


def _variant(nid, laag):
    """Past een afwijking toe op het gouden antwoord. Geeft een responder-dict."""
    spec = laag.get(nid)
    o = goud_antwoord(nid)
    if spec is None:
        return {"content": _json(o)}
    if spec.get("ruw") is not None:
        return {"content": spec["ruw"]}
    if spec.get("afgekapt"):
        return {"content": "", "reasoning": "Ik loop de notitie door. " * 40, "finish_reason": "length"}
    weg_e = set(spec.get("weg_entiteiten", []))
    o["entiteiten"] = [e for e in o["entiteiten"] if e["naam"] not in weg_e]
    for naam, t in spec.get("type", {}).items():
        for e in o["entiteiten"]:
            if e["naam"] == naam:
                e["type"] = t
    o["entiteiten"] += [{"naam": n, "type": t} for n, t in spec.get("erbij_entiteiten", [])]
    weg_r = [tuple(x) for x in spec.get("weg_relaties", [])]
    o["relaties"] = [r for r in o["relaties"] if (r["subject"], r["predikaat"], r["object"]) not in weg_r]
    o["relaties"] += [{"subject": s, "predikaat": p, "object": ob} for s, p, ob in spec.get("erbij_relaties", [])]
    tekst = _json(o)
    if spec.get("codeblok"):
        tekst = "Hier is de extractie:\n\n```json\n" + json.dumps(o, ensure_ascii=False, indent=1) + "\n```"
    return {"content": tekst}


def maak_responder(laag):
    def responder(body):
        nid = _herken(body)
        if nid is None:
            return {"content": "{}"}
        return _variant(nid, laag)
    return responder


N1, N2, N3, N4, N5 = sorted(NOTITIES)
G = "Gemeente Voorbeeldstad"

FOUTIEF = {
    # 1: geen geldige JSON (enkele aanhalingstekens, tekst eromheen)
    N1: {"ruw": "Hier is het resultaat: {'entiteiten': [{'naam': 'Karim Benali', 'type': 'persoon'}], 'relaties': []}"},
    # 2: verkeerde typen, een verzonnen entiteit en een alias als tweede entiteit
    N2: {"type": {"Woonstichting Thuisgoed": "locatie", "Convenant Wonen en Zorg Oosterhaven": "project"},
         "erbij_entiteiten": [["Zorgkantoor Middenland", "organisatie"], ["de woningcorporatie", "organisatie"]]},
    # 3: richting omgedraaid bij 'vervangt' (fout) en bij 'werkt_samen_met' (mag), predicaat buiten de lijst
    N3: {"weg_relaties": [["Uitvoeringsprogramma Ruimte voor Spelen 2027-2030", "vervangt", "Speelruimteplan 2019-2026"],
                          [G, "werkt_samen_met", "Basisschool De Vlieger"],
                          ["Provincie Middenland", "financiert", "Natuurspeelplaats Tulpenhof"]],
         "erbij_relaties": [["Speelruimteplan 2019-2026", "vervangt", "Uitvoeringsprogramma Ruimte voor Spelen 2027-2030"],
                            ["Basisschool De Vlieger", "werkt_samen_met", G],
                            ["Provincie Middenland", "subsidieert", "Natuurspeelplaats Tulpenhof"]]},
    # 4: drie entiteiten gemist, een redelijk extra item uit de tekst, relaties met aliassen
    N4: {"weg_entiteiten": ["Ondernemingsraad", "Afdeling Informatievoorziening", "Wijkpost Polderzicht"],
         "erbij_entiteiten": [["vakbonden", "organisatie"]],
         "weg_relaties": [["Afdeling Publiekszaken", "vervangt", "Afdeling Burgerzaken"],
                          [G, "financiert", "Reorganisatie Dienstverlening 2027"]],
         "erbij_relaties": [["Publiekszaken", "vervangt", "Burgerzaken"],
                            ["de gemeente", "financiert", "de reorganisatie"]]},
    # 5: afgekapt na lang denken = meetfout
    N5: {"afgekapt": True},
}

VOORBEELD_A = {
    N2: {"erbij_entiteiten": [["de woningcorporatie", "organisatie"]]},
    N3: {"weg_relaties": [["Natuurspeelplaats Tulpenhof", "ligt_in", "Bloemenbuurt"],
                          ["Vernieuwing Speeltuin Weidepark", "ligt_in", "De Weiden"],
                          ["Groen Schoolplein De Vlieger", "ligt_in", "Polderzicht"]]},
    N4: {"type": {"Stadskantoor": "organisatie"}},
    N5: {"erbij_entiteiten": [["graanloods", "locatie"]],
         "weg_relaties": [["Waterschap De Lage Landen", "financiert", "Vernieuwing Kademuur Kanaaloever"]]},
}

VOORBEELD_B = {
    N1: {"codeblok": True},
    N2: {"weg_relaties": [["Woonstichting Thuisgoed", "financiert", "Woonzorgcomplex De Meerval"],
                          [G, "financiert", "Buurtkamer Oosterhaven"]],
         "erbij_relaties": [["Woonzorgcomplex De Meerval", "financiert", "Woonstichting Thuisgoed"],
                            ["Buurtkamer Oosterhaven", "financiert", G]]},
    N3: {"weg_relaties": [["Stichting Speeltuinwerk Voorbeeldstad", "voert_uit", "Vernieuwing Speeltuin Weidepark"]],
         "erbij_relaties": [["Stichting Speeltuinwerk Voorbeeldstad", "beheert", "Vernieuwing Speeltuin Weidepark"]]},
    N4: {"erbij_entiteiten": [["Afdeling Burgerzaken en Klantcontact", "organisatie"]],
         "type": {"Digitale Balie": "regeling", "Programma Dienstverlening Dichtbij": "project"}},
    N5: {"weg_entiteiten": ["Ruud Kamsteeg", "Ayşe Yılmaz", "Karim Benali"],
         "weg_relaties": [["Ruud Kamsteeg", "is_verantwoordelijk_voor", "Woningbouwplan Kadehuizen"],
                          ["Ayşe Yılmaz", "is_verantwoordelijk_voor", "Bodemsanering Kanaaloever"],
                          ["Karim Benali", "is_verantwoordelijk_voor", "Gebiedsontwikkeling Kanaaloever"]]},
}

orakel = maak_responder({})
foutief = maak_responder(FOUTIEF)


def voorbeeld_responders():
    return [("voorbeeldmodel-a", maak_responder(VOORBEELD_A)), ("voorbeeldmodel-b", maak_responder(VOORBEELD_B))]


# ================================================================ zelftest

def zelftest():
    t = Toets()
    mod = sys.modules[__name__]

    # --- data: de gouden lijst past bij de notities
    t.check("data: 5 notities van 400-900 woorden",
            len(NOTITIES) == 5 and all(400 <= len(taal.woorden(x)) <= 900 for x in NOTITIES.values()),
            {k: len(taal.woorden(v)) for k, v in NOTITIES.items()})
    for nid, g in GOUD["notities"].items():
        bron = bron_sleutel(NOTITIES[nid])
        namen = {e["naam"] for e in g["entiteiten"]}
        sleutels = {}
        botsing = []
        for e in g["entiteiten"]:
            for n in [e["naam"]] + e.get("aliassen", []):
                k = sleutel(n)
                if k in sleutels and sleutels[k] != e["naam"]:
                    botsing.append(n)
                sleutels[k] = e["naam"]
        t.check(f"data {nid}: typen en predicaten uit de vaste lijst",
                all(e["type"] in TYPEN for e in g["entiteiten"]) and all(r["predikaat"] in PREDICATEN for r in g["relaties"]))
        t.check(f"data {nid}: relaties verwijzen naar gouden entiteiten",
                all(r["subject"] in namen and r["object"] in namen for r in g["relaties"]))
        t.check(f"data {nid}: elke entiteit staat (als naam of alias) in de tekst",
                all(in_bron(e["naam"], bron) or any(in_bron(a, bron) for a in e.get("aliassen", []))
                    for e in g["entiteiten"]),
                [e["naam"] for e in g["entiteiten"] if not (in_bron(e["naam"], bron) or any(in_bron(a, bron) for a in e.get("aliassen", [])))])
        t.check(f"data {nid}: geen alias die naar twee entiteiten wijst", not botsing, botsing)

    # --- orakel
    r = draai_tegen(mod, orakel)
    s = r["samenvatting"]
    t.check("orakel: F1 = 1 op elke notitie", s["f1_gemiddeld"] == 1.0 and all(i["f1"] == 1.0 for i in r["items"]),
            [(i["id"], i["f1"], i["entiteiten"]["gemist"], i["relaties"]["gemist"]) for i in r["items"] if i["f1"] != 1.0])
    t.check("orakel: alle JSON geldig, alle typen goed", s["geldige_json"] == {"k": 5, "n": 5}
            and s["type_correct"]["k"] == s["type_correct"]["n"])
    t.check("orakel: niets verzonnen, dubbel of buiten de lijst",
            s["verzonnen_entiteiten"] == s["dubbele_entiteiten"] == s["predicaat_buiten_lijst"] == 0)
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])

    # --- foutief
    f = draai_tegen(mod, foutief)
    p = {i["id"]: i for i in f["items"]}
    t.check("fout: ongeldige JSON = 0 voor die notitie, geen meetfout",
            p[N1]["meetfout"] is None and not p[N1]["geldige_json"] and p[N1]["f1"] == 0.0)
    t.check("fout: ongeldige JSON apart geteld", f["samenvatting"]["ongeldige_json"] == 1, f["samenvatting"]["ongeldige_json"])
    e2 = p[N2]["entiteiten"]
    t.check("fout: verkeerd type gevangen", sorted(e2["type_fout"]) == ["Convenant Wonen en Zorg Oosterhaven",
                                                                         "Woonstichting Thuisgoed"], e2["type_fout"])
    t.check("fout: verzonnen entiteit gevangen", e2["verzonnen"] == ["Zorgkantoor Middenland"], e2["verzonnen"])
    t.check("fout: alias als tweede entiteit telt als dubbel", e2["dubbel"] == ["de woningcorporatie"], e2["dubbel"])
    t.check("fout: dubbel en verzonnen drukken de precisie, niet de recall",
            e2["recall"] == 1.0 and e2["precisie"] < 1.0, (e2["recall"], e2["precisie"]))
    r3 = p[N3]["relaties"]
    t.check("fout: omgedraaide richting bij 'vervangt' gevangen",
            "Uitvoeringsprogramma Ruimte voor Spelen 2027-2030 vervangt Speelruimteplan 2019-2026" in r3["gemist"], r3["gemist"])
    t.check("rand: omgedraaide richting bij 'werkt_samen_met' telt als juist",
            not any("Basisschool De Vlieger" in x for x in r3["gemist"]), r3["gemist"])
    t.check("fout: predicaat buiten de lijst gevangen", r3["buiten_lijst"] == ["subsidieert"], r3["buiten_lijst"])
    t.check("fout: relatie-precisie en -recall dalen", r3["juist"] == r3["goud"] - 2 and r3["precisie"] < 1.0, r3)
    e4, r4 = p[N4]["entiteiten"], p[N4]["relaties"]
    t.check("fout: gemiste entiteiten verlagen de recall", e4["recall"] < 1.0 and len(e4["gemist"]) == 3, e4["gemist"])
    t.check("rand: redelijk extra item uit de tekst is 'extra', niet verzonnen",
            e4["extra_in_bron"] == ["vakbonden"] and not e4["verzonnen"] and e4["precisie_mild"] == 1.0
            and e4["precisie"] < 1.0, e4)
    t.check("rand: relaties met aliassen ('Publiekszaken', 'de gemeente') worden herkend", r4["recall"] == 1.0, r4["gemist"])
    t.check("fout: afgekapt = meetfout en telt niet mee", p[N5]["meetfout"] == "afgekapt"
            and f["samenvatting"]["geldige_json"]["n"] == 4 and f["meetfouten"]["totaal"] == 1, f["meetfouten"])
    t.check("fout: gemiddelde F1 onder 1", f["samenvatting"]["f1_gemiddeld"] < 1.0, f["samenvatting"]["f1_gemiddeld"])

    # --- zonder JSON-modus: JSON uit een codeblok halen, en het verzoek zonder response_format
    gezien = []

    def codeblok(body):
        gezien.append(body.get("response_format"))
        nid = _herken(body)
        return {"content": "Hier is de extractie:\n```json\n" + _json(goud_antwoord(nid)) + "\n```\nSucces!"}
    z = draai_tegen(mod, codeblok, opties={"json_modus": False})
    t.check("json_modus=false: JSON uit een codeblok gehaald, F1 = 1", z["samenvatting"]["f1_gemiddeld"] == 1.0,
            z["samenvatting"]["geldige_json"])
    t.check("json_modus=false: geen response_format in het verzoek", gezien and all(x is None for x in gezien), gezien[:2])
    gezien.clear()
    zj = draai_tegen(mod, codeblok)
    t.check("json_modus=true: response_format json_object meegestuurd",
            gezien and all(x == {"type": "json_object"} for x in gezien), gezien[:2])
    t.check("json_modus=true: een codeblok is geen geldige JSON", zj["samenvatting"]["geldige_json"]["k"] == 0)

    # --- randgevallen van normaliseren en matchen
    kaart = aliaskaart(GOUD["notities"][N5])
    t.check("rand: 'Ayse Yilmaz' zonder Turkse letters herkend", zoek_entiteit("Ayse Yilmaz", kaart) == "Ayşe Yılmaz")
    t.check("rand: functie voor de naam en toevoeging na een komma herkend",
            zoek_entiteit("wethouder Karim Benali", kaart) == "Karim Benali"
            and zoek_entiteit("Karim Benali, wethouder Wonen en Ruimte", kaart) == "Karim Benali")
    t.check("rand: afkorting tussen haakjes en lidwoord genegeerd",
            zoek_entiteit("de Ontwikkelcombinatie Kanaaloever (OCK)", kaart) == "Ontwikkelcombinatie Kanaaloever")
    t.check("rand: predicaat met spaties wordt genormaliseerd", norm_predikaat("Werkt samen met") == "werkt_samen_met")
    t.check("rand: JSON-object verplicht (een lijst is ongeldig)", haal_json("[1, 2]", True)[0] is None)
    e, rl, afw = structuur({"entiteiten": [{"naam": "X", "type": "persoon"}, "kapot", {"type": "persoon"}]})
    t.check("rand: ontbrekende sleutel en kapotte elementen tellen als schema-afwijking", len(e) == 1 and afw == 3,
            (len(e), afw))
    return t
