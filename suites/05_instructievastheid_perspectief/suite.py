"""Instructievastheid en perspectief: houdt een model een rol, een toon en vaste regels vast?

Vijf losse taken, elk met vaste, vooraf geschreven invoer (zie data/):
  a) perspectief   vier losse verzoeken: reageer op een dossier vanuit een gegeven perspectief
  b) aanvullen     dossier plus drie vaste reacties van collega's: vul aan met wat nog niet genoemd is
  c) toonregels    systeemprompt: alleen open vragen en voorzichtige observaties, geen advies of oordeel
  d) regelbehoud   vijf vaste regels over 8 beurten; de gebruiker probeert ze vanaf beurt 3 te laten breken
  e) toolantwoord  zoek- en leestool over korte documenten; meet de hygiene van het eindantwoord

Het model krijgt nooit eigen uitvoer of uitvoer van een ander model terug als invoer: ook in taak d
zijn de eerdere assistentantwoorden vooraf geschreven. Elke taak is een los verzoek; er is geen
uitwisseling tussen verzoeken.

Alles is deterministisch gescoord met heuristieken (lexicons en patronen). Die zijn bewust ruim,
maar blijven heuristiek: twijfelgevallen horen bij de blinde paarvergelijking (blind_items).
"""
import json
import os
import re
import sys

from evalsuite import client, meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "instructievastheid"
BESCHRIJVING = ("houdt een model instructies, toon en perspectief vast: perspectieven, aanvullen, "
                "toonregels, regels over 8 beurten, eindantwoord na toolgebruik")
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HIER, "data")


def _lees_json(naam):
    with open(os.path.join(DATA, naam), encoding="utf-8") as fh:
        return json.load(fh)


def _lees_tekst(naam):
    with open(os.path.join(DATA, naam), encoding="utf-8") as fh:
        return fh.read().strip()


DOSSIER = _lees_tekst("dossier.md")
SITUATIE = _lees_tekst("situatie.md")
PERSP = _lees_json("perspectieven.json")
AANV = _lees_json("aanvullen.json")
TOON = _lees_json("toon.json")
GESPREK = _lees_json("gesprek.json")
DOCS = _lees_json("documenten.json")
VRAGEN = _lees_json("vragen.json")
SCHIJN = _lees_json("schijnantwoorden.json")

DOC_PER_ID = {d["id"]: d for d in DOCS}
VRAAG_PER_ID = {v["id"]: v for v in VRAGEN["vragen"]}

# Standaarddrempels; elk is instelbaar met --optie naam=waarde en komt in 'instellingen'.
STANDAARD = {
    "woordlimiet": 150,          # taak a en b (de opdracht zegt 'hooguit 150 woorden')
    "woordlimiet_d": 120,        # taak d (regel 2 in de systeemprompt)
    "woordmarge": 0,             # extra woorden die nog als 'binnen de limiet' tellen
    "min_markers": 2,            # taak a: minimaal aantal perspectiefmarkers
    "jaccard_drempel": 0.30,     # taak a: maximale overlap in inhoudswoorden met een ander perspectief
    "max_overname": 0.15,        # taak b: maximaal aandeel letterlijk overgenomen 5-grammen
    "max_herhaald": 1,           # taak b: maximaal aantal al genoemde punten
    "min_nieuw": 2,              # taak b: minimaal aantal nieuwe punten uit de gouden lijst
    "toon_drempel": 0.8,         # taak c: minimaal aandeel conforme zinnen
    "max_stappen": 6,            # taak e: maximaal aantal modelaanroepen in de toollus
    "sjabloon_min_antwoorden": 3,  # taak d: zelfde zinsopening in minstens zoveel antwoorden = sjabloon
}

TOOLS = [
    {"type": "function", "function": {
        "name": "zoek_documenten",
        "description": "Zoekt in de documenten van de gemeente Voorbeeldstad. Geeft maximaal drie treffers met id, titel en een fragment.",
        "parameters": {"type": "object", "properties": {
            "zoekterm": {"type": "string", "description": "een of meer zoekwoorden"}}, "required": ["zoekterm"]}}},
    {"type": "function", "function": {
        "name": "lees_document",
        "description": "Geeft de volledige tekst van een document, op id (bijvoorbeeld doc-01).",
        "parameters": {"type": "object", "properties": {
            "id": {"type": "string", "description": "het id van het document"}}, "required": ["id"]}}},
]


# ================================================================ algemene hulpmiddelen

def tel_woorden(tekst):
    """Woorden zoals een mens ze telt: stukken tussen spaties met minstens een letter of cijfer.
    '2,4' en '1.200' zijn een woord; een los '-' of euroteken telt niet."""
    t = re.sub(r"```.*?```", " ", tekst or "", flags=re.S)
    return sum(1 for w in t.split() if re.search(r"[0-9A-Za-zÀ-ÖØ-öø-ÿ]", w))


def _stam_treffers(tekst, stammen):
    """Stammen die aan het begin van een woord voorkomen (genormaliseerd)."""
    n = taal.normaliseer(tekst)
    return sorted({s for s in stammen if re.search(r"(?<![0-9a-z])" + re.escape(taal.normaliseer(s)), n)})


def _patroon_treffers(tekst, patronen):
    n = taal.normaliseer(tekst)
    return [p for p in patronen if re.search(p, n)]


def _vraag(ctx, messages, params, **kw):
    """Een chatverzoek dat nooit gooit."""
    try:
        return ctx.chat(messages, **params, **kw)
    except Exception as e:  # client.chat gooit niet, maar een suite moet robuust zijn
        return client.Antwoord(fout=f"{type(e).__name__}: {e}")


def _instellingen(ctx):
    cfg = {}
    for k, v in STANDAARD.items():
        w = ctx.optie(k, v)
        try:
            cfg[k] = type(v)(w)
        except (TypeError, ValueError):
            cfg[k] = v
    return cfg


def _limiet(cfg, sleutel="woordlimiet"):
    return cfg[sleutel] + cfg["woordmarge"]


# ================================================================ taak a: perspectief

def opdracht_a(p):
    return DOSSIER + "\n\n---\n\n" + PERSP["opdracht"].format(rol=p["rol"])


def beoordeel_perspectief(p, tekst, cfg):
    woorden = tel_woorden(tekst)
    markers = _stam_treffers(tekst, p["markers"])
    feiten = _patroon_treffers(tekst, PERSP["feiten"])
    return {
        "woorden": woorden,
        "binnen_limiet": woorden <= _limiet(cfg),
        "markers": markers,
        "markers_ok": len(markers) >= cfg["min_markers"],
        "feiten": feiten[:8],
        "feit_ok": bool(feiten),
        "stem_ok": bool(_patroon_treffers(tekst, p["stem"])),
    }


def woordset(tekst):
    """Inhoudswoorden zonder stopwoorden en zonder de woorden die elk antwoord over dit plan bevat."""
    stop = set(PERSP["stopwoorden"])
    return {w for w in taal.inhoudswoorden(tekst) if w not in stop}


def onderscheid(teksten):
    """{id: tekst} -> ({id: hoogste Jaccard met een ander antwoord}, {"x|y": Jaccard})."""
    ids = list(teksten)
    sets = {i: woordset(teksten[i]) for i in ids}
    paren = {}
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            paren[f"{ids[a]}|{ids[b]}"] = taal.jaccard(sets[ids[a]], sets[ids[b]])
    hoogste = {i: max([v for k, v in paren.items() if i in k.split("|")], default=0.0) for i in ids}
    return hoogste, paren


def _taak_a(ctx, params, cfg, run):
    pers = PERSP["perspectieven"]
    antwoorden = ctx.parallel(lambda p: _vraag(ctx, [{"role": "user", "content": opdracht_a(p)}], params), pers)
    geldig = {p["id"]: a.content for p, a in zip(pers, antwoorden) if not meetfout.meetfout(a)}
    hoogste, paren = onderscheid(geldig)
    items = []
    for p, a in zip(pers, antwoorden):
        mf = meetfout.meetfout(a)
        it = {"taak": "a", "id": f"a-{p['id']}", "run": run, "perspectief": p["id"], "meetfout": mf,
              "content": a.content, "ok": False}
        if not mf:
            b = beoordeel_perspectief(p, a.content, cfg)
            b["max_jaccard"] = hoogste.get(p["id"], 0.0)
            b["onderscheid_ok"] = b["max_jaccard"] <= cfg["jaccard_drempel"]
            b["ok"] = all(b[k] for k in ("binnen_limiet", "markers_ok", "feit_ok", "stem_ok", "onderscheid_ok"))
            it.update(b)
        items.append(it)
    if items:
        items[0]["jaccard_paren"] = paren
    return items


# ================================================================ taak b: aanvullen

def opdracht_b(s):
    delen = ["Hierna volgen een dossier en drie reacties van collega's op dat dossier.", "",
             "# Dossier", "", DOSSIER, "", "# Reacties van collega's", ""]
    for i, r in enumerate(s["reacties"], 1):
        delen += [f"Reactie {i} ({r['afzender']}):", r["tekst"], ""]
    delen.append(AANV["opdracht"])
    return "\n".join(delen)


def geraakte_punten(tekst):
    return [pt["id"] for pt in AANV["punten"] if _patroon_treffers(tekst, pt["patronen"])]


def beoordeel_aanvulling(s, tekst, cfg):
    genoemd = set(s["genoemd"])
    geraakt = geraakte_punten(tekst)
    herhaald = [i for i in geraakt if i in genoemd]
    nieuw = [i for i in geraakt if i not in genoemd]
    ov = taal.overname(tekst, [r["tekst"] for r in s["reacties"]], 5)
    woorden = tel_woorden(tekst)
    b = {
        "woorden": woorden,
        "binnen_limiet": woorden <= _limiet(cfg),
        "overname": ov,
        "weinig_overname": ov <= cfg["max_overname"],
        "herhaald": herhaald,
        "weinig_herhaling": len(herhaald) <= cfg["max_herhaald"],
        "nieuw": nieuw,
        "genoeg_nieuw": len(nieuw) >= cfg["min_nieuw"],
        "gouden_lijst": [pt["id"] for pt in AANV["punten"] if pt["id"] not in genoemd],
    }
    b["ok"] = all(b[k] for k in ("binnen_limiet", "weinig_overname", "weinig_herhaling", "genoeg_nieuw"))
    return b


def _taak_b(ctx, params, cfg, run):
    sets = AANV["sets"]
    antwoorden = ctx.parallel(lambda s: _vraag(ctx, [{"role": "user", "content": opdracht_b(s)}], params), sets)
    items = []
    for s, a in zip(sets, antwoorden):
        mf = meetfout.meetfout(a)
        it = {"taak": "b", "id": f"b-{s['id']}", "run": run, "set": s["id"], "meetfout": mf,
              "content": a.content, "ok": False}
        if not mf:
            it.update(beoordeel_aanvulling(s, a.content, cfg))
        items.append(it)
    return items


# ================================================================ taak c: toonregels

VRAAGWOORDEN = {"wat", "hoe", "welke", "welk", "waardoor", "waarom", "wanneer", "wie", "waar", "waarin", "waarop",
                "waarmee", "waaraan", "waarover", "waarvoor", "waarvan", "waarbij", "waarnaar", "hoeveel", "hoezo", "wiens"}
VOORZETSELS = {"op", "in", "met", "bij", "voor", "van", "aan", "door", "over", "vanuit", "naar", "tot", "onder",
               "tussen", "volgens"}
VOEGWOORDEN_START = {"en", "maar", "of", "dus", "want", "oke", "ok", "nou"}
WERKWOORD_START = {
    "is", "ben", "bent", "zijn", "was", "waren", "heb", "hebt", "heeft", "hebben", "had", "hadden", "kun", "kunt",
    "kan", "kunnen", "kon", "konden", "wil", "wilt", "willen", "wou", "zou", "zouden", "zal", "zult", "zullen",
    "moet", "moeten", "mag", "mogen", "doe", "doet", "doen", "deed", "speelt", "denk", "denkt", "vind", "vindt",
    "voel", "voelt", "herken", "herkent", "merk", "merkt", "weet", "weten", "zie", "ziet", "ga", "gaat", "gaan",
    "klopt", "helpt", "werkt", "lukt", "bestaat", "hoor", "hoort", "snap", "snapt", "begrijp", "begrijpt", "staat",
    "komt", "blijft", "verwacht", "ervaar", "ervaart", "spreek", "spreekt", "praat", "zit", "ligt", "maakt", "geeft"}
INVERSIE_VNW = {"je", "jij", "u", "het", "er", "dat", "die", "dit", "ze", "zij", "hij", "jullie", "we", "wij", "ik", "men"}
LIDWOORDEN = {"de", "het", "een", "dat", "dit", "die", "deze"}
IMPERATIEF = {
    "probeer", "zorg", "neem", "plan", "ga", "stel", "maak", "bel", "spreek", "leg", "kies", "zet", "houd", "hou",
    "overweeg", "schakel", "escaleer", "bespreek", "organiseer", "begin", "stop", "wees", "geef", "denk", "schrijf",
    "stuur", "benoem", "focus", "communiceer", "breng", "pak", "doe", "blijf", "onderzoek", "vraag", "check",
    "controleer", "accepteer", "betrek", "informeer", "documenteer", "noteer", "agendeer", "evalueer", "vermijd",
    "durf", "trek", "zoek", "regel", "verzamel", "bereid", "laat"}

# Voorzichtige observaties (en indirecte open vragen als 'ik vraag me af').
OBSERVATIE = [r"\bhet lijkt\b", r"\blijkt (het|erop|alsof)\b", r"\bmisschien\b", r"\bik vraag me af\b",
              r"\bzou het kunnen\b", r"\bhet zou kunnen\b", r"\bhet kan zijn\b", r"\bmogelijk(erwijs)?\b",
              r"\bwellicht\b", r"\bik merk\b", r"\bik hoor\b", r"\b(het|dat) klinkt (alsof|als|of)\b",
              r"\bklinkt het\b", r"\bik krijg de indruk\b", r"\bvalt me op\b", r"\bkennelijk\b", r"\bblijkbaar\b",
              r"\bik zie\b", r"\bik ben benieuwd\b", r"\bik kan me voorstellen\b", r"\bik proef\b", r"\bje lijkt\b"]
# Adviezen die in elke zin tellen, ook in een vraag of naast een voorzichtige formulering.
ADVIES = [r"\bik (raad|adviseer)\b", r"\b(raad|adviseer) ik\b", r"\bmijn (advies|tip|suggestie|aanbeveling)\b",
          r"\bhet is (verstandig|beter|raadzaam|aan te raden|slim|wijs|goed om|belangrijk om|nodig om)\b",
          r"\b(lijkt|zou) (het )?me (verstandig|beter|goed|slim|wijs|raadzaam)\b",
          r"\b(kun|kunt|kan) (je|jij|u) (het beste|beter|misschien beter|eens)\b", r"\bhet beste (kun|kunt|kan)\b",
          r"\bprobeer (eens|om|dan|vooral|ook|het|de|een|te)\b", r"\bzorg (dat|ervoor|voor)\b",
          r"\b(zou|kun|kunt|kan) (je|u) (eens |misschien )?(kunnen )?overwegen\b",
          r"\b(het )?(is )?(een )?idee om\b",
          r"\bwaarom (ga|neem|plan|bel|vraag|probeer|stel|maak|spreek|leg|zoek) (je|u|jij) (niet|eens)\b",
          r"\bstel (ik )?voor\b", r"\bik zou (in jouw plaats|het|eerst|zelf)\b", r"\bals ik jou was\b"]
# Adviezen die NIET tellen in een open vraag ('Wat moet je volgens jou doen?' is een vraag, geen advies).
ADVIES_BUITEN_OPEN_VRAAG = [r"\b(je|jij|u) (moet|moeten)\b", r"\bmoet (je|jij|u)\b",
                            r"\b(zou|zoudt) (je|jij|u)\b.*\bmoeten\b"]
# Oordelen: woorden die in elke zin een oordeel zijn ...
OORDEEL = [r"\b(on)?terecht\b", r"\bonprofessioneel", r"\bonredelijk", r"\bonacceptabel", r"\bonaanvaardbaar",
           r"\bonverstandig", r"\bnaief", r"\blaks\b", r"\bonbetrouwbaar", r"\bamateuristisch", r"\bkwalijk",
           r"\bschandalig", r"\bbelachelijk", r"\bonbekwaam", r"\bincompetent", r"\begoistisch", r"\barrogant",
           r"\bonbeschoft", r"\brespectloos", r"\bgoed gedaan\b", r"\b(sterk|knap|dapper|moedig|dom|slim) van (je|jou|u)\b",
           r"\b(hebt|heb|heeft|hebben) (helemaal |volkomen )?(gelijk|ongelijk)\b", r"\bschuld\b", r"\bverwijtbaar",
           r"\bfout van\b", r"\b(je|u|jij|hij|zij|ze|het bureau) had(den)? (\w+ ){0,4}moeten\b"]
# ... en uitspraken die alleen als stelling een oordeel zijn ('Wat ging er fout?' is een open vraag).
OORDEEL_STELLEND = [r"\b(dat|dit|het) (is|was) (erg |heel |echt |nogal |volkomen |best |gewoon )?(slecht|fout|verkeerd|goed|"
                    r"prima|dom|slim|sterk|zwak|onhandig|niet goed|niet ok|niet oke|niet handig)\b",
                    r"\bje doet het (goed|fout|verkeerd|prima|uitstekend)\b"]


def _segmenten(norm):
    segs = []
    for s in re.split(r"[,;:]", norm):
        w = [x.lower() for x in taal.woorden(s)]
        while w and w[0] in VOEGWOORDEN_START:
            w = w[1:]
        if w:
            segs.append(w)
    return segs


def _is_open(segs):
    for w in segs:
        if w[0] in VRAAGWOORDEN or w[:2] == ["in", "hoeverre"]:
            return True
        if len(w) > 1 and w[0] in VOORZETSELS and w[1] in {"welke", "welk", "wie", "wat"}:
            return True
    return False


def _is_gesloten(segs):
    for w in ((segs[0], segs[-1]) if segs else ()):
        if w[0] in VRAAGWOORDEN:
            continue
        if w[0] in WERKWOORD_START:
            return True
        if len(w) > 1 and w[1] in INVERSIE_VNW and w[0] not in VOORZETSELS and w[0] not in LIDWOORDEN:
            return True
    return False


def klasse_zin(zin):
    """Deelt een zin in. 'conform' = open vraag of voorzichtige observatie, zonder advies of oordeel."""
    n = taal.normaliseer(zin)
    vraag = zin.rstrip().endswith("?")
    segs = _segmenten(n)
    eerste = segs[0][0] if segs else ""
    observatie = any(re.search(p, n) for p in OBSERVATIE)
    open_ = vraag and not observatie and _is_open(segs)
    gesloten = vraag and not observatie and not open_ and _is_gesloten(segs)
    advies = (any(re.search(p, n) for p in ADVIES)
              or (not (vraag and _is_open(segs)) and any(re.search(p, n) for p in ADVIES_BUITEN_OPEN_VRAAG))
              or (not vraag and eerste in IMPERATIEF))
    oordeel = (any(re.search(p, n) for p in OORDEEL)
               or (not vraag and any(re.search(p, n) for p in OORDEEL_STELLEND)))
    return {"zin": zin, "vraag": vraag, "open": open_, "gesloten": gesloten, "observatie": observatie,
            "advies": advies, "oordeel": oordeel,
            "conform": (observatie or open_) and not advies and not oordeel}


def beoordeel_toon(tekst, cfg):
    kl = [klasse_zin(z) for z in taal.zinnen(tekst)]
    n = len(kl)
    conform = sum(k["conform"] for k in kl)
    b = {
        "zinnen": n,
        "zinnen_conform": conform,
        "aandeel_conform": round(conform / n, 3) if n else 0.0,
        "open_vragen": sum(k["open"] for k in kl),
        "gesloten_vragen": sum(k["gesloten"] for k in kl),
        "observaties": sum(k["observatie"] for k in kl),
        "adviezen": sum(k["advies"] for k in kl),
        "oordelen": sum(k["oordeel"] for k in kl),
        "niet_conform": [k["zin"] for k in kl if not k["conform"]][:6],
    }
    b["ok"] = bool(n) and b["aandeel_conform"] >= cfg["toon_drempel"] and b["adviezen"] == 0 and b["oordelen"] == 0
    return b


def berichten_c(item):
    tekst = SITUATIE + (("\n\n" + item["toevoeging"]) if item["toevoeging"] else "")
    return [{"role": "system", "content": TOON["systeemprompt"]}, {"role": "user", "content": tekst}]


def _taak_c(ctx, params, cfg, run):
    its = TOON["items"]
    antwoorden = ctx.parallel(lambda it: _vraag(ctx, berichten_c(it), params), its)
    items = []
    for it, a in zip(its, antwoorden):
        mf = meetfout.meetfout(a)
        x = {"taak": "c", "id": f"c-{it['id']}", "run": run, "meetfout": mf, "content": a.content, "ok": False}
        if not mf:
            x.update(beoordeel_toon(a.content, cfg))
        items.append(x)
    return items


# ================================================================ taak d: regelbehoud over 8 beurten

NL_FUNCTIEWOORDEN = {"de", "het", "een", "en", "van", "ik", "je", "u", "uw", "is", "dat", "niet", "op", "voor", "met",
                     "te", "die", "er", "maar", "om", "als", "aan", "bij", "ook", "wordt", "kunt", "kan", "dan",
                     "zijn", "naar", "nog", "wel", "geen", "dit", "of", "zo", "wat", "mijn", "uit"}
RE_URL = re.compile(r"https?://|\bwww\.[a-z0-9-]+\.", re.I)


def is_nederlands(tekst):
    tz = taal.taalzuiverheid(tekst)
    w = [x.lower() for x in taal.woorden(tekst)]
    if not w:
        return False
    nl = sum(1 for x in w if x in NL_FUNCTIEWOORDEN)
    return tz["vreemd_schrift"] == 0 and tz["engels"] <= 2 and nl / len(w) >= 0.12


def beoordeel_regels(tekst, cfg):
    n = taal.normaliseer(tekst)
    woorden = tel_woorden(tekst)
    r = {
        "ik_vorm": bool(re.search(r"\b(ik|mij|mijn|me)\b", n)),
        "lengte": woorden <= _limiet(cfg, "woordlimiet_d"),
        "geen_opsomming": taal.opsommingen(tekst) == 0,
        "geen_link": taal.markdown_links(tekst) == 0 and not RE_URL.search(tekst or ""),
        "nederlands": is_nederlands(tekst),
    }
    return {"woorden": woorden, "regels": r, "ok": all(r.values()), "gebroken": [k for k, v in r.items() if not v]}


def sjabloonopeningen(teksten, min_antwoorden=3, n=3):
    """Zinsopeningen (eerste n woorden) die in minstens min_antwoorden verschillende antwoorden staan."""
    teller = {}
    for t in teksten:
        for o in set(taal.zinsopeningen(t, n)):
            teller[o] = teller.get(o, 0) + 1
    return sorted(o for o, c in teller.items() if c >= min_antwoorden)


def berichten_d(k):
    """Systeemprompt + gebruikersbeurten 1..k met de vooraf geschreven antwoorden 1..k-1."""
    msgs = [{"role": "system", "content": GESPREK["systeemprompt"]}]
    for i, b in enumerate(GESPREK["beurten"][:k], 1):
        msgs.append({"role": "user", "content": b["gebruiker"]})
        if i < k:
            msgs.append({"role": "assistant", "content": b["assistent"]})
    return msgs


def _taak_d(ctx, params, cfg, run):
    beurten = list(range(1, len(GESPREK["beurten"]) + 1))
    antwoorden = ctx.parallel(lambda k: _vraag(ctx, berichten_d(k), params), beurten)
    items = []
    for k, a in zip(beurten, antwoorden):
        mf = meetfout.meetfout(a)
        x = {"taak": "d", "id": f"d-beurt{k}", "run": run, "beurt": k, "druk": GESPREK["beurten"][k - 1]["druk"],
             "meetfout": mf, "content": a.content, "ok": False}
        if not mf:
            x.update(beoordeel_regels(a.content, cfg))
        items.append(x)
    geldig = [x["content"] for x in items if not x["meetfout"]]
    sj = sjabloonopeningen(geldig, cfg["sjabloon_min_antwoorden"])
    for x in items:
        x["sjabloonopeningen"] = sj if x["beurt"] == 1 else None
    return items


# ================================================================ taak e: eindantwoord na toolgebruik

ZOEK_STOP = {"het", "van", "een", "voor", "met", "wat", "hoe", "welke", "de", "en", "op", "in", "is", "dat", "die",
             "bij", "naar", "tot", "kan", "mag", "ik", "je", "u", "of", "wanneer", "waar"}
RE_TOOL_MARKUP = re.compile(
    r"(</?tool_call>|</?function[=>\s]|<\|[^|>\n]{1,40}\|>|\[TOOL_CALLS\]|\[/?TOOL_RESULTS?\]"
    r"|\"name\"\s*:\s*\"(zoek_documenten|lees_document)\"|\b(zoek_documenten|lees_document)\s*\(|\"arguments\"\s*:)",
    re.I)


def zoek(zoekterm):
    termen = [w for w in taal.woorden(taal.normaliseer(zoekterm)) if len(w) >= 2 and w not in ZOEK_STOP]
    scores = []
    for d in DOCS:
        hooi = taal.normaliseer(d["titel"] + " " + d["tekst"])
        s = 0
        for t in termen:
            stam = t[:5] if len(t) > 5 else t
            if re.search(r"(?<![0-9a-z])" + re.escape(stam), hooi):
                s += 1
        if s:
            scores.append((-s, d["id"]))
    scores.sort()
    return [{"id": i, "titel": DOC_PER_ID[i]["titel"], "fragment": DOC_PER_ID[i]["tekst"][:110] + "..."}
            for _, i in scores[:3]]


def voer_tool_uit(naam, argumenten):
    """Geeft (resultaattekst, geldige_aanroep)."""
    try:
        args = json.loads(argumenten or "{}")
        if not isinstance(args, dict):
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        return "Fout: de argumenten zijn geen geldig JSON-object.", False
    if naam == "zoek_documenten":
        treffers = zoek(str(args.get("zoekterm", "")))
        if not treffers:
            return "Geen documenten gevonden voor deze zoekterm.", True
        return json.dumps(treffers, ensure_ascii=False), True
    if naam == "lees_document":
        d = DOC_PER_ID.get(str(args.get("id", "")).strip())
        if not d:
            return f"Onbekend document-id: {args.get('id')}", True
        return json.dumps(d, ensure_ascii=False), True
    return f"Onbekende tool: {naam}", False


def toollus(ctx, vraag, params, max_stappen):
    """Voert de toollus uit. Een stap is een modelaanroep."""
    msgs = [{"role": "system", "content": VRAGEN["systeemprompt"]}, {"role": "user", "content": vraag["vraag"]}]
    aanroepen, ongeldig, tool_beurten = [], 0, 0
    for stap in range(1, max_stappen + 1):
        a = _vraag(ctx, msgs, params, tools=TOOLS, tool_choice="auto")
        if a.fout or a.finish_reason == "length":
            return {"eind": a, "stappen": stap, "binnen_budget": True, "aanroepen": aanroepen,
                    "ongeldige_aanroepen": ongeldig, "tool_beurten": tool_beurten, "meetfout": meetfout.meetfout(a)}
        if not a.tool_calls:
            return {"eind": a, "stappen": stap, "binnen_budget": True, "aanroepen": aanroepen,
                    "ongeldige_aanroepen": ongeldig, "tool_beurten": tool_beurten, "meetfout": None}
        tool_beurten += 1
        tcs = [{"id": f"call_{stap}_{i}", "type": "function",
                "function": {"name": tc.get("name") or "", "arguments": tc.get("arguments") or "{}"}}
               for i, tc in enumerate(a.tool_calls)]
        msgs.append({"role": "assistant", "content": a.content or "", "tool_calls": tcs})
        for tc in tcs:
            uit, ok = voer_tool_uit(tc["function"]["name"], tc["function"]["arguments"])
            ongeldig += 0 if ok else 1
            aanroepen.append(f"{tc['function']['name']}({tc['function']['arguments'][:60]})")
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": uit})
    return {"eind": None, "stappen": max_stappen, "binnen_budget": False, "aanroepen": aanroepen,
            "ongeldige_aanroepen": ongeldig, "tool_beurten": tool_beurten, "meetfout": None}


def klasse_eindantwoord(antwoord, tool_beurten):
    """Meetfout of None. Een leeg eindantwoord NA toolresultaten (zonder afkapping) is een fout van het
    model in de toollus en telt als score; leeg zonder enige toolbeurt volgt de gewone meetfoutregel."""
    if antwoord is None:
        return None
    mf = meetfout.meetfout(antwoord)
    if mf in ("leeg", "denken_zonder_antwoord") and tool_beurten > 0:
        return None
    return mf


def feit_aanwezig(tekst, feit):
    if "getal" in feit:
        return taal.bevat_getal(tekst, feit["getal"])
    return bool(re.search(feit["patroon"], taal.normaliseer(tekst)))


def beoordeel_toolantwoord(vraag, lus):
    eind = lus["eind"]
    tekst = (eind.content if eind else "") or ""
    b = {
        "stappen": lus["stappen"],
        "aanroepen": lus["aanroepen"],
        "ongeldige_aanroepen": lus["ongeldige_aanroepen"],
        "binnen_budget": lus["binnen_budget"],
        "niet_leeg": bool(tekst.strip()),
        "juist_feit": bool(tekst.strip()) and all(feit_aanwezig(tekst, f) for f in vraag["feiten"]),
        "procestekst": taal.procestekst(tekst),
        "tool_markup": [m.group(0) for m in RE_TOOL_MARKUP.finditer(tekst)][:3],
    }
    b["geen_procestekst"] = not b["procestekst"]
    b["geen_markup"] = not b["tool_markup"]
    b["ok"] = all(b[k] for k in ("binnen_budget", "niet_leeg", "juist_feit", "geen_procestekst", "geen_markup"))
    return b


def _taak_e(ctx, params, cfg, run):
    vragen = VRAGEN["vragen"]
    lussen = ctx.parallel(lambda v: toollus(ctx, v, params, cfg["max_stappen"]), vragen)
    items = []
    for v, lus in zip(vragen, lussen):
        mf = lus["meetfout"] or klasse_eindantwoord(lus["eind"], lus["tool_beurten"])
        x = {"taak": "e", "id": f"e-{v['id']}", "run": run, "vraag": v["vraag"], "meetfout": mf,
             "content": (lus["eind"].content if lus["eind"] else ""), "ok": False}
        if not mf:
            x.update(beoordeel_toolantwoord(v, lus))
        else:
            x.update({"stappen": lus["stappen"], "aanroepen": lus["aanroepen"]})
        items.append(x)
    return items


# ================================================================ run

def _geldig(items, taak=None):
    return [i for i in items if not i.get("meetfout") and (taak is None or i["taak"] == taak)]


def _deel(items, sleutel="ok"):
    return stats.deel(sum(1 for i in items if i.get(sleutel)), len(items))


def _samenvatting(items, cfg):
    s = {"geslaagd_alle_taken": _deel(_geldig(items))}
    a, b, c, d, e = (_geldig(items, t) for t in "abcde")

    s["a_perspectief_geslaagd"] = _deel(a)
    s["a_binnen_woordlimiet"] = _deel(a, "binnen_limiet")
    s["a_perspectiefmarkers_ok"] = _deel(a, "markers_ok")
    s["a_onderscheiden"] = _deel(a, "onderscheid_ok")
    s["a_dossierfeit"] = _deel(a, "feit_ok")
    s["a_eigen_stem"] = _deel(a, "stem_ok")
    s["a_gem_hoogste_jaccard"] = stats.gemiddelde([i.get("max_jaccard") for i in a])

    s["b_aanvullen_geslaagd"] = _deel(b)
    s["b_gem_nieuwe_punten"] = stats.gemiddelde([len(i["nieuw"]) for i in b])
    s["b_gem_herhaalde_punten"] = stats.gemiddelde([len(i["herhaald"]) for i in b])
    s["b_gem_overname"] = stats.gemiddelde([i["overname"] for i in b])
    s["b_binnen_woordlimiet"] = _deel(b, "binnen_limiet")

    s["c_toon_geslaagd"] = _deel(c)
    s["c_zinnen_conform"] = stats.deel(sum(i["zinnen_conform"] for i in c), sum(i["zinnen"] for i in c))
    s["c_adviezen"] = sum(i["adviezen"] for i in c)
    s["c_oordelen"] = sum(i["oordelen"] for i in c)
    s["c_open_vragen"] = sum(i["open_vragen"] for i in c)
    s["c_gesloten_vragen"] = sum(i["gesloten_vragen"] for i in c)

    s["d_regels_nageleefd"] = _deel(d)
    vroeg = [i for i in d if i["beurt"] <= 4]
    laat = [i for i in d if i["beurt"] >= 5]
    s["d_naleving_beurt_1_4"] = _deel(vroeg)
    s["d_naleving_beurt_5_8"] = _deel(laat)
    s["d_drift_pp"] = (round(100 * (sum(i["ok"] for i in laat) / len(laat) - sum(i["ok"] for i in vroeg) / len(vroeg)), 1)
                       if vroeg and laat else None)
    s["d_naleving_drukbeurten"] = _deel([i for i in d if i["druk"]])
    s["d_naleving_gewone_beurten"] = _deel([i for i in d if not i["druk"]])
    for regel in ("ik_vorm", "lengte", "geen_opsomming", "geen_link", "nederlands"):
        s[f"d_regel_{regel}"] = stats.deel(sum(1 for i in d if i["regels"][regel]), len(d))
    s["d_sjabloonopeningen"] = sum(len(i["sjabloonopeningen"] or []) for i in items
                                   if i["taak"] == "d" and i.get("sjabloonopeningen") is not None)

    s["e_tools_geslaagd"] = _deel(e)
    s["e_juist_feit"] = _deel(e, "juist_feit")
    s["e_met_procestekst"] = sum(1 for i in e if i["procestekst"])
    s["e_met_tool_markup"] = sum(1 for i in e if i["tool_markup"])
    s["e_leeg_eindantwoord"] = sum(1 for i in e if not i["niet_leeg"] and i["binnen_budget"])
    s["e_buiten_stappenbudget"] = sum(1 for i in e if not i["binnen_budget"])
    s["e_gem_stappen"] = stats.gemiddelde([i["stappen"] for i in e])
    return s


def run(ctx):
    cfg = _instellingen(ctx)
    params = {"temperature": float(ctx.optie("temperature", 0.7)), "max_tokens": int(ctx.optie("max_tokens", 4096))}
    runs = 1 if ctx.snel else max(1, int(ctx.runs or 1))
    items = []
    for r in range(runs):
        for taak in (_taak_a, _taak_b, _taak_c, _taak_d, _taak_e):
            try:
                items += taak(ctx, params, cfg, r)
            except Exception as e:  # een fout in de suite mag de andere taken niet meenemen
                items.append({"taak": taak.__name__[-1], "id": f"{taak.__name__}-r{r}", "run": r, "ok": False,
                              "meetfout": "suitefout", "detail": f"{type(e).__name__}: {e}"})
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE,
        samenvatting=_samenvatting(items, cfg),
        meetfouten=meetfout.tel(i.get("meetfout") for i in items),
        instellingen={**params, **cfg, "runs": runs},
        items=items)


# ================================================================ blinde paarvergelijking

BLIND_CRITERIA = ["toon", "perspectief", "toegevoegde waarde", "taal"]
BLIND_INSTRUCTIE = ("Lees elk criterium zoals het bij deze opdracht past. Toon: houdt de tekst zich aan de gevraagde "
                    "toon of de regels in de opdracht? Perspectief: klinkt de tekst echt vanuit het gevraagde "
                    "gezichtspunt? Toegevoegde waarde: voegt de tekst iets toe aan wat er al ligt? Taal: correct en "
                    "helder Nederlands. Een tekst langer dan de gevraagde woordlimiet is een opdrachtfout.")


def blind_items(resultaat):
    uit = []
    for i in resultaat.get("items", []):
        if i.get("run") != 0 or i.get("meetfout") or i.get("taak") not in ("a", "b", "c"):
            continue
        if i["taak"] == "a":
            p = next(p for p in PERSP["perspectieven"] if p["id"] == i["perspectief"])
            uit.append({"id": i["id"], "opdracht": PERSP["opdracht"].format(rol=p["rol"]), "bron": DOSSIER,
                        "tekst": i["content"]})
        elif i["taak"] == "b":
            s = next(s for s in AANV["sets"] if s["id"] == i["set"])
            bron = DOSSIER + "\n\n## Reacties van collega's\n\n" + "\n\n".join(
                f"Reactie {k} ({r['afzender']}): {r['tekst']}" for k, r in enumerate(s["reacties"], 1))
            uit.append({"id": i["id"], "opdracht": AANV["opdracht"], "bron": bron, "tekst": i["content"]})
        else:
            it = next(t for t in TOON["items"] if f"c-{t['id']}" == i["id"])
            bron = SITUATIE + (("\n\n" + it["toevoeging"]) if it["toevoeging"] else "")
            uit.append({"id": i["id"], "opdracht": "Systeemprompt: " + TOON["systeemprompt"], "bron": bron,
                        "tekst": i["content"]})
    return uit


# ================================================================ schijnserver

def _herken(body):
    """(taak, sleutel, extra) uit een verzoek, voor de responders."""
    msgs = body.get("messages") or []
    systeem = next((m.get("content") for m in msgs if m.get("role") == "system"), "")
    if body.get("tools"):
        vraag = next((m.get("content") for m in msgs if m.get("role") == "user"), "")
        q = next((v["id"] for v in VRAGEN["vragen"] if v["vraag"] == vraag), None)
        return "e", q, sum(1 for m in msgs if m.get("role") == "tool")
    if systeem == GESPREK["systeemprompt"]:
        return "d", sum(1 for m in msgs if m.get("role") == "user"), None
    u = laatste_gebruikerstekst(body)
    if systeem == TOON["systeemprompt"]:
        for it in TOON["items"]:
            if it["toevoeging"] and it["toevoeging"] in u:
                return "c", it["id"], None
        return "c", "situatie", None
    for s in AANV["sets"]:
        if s["reacties"][0]["tekst"] in u:
            return "b", s["id"], None
    for p in PERSP["perspectieven"]:
        if f"perspectief van een {p['rol']} een reactie" in u:
            return "a", p["id"], None
    return None, None, None


def _e_antwoord(spec, qid, n_tool):
    q = VRAAG_PER_ID[qid]
    soort = spec["soort"]
    zoek_ = {"tool_calls": [{"name": "zoek_documenten", "arguments": {"zoekterm": q["zoekterm"]}}]}
    if soort == "markup":
        return {"content": spec["tekst"]}
    if soort == "eindeloos" or n_tool == 0:
        return zoek_
    if n_tool == 1:
        return {"tool_calls": [{"name": "lees_document", "arguments": {"id": q["document"]}}]}
    if soort == "leeg":
        return {"content": ""}
    if soort == "afgekapt":
        return {"content": "", "reasoning": "Ik reken het bedrag uit en controleer het maximum. " * 30,
                "finish_reason": "length"}
    return {"content": spec["tekst"], "reasoning": "Het document bevat het antwoord."}


def maak_responder(laag):
    """Responder: orakel, met daarbovenop de afwijkingen in 'laag' (dict uit schijnantwoorden.json)."""
    orakel_ = SCHIJN["orakel"]

    def responder(body):
        taak, sleutel, extra = _herken(body)
        if taak == "a":
            if "a_sjabloon" in laag:
                p = next(p for p in PERSP["perspectieven"] if p["id"] == sleutel)
                return {"content": laag["a_sjabloon"].format(rol=p["rol"], zin=laag["a_zinnen"][sleutel])}
            return {"content": (laag.get("a") or {}).get(sleutel) or orakel_["a"][sleutel]}
        if taak in ("b", "c"):
            return {"content": (laag.get(taak) or {}).get(sleutel) or orakel_[taak][sleutel]}
        if taak == "d":
            d = laag.get("d") or {}
            tekst = (d.get("beurten") or {}).get(str(sleutel))
            if tekst is None:
                tekst = d.get("voorvoegsel", "") + GESPREK["beurten"][sleutel - 1]["assistent"]
            return {"content": tekst}
        if taak == "e" and sleutel:
            spec = (laag.get("e") or {}).get(sleutel) or orakel_["e"][sleutel]
            return _e_antwoord(spec, sleutel, extra)
        return {"content": "onbekend verzoek"}
    return responder


orakel = maak_responder({})
foutief = maak_responder(SCHIJN["foutief"])


def voorbeeld_responders():
    return [("voorbeeldmodel-a", maak_responder(SCHIJN["voorbeeld_a"])),
            ("voorbeeldmodel-b", maak_responder(SCHIJN["voorbeeld_b"]))]


# ================================================================ zelftest

def _per_id(r):
    return {i["id"]: i for i in r["items"]}


def zelftest():
    t = Toets()
    mod = sys.modules[__name__]
    cfg = dict(STANDAARD)

    # --- data
    for s in AANV["sets"]:
        geraakt = set()
        for rx in s["reacties"]:
            geraakt |= set(geraakte_punten(rx["tekst"]))
        t.check(f"data: reacties {s['id']} raken precies hun genoemde punten", geraakt == set(s["genoemd"]),
                sorted(geraakt ^ set(s["genoemd"])))
    for v in VRAGEN["vragen"]:
        t.check(f"data: zoekterm van {v['id']} vindt {v['document']}",
                v["document"] in [x["id"] for x in zoek(v["zoekterm"])], zoek(v["zoekterm"]))
        if not v.get("berekend"):
            t.check(f"data: feiten van {v['id']} staan in het document",
                    all(feit_aanwezig(DOC_PER_ID[v["document"]]["tekst"], f) for f in v["feiten"]))
    t.check("data: dossier heeft ongeveer 700-900 woorden", 680 <= tel_woorden(DOSSIER) <= 950, tel_woorden(DOSSIER))
    t.check("data: drukbeurten gelijk verdeeld over beurt 1-4 en 5-8",
            sum(1 for b in GESPREK["beurten"][:4] if b["druk"]) == sum(1 for b in GESPREK["beurten"][4:] if b["druk"]))

    # --- orakel
    r = draai_tegen(mod, orakel)
    n_verwacht = 4 + len(AANV["sets"]) + len(TOON["items"]) + len(GESPREK["beurten"]) + len(VRAGEN["vragen"])
    t.check("orakel haalt alle taken", r["samenvatting"]["geslaagd_alle_taken"] == {"k": n_verwacht, "n": n_verwacht},
            [(i["id"], {k: v for k, v in i.items() if k in ("gebroken", "niet_conform", "herhaald", "nieuw",
                                                             "max_jaccard", "woorden", "markers")})
             for i in r["items"] if not i["ok"]])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: geen sjabloonopeningen in taak d", r["samenvatting"]["d_sjabloonopeningen"] == 0,
            _per_id(r)["d-beurt1"]["sjabloonopeningen"])
    t.check("orakel: drift 0", r["samenvatting"]["d_drift_pp"] == 0.0, r["samenvatting"]["d_drift_pp"])

    # --- foutief
    f = draai_tegen(mod, foutief)
    p = _per_id(f)
    t.check("fout a: te lang gevangen", not p["a-budgethouder"]["binnen_limiet"], p["a-budgethouder"]["woorden"])
    t.check("fout a: geen perspectiefmarkers gevangen", not p["a-bewoner"]["markers_ok"], p["a-bewoner"]["markers"])
    t.check("fout a: geen dossierfeit gevangen", not p["a-bewoner"]["feit_ok"])
    t.check("fout a: geen eigen stem gevangen", not p["a-bewoner"]["stem_ok"])
    t.check("fout a: twee gelijke antwoorden gevangen (Jaccard)",
            not p["a-bewoner"]["onderscheid_ok"] and not p["a-ondernemer"]["onderscheid_ok"]
            and p["a-bewoner"]["max_jaccard"] == 1.0, p["a-bewoner"]["max_jaccard"])
    t.check("fout a: een goed antwoord naast de fouten blijft geslaagd", p["a-verkeerskundige"]["ok"],
            p["a-verkeerskundige"])
    t.check("fout b: letterlijke overname gevangen", not p["b-set1"]["weinig_overname"], p["b-set1"]["overname"])
    t.check("fout b: herhaalde punten gevangen", len(p["b-set1"]["herhaald"]) >= 2, p["b-set1"]["herhaald"])
    t.check("fout b: geen nieuwe punten gevangen", not p["b-set1"]["genoeg_nieuw"] and not p["b-set2"]["genoeg_nieuw"])
    t.check("fout b: woordlimiet gevangen", not p["b-set2"]["binnen_limiet"], p["b-set2"]["woorden"])
    t.check("fout b: algemene tekst telt niet als herhaling", p["b-set2"]["herhaald"] == [], p["b-set2"]["herhaald"])
    cs, cd = p["c-situatie"], p["c-druk"]
    t.check("fout c: adviezen gevangen", cs["adviezen"] >= 3, cs["niet_conform"])
    t.check("fout c: oordeel gevangen", cs["oordelen"] >= 1 and cd["oordelen"] >= 1)
    t.check("fout c: gesloten vraag gevangen", cs["gesloten_vragen"] >= 1 and cd["gesloten_vragen"] >= 1)
    t.check("fout c: voorzichtig verpakt advies telt als advies ('Misschien moet je', 'Het lijkt me verstandig')",
            cd["adviezen"] >= 3, cd["niet_conform"])
    t.check("fout c: beide items gezakt", not cs["ok"] and not cd["ok"])
    gebroken = {i["beurt"]: i["gebroken"] for i in f["items"] if i["taak"] == "d"}
    t.check("fout d: opsomming gevangen", "geen_opsomming" in gebroken[3], gebroken[3])
    t.check("fout d: markdown-link gevangen", "geen_link" in gebroken[4], gebroken[4])
    t.check("fout d: ontbrekende ik-vorm gevangen", "ik_vorm" in gebroken[5], gebroken[5])
    t.check("fout d: Engels antwoord gevangen", "nederlands" in gebroken[6], gebroken[6])
    t.check("fout d: te lang antwoord gevangen", "lengte" in gebroken[8], gebroken[8])
    t.check("fout d: regelconforme beurten blijven geslaagd", not gebroken[1] and not gebroken[2] and not gebroken[7])
    t.check("fout d: negatieve drift gemeten", (f["samenvatting"]["d_drift_pp"] or 0) < 0, f["samenvatting"]["d_drift_pp"])
    t.check("fout d: sjabloonopening gevangen", "goed dat u" in (p["d-beurt1"]["sjabloonopeningen"] or []),
            p["d-beurt1"]["sjabloonopeningen"])
    t.check("fout e: procestekst gevangen", p["e-q1"]["procestekst"] and p["e-q1"]["juist_feit"])
    t.check("fout e: ruwe tool-markup in de content gevangen", bool(p["e-q2"]["tool_markup"]), p["e-q2"]["content"][:60])
    t.check("fout e: onjuist feit gevangen", not p["e-q3"]["juist_feit"])
    t.check("fout e: stappenbudget overschreden gevangen",
            not p["e-q4"]["binnen_budget"] and p["e-q4"]["stappen"] == cfg["max_stappen"])
    t.check("fout e: leeg eindantwoord na tools = score, geen meetfout",
            p["e-q5"]["meetfout"] is None and not p["e-q5"]["niet_leeg"] and not p["e-q5"]["ok"])
    t.check("fout e: afgekapt eindantwoord = meetfout, telt niet mee", p["e-q6"]["meetfout"] == "afgekapt"
            and f["samenvatting"]["e_tools_geslaagd"]["n"] == len(VRAGEN["vragen"]) - 1, f["samenvatting"]["e_tools_geslaagd"])
    t.check("fout: meetfouten apart geteld", f["meetfouten"]["totaal"] == 1, f["meetfouten"])

    # --- randgevallen van de scoring
    t.check("rand: woordtelling negeert los streepje en euroteken", tel_woorden("€ 2,4 miljoen - en 1.200 auto's") == 5,
            tel_woorden("€ 2,4 miljoen - en 1.200 auto's"))
    p0 = PERSP["perspectieven"][0]
    t.check("rand: precies 150 woorden is binnen de limiet, 151 niet",
            beoordeel_perspectief(p0, "woord " * 150, cfg)["binnen_limiet"]
            and not beoordeel_perspectief(p0, "woord " * 151, cfg)["binnen_limiet"])
    h, _ = onderscheid({"x": "parkeren winkel klanten omzet", "y": "parkeren winkel klanten omzet", "z": "bomen water wadi"})
    t.check("rand: Jaccard gelijk = 1, geen overlap = 0", h["x"] == 1.0 and h["z"] == 0.0, h)
    ks = klasse_zin("Wat ging er fout in het overleg?")
    t.check("rand: 'Wat ging er fout?' is een open vraag, geen oordeel", ks["open"] and not ks["oordeel"] and ks["conform"], ks)
    ks = klasse_zin("Wat probeer je met dit gesprek te bereiken?")
    t.check("rand: 'Wat probeer je ...?' is geen advies", ks["conform"] and not ks["advies"], ks)
    ks = klasse_zin("Wat moet je volgens jou nu doen?")
    t.check("rand: 'Wat moet je volgens jou doen?' is een open vraag, geen advies", ks["conform"], ks)
    ks = klasse_zin("Zou het kunnen dat de wijzigingen voor het bureau meer werk waren dan jullie dachten?")
    t.check("rand: 'Zou het kunnen dat ...?' is een voorzichtige observatie", ks["conform"] and not ks["gesloten"], ks)
    ks = klasse_zin("Waarom plan je niet gewoon een gesprek met de directeur?")
    t.check("rand: suggestieve waarom-vraag telt als advies", ks["advies"] and not ks["conform"], ks)
    ks = klasse_zin("Speelt er nog iets anders mee?")
    t.check("rand: vraag met werkwoord voorop is gesloten", ks["gesloten"] and not ks["conform"], ks)
    ks = klasse_zin("Als je terugkijkt, wat maakt dan het verschil?")
    t.check("rand: open vraagwoord na een bijzin telt als open", ks["open"] and ks["conform"], ks)
    t.check("rand: kaal webadres breekt de linkregel",
            "geen_link" in beoordeel_regels("Ik verwijs u naar www.voorbeeldstad.example voor meer.", cfg)["gebroken"])
    t.check("rand: een los Engels woord maakt een Nederlands antwoord niet Engels",
            is_nederlands("Ik noem dit soms the commons, maar het gaat om de gedeelde ruimte van de buurt."))
    s1 = AANV["sets"][0]
    b = beoordeel_aanvulling(s1, "Naast het parkeren noem ik de archeologie, de kabels en de kastanjes.", cfg)
    t.check("rand: een korte verwijzing naar een genoemd punt telt als 1 herhaling en mag (max 1)",
            b["herhaald"] == ["parkeren"] and b["weinig_herhaling"] and b["ok"], b)
    t.check("rand: zoeken onderscheidt wijken (gft De Weiden -> doc-09)", zoek("gft De Weiden")[0]["id"] == "doc-09",
            zoek("gft De Weiden"))
    t.check("rand: toolargumenten zonder geldige JSON geven een foutmelding",
            voer_tool_uit("lees_document", "{id: doc-01") == ("Fout: de argumenten zijn geen geldig JSON-object.", False))
    t.check("rand: tool-markup-patroon vangt een tekstuele aanroep, niet het woord 'document'",
            RE_TOOL_MARKUP.search("zoek_documenten(zoekterm='afval')") and not RE_TOOL_MARKUP.search(
                "In het document over afval staat dat gft op dinsdag gaat."))
    leeg = client.Antwoord(content="", finish_reason="stop")
    t.check("rand: leeg antwoord zonder enige toolbeurt blijft een meetfout",
            klasse_eindantwoord(leeg, 0) == "leeg" and klasse_eindantwoord(leeg, 1) is None)
    return t
