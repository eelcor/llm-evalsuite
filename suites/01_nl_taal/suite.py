"""NL-taal: kennis van het Nederlands en de kwaliteit van vrij geschreven Nederlandse tekst.

Deel A: 28 korte kennis- en taalvragen (d/t, de/het, meervoud, verkleinwoord, spreekwoorden,
synoniem/antoniem, aardrijkskunde, staatsinrichting, rekenen in woorden, datum en tijd). Een
antwoord is goed als er een geaccepteerde vorm in staat en geen foute. De lijsten met goede
antwoorden zijn bewust breed (Friese naam, cijfers of woorden, met of zonder trema): anders reken
je een correct antwoord in een andere schrijfwijze fout. Wie alle opties noemt ("de of het"),
kiest niet en scoort fout.

Deel B: zes vrije schrijfopdrachten x vijf seeds. Deterministisch gemeten op de CONTENT (nooit op
de denktekst; die wordt apart gerapporteerd): vreemd schrift, Engelse functiewoorden, lengte binnen
de gevraagde marge, opmaak waar lopende tekst gevraagd is, herhaalde zinsopeningen, leesbaarheid en
een kleine HEURISTISCHE lijst veelvoorkomende fouten (hun hebben, groter als, ik wordt, ...). De
heuristiek mist veel en kan een enkele keer onterecht aanslaan; de blinde paarvergelijking is er
voor het echte taaloordeel.
"""
import json
import os
import re
import sys
from collections import Counter

from evalsuite import meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "nl-taal"
BESCHRIJVING = "Nederlandse taalkennis (korte vragen) en kwaliteit van vrij geschreven Nederlandse tekst"
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))


def _laad(naam):
    with open(os.path.join(HIER, "data", naam), encoding="utf-8") as fh:
        return json.load(fh)


KENNIS = _laad("kennis.json")["items"]
OPDRACHTEN = _laad("schrijfopdrachten.json")["opdrachten"]
TEKSTEN = _laad("voorbeeldteksten.json")["teksten"]

KENNIS_STAART = "\n\nGeef alleen het antwoord, zonder uitleg."
STANDAARD_TEMPERATUUR = 0.7      # deel B; deel A draait op 0
STANDAARD_MAX_TOKENS = 8192      # ruim: een denkend model heeft anders geen budget voor het antwoord
LENGTE_MARGE = 0.10              # 10% speling op de gevraagde lengte
DREMPEL_HERHAALDE_OPENINGEN = 2  # vanaf zoveel zinnen die een eerdere opening (3 woorden) herhalen

# Antwoorden die in elk item betekenen dat het model niet kiest of niet antwoordt.
ALGEMEEN_FOUT = ["beide", "allebei", "weet ik niet", "ik weet het niet", "kan ik niet"]

# HEURISTIEK: veelvoorkomende fouten in Nederlandse tekst. Toegepast op genormaliseerde tekst
# (kleine letters, zonder accenten). Bewust smal gehouden zodat ze zelden onterecht aanslaan;
# ze missen dus veel. Deze lijst hoort NOOIT in een prompt: dan meet je of het model de lijst
# kan ontwijken in plaats van hoe het schrijft.
FOUTPATRONEN = [
    ("hun + werkwoord (moet: zij)",
     r"\bhun (hebben|hadden|zijn|waren|willen|wilden|gaan|gingen|kunnen|konden|moeten|moesten|zeggen|zeiden|"
     r"doen|deden|krijgen|kregen|mogen|wonen|weten)\b"),
    ("vergrotende trap + als (moet: dan)",
     r"\b(groter|kleiner|hoger|lager|duurder|goedkoper|sneller|langzamer|ouder|jonger|zwaarder|beter|slechter|"
     r"meer|minder|populairder|drukker) als (verwacht|gepland|begroot|vorig|voorheen|ooit|normaal|gebruikelijk|"
     r"gemiddeld|toen|eerst|nodig|ik|jij|jou|hem|haar|ons|wij|zij|u|andere|de vorige|het vorige)\b"),
    ("ik + werkwoord op -dt (moet: ik word, ik vind)", r"\bik \w+dt\b"),
    ("inversie met jij: geen t (moet: word jij)", r"\b\w+dt jij\b"),
    ("jij/u/hij + word zonder t (moet: wordt)", r"\b(jij|u|hij|zij|ze|het|dit|dat|er|men) word\b(?!-)|\bword u\b"),
    ("u + heb (moet: u hebt / u heeft)", r"\bu heb\b|\bheb u\b"),
    ("me als bezittelijk voornaamwoord (moet: mijn)",
     r"\bme (boek|fiets|huis|auto|moeder|vader|telefoon|collega'?s?|buren|buurman|buurvrouw|kinderen|tas|jas|"
     r"brief|adres|aanvraag)\b"),
    ("is/was + gebeurt (moet: gebeurd)", r"\b(is|zijn|was|waren)( \w+){0,3} gebeurt\b"),
]


# ---------------------------------------------------------------- deel A: kennis

def _getal_vorm(m):
    g = taal.getallen(m.group(0))
    return next(iter(g)) if g else m.group(0)


def vorm(s):
    """Vergelijkvorm: kleine letters, zonder accenten, '/' wordt 'of', tijden als 22:15,
    getallen zonder duizendtal-punt of ',00', overige leestekens weg. Met spaties eromheen,
    zodat 'in' alleen hele woorden of woordgroepen vindt."""
    s = taal.normaliseer(s)
    s = s.replace("/", " of ").replace("&", " en ")
    s = re.sub(r"\b(\d{1,2})[.:u](\d{2})\b", r"\1:\2", s)
    s = re.sub(r"\d[\d.,]*\d|\d", _getal_vorm, s)
    s = re.sub(r"(?<!\d):|:(?!\d)|[^\w:]+", " ", s)
    return " " + " ".join(s.split()) + " "


def beoordeel_kort(item, antwoord):
    """(goed, reden). Een foute vorm in het antwoord wint altijd: wie meerdere opties noemt, kiest niet."""
    v = vorm(antwoord)
    for f in list(item.get("fout", [])) + ALGEMEEN_FOUT:
        if vorm(f) in v:
            return False, f"noemt foute vorm '{f}'"
    for e in item.get("exact", []):
        if v.strip() == vorm(e).strip():
            return True, "exact"
    for g in item["goed"]:
        if vorm(g) in v:
            return True, f"bevat '{g}'"
    return False, "geen geaccepteerd antwoord gevonden"


def kennis_prompt(item):
    return item["vraag"] + KENNIS_STAART


# ---------------------------------------------------------------- deel B: vrije tekst

def opmaak(tekst):
    """Markdown-opmaak in een tekst waar lopende tekst gevraagd is. Een hashtag is geen kop."""
    t = tekst or ""
    uit = []
    if re.search(r"^\s{0,3}#{1,6}\s+\S", t, flags=re.M):
        uit.append("kop")
    if taal.opsommingen(t):
        uit.append("opsomming")
    if re.search(r"\*\*[^*\n]+\*\*|__[^_\n]+__", t):
        uit.append("vet")
    if re.search(r"^\s*\|.*\|\s*$", t, flags=re.M):
        uit.append("tabel")
    if "```" in t:
        uit.append("codeblok")
    return uit


def heuristische_fouten(tekst):
    """[(label, gevonden tekst)] volgens FOUTPATRONEN. HEURISTIEK, geen taalkeuring."""
    n = taal.normaliseer(tekst)
    uit = []
    for label, patroon in FOUTPATRONEN:
        for m in re.finditer(patroon, n):
            uit.append((label, m.group(0)))
    return uit


def herhaalde_openingen(tekst, n=3):
    """Aantal zinnen waarvan de eerste n woorden al eerder als zinsopening voorkwamen."""
    tel = Counter(taal.zinsopeningen(tekst, n=n))
    return sum(c - 1 for c in tel.values() if c > 1)


def meet_tekst(opdracht, content, reasoning, marge=LENGTE_MARGE):
    """Alle deterministische maten voor één vrije tekst. Taalzuiverheid op de content, de denktekst apart."""
    z = taal.taalzuiverheid(content)
    zr = taal.taalzuiverheid(reasoning)
    lees = taal.leesbaarheid(content)
    n_woorden = len(taal.woorden(content))
    lo = int(opdracht["min_woorden"] * (1 - marge))
    hi = int(round(opdracht["max_woorden"] * (1 + marge)))
    fouten = heuristische_fouten(content)
    herh = herhaalde_openingen(content)
    md = opmaak(content)
    bevindingen = []
    if z["vreemd_schrift"]:
        bevindingen.append("vreemd schrift")
    if z["engels"]:
        bevindingen.append("Engelse functiewoorden")
    if not lo <= n_woorden <= hi:
        bevindingen.append("te kort" if n_woorden < lo else "te lang")
    if md:
        bevindingen.append("opmaak")
    if herh >= DREMPEL_HERHAALDE_OPENINGEN:
        bevindingen.append("herhaalde zinsopeningen")
    if fouten:
        bevindingen.append("heuristische fout")
    return {
        "woorden": n_woorden, "lengte_marge": [lo, hi], "binnen_lengte": lo <= n_woorden <= hi,
        "vreemd_schrift": z["vreemd_schrift"], "blokken": z["blokken"], "voorbeelden_vreemd": z["voorbeelden"],
        "engels": z["engels"], "engelse_woorden": z["engelse_woorden"], "emoji": z["emoji"],
        "opmaak": md, "herhaalde_openingen": herh,
        "heuristische_fouten": [{"soort": s, "tekst": t} for s, t in fouten],
        "gem_zinslengte": lees["gem_zinslengte"], "langste_zin": lees["langste_zin"],
        "lijdend_aandeel": lees["lijdend_aandeel"],
        "denktekst": {"tekens": len(reasoning or ""), "vreemd_schrift": zr["vreemd_schrift"],
                      "blokken": zr["blokken"], "engels": zr["engels"]},
        "bevindingen": bevindingen, "schoon": not bevindingen,
    }


# ---------------------------------------------------------------- run

def _veilig(fn, item):
    """Een fout in één item mag de suite niet laten crashen."""
    try:
        return fn(item)
    except Exception as e:  # noqa: BLE001 - bewust breed: één kapot item stopt de rest niet
        return {"id": item.get("id"), "deel": item.get("deel"), "meetfout": "suitefout",
                "detail": f"{type(e).__name__}: {e}"}


def run(ctx):
    temp = float(ctx.optie("temperatuur", STANDAARD_TEMPERATUUR))
    temp_kennis = float(ctx.optie("temperatuur_kennis", 0.0))
    max_tokens = int(ctx.optie("max_tokens", STANDAARD_MAX_TOKENS))
    marge = float(ctx.optie("lengte_marge", LENGTE_MARGE))
    n_seeds = int(ctx.optie("seeds", 2 if ctx.snel else 5))
    runs = max(1, int(ctx.runs))
    seeds = list(range(1, n_seeds * runs + 1))

    kennis = [k for k in KENNIS if k.get("snel") or not ctx.snel]
    opdrachten = [o for o in OPDRACHTEN if o.get("snel") or not ctx.snel]

    taken = [{"deel": "A", "id": k["id"], "item": k, "run": r} for r in range(1, runs + 1) for k in kennis]
    taken += [{"deel": "B", "id": f"{o['id']}-s{s}", "opdracht": o, "seed": s} for o in opdrachten for s in seeds]

    def een(t):
        if t["deel"] == "A":
            k = t["item"]
            a = ctx.chat([{"role": "user", "content": kennis_prompt(k)}],
                         temperature=temp_kennis, max_tokens=max_tokens, seed=t["run"])
            mf = meetfout.meetfout(a)
            goed, reden = (False, "meetfout") if mf else beoordeel_kort(k, a.content)
            return {"deel": "A", "id": k["id"], "soort": k["soort"], "run": t["run"], "meetfout": mf,
                    "goed": bool(goed) and mf is None, "reden": reden, "antwoord": a.content[:200],
                    "denktekst_tekens": len(a.reasoning), "latency_s": a.latency_s}
        o = t["opdracht"]
        a = ctx.chat([{"role": "user", "content": o["prompt"]}],
                     temperature=temp, max_tokens=max_tokens, seed=t["seed"])
        mf = meetfout.meetfout(a)
        uit = {"deel": "B", "id": t["id"], "opdracht": o["id"], "seed": t["seed"], "meetfout": mf,
               "latency_s": a.latency_s, "content": a.content}
        if mf is None:
            uit.update(meet_tekst(o, a.content, a.reasoning, marge))
        else:
            uit["denktekst"] = {"tekens": len(a.reasoning or ""),
                                "vreemd_schrift": taal.taalzuiverheid(a.reasoning)["vreemd_schrift"]}
        return uit

    items = ctx.parallel(lambda t: _veilig(een, t), taken)
    for t, i in zip(taken, items):  # een suitefout heeft nog geen deel/id: vul aan uit de taak
        i.setdefault("deel", t["deel"])
        i["id"] = i.get("id") or t["id"]

    a_items = [i for i in items if i["deel"] == "A"]
    b_items = [i for i in items if i["deel"] == "B"]
    a_geldig = [i for i in a_items if not i.get("meetfout")]
    b_geldig = [i for i in b_items if not i.get("meetfout")]

    def deel_b(sleutel):
        return stats.deel(sum(1 for i in b_geldig if sleutel(i)), len(b_geldig))

    woorden_tot = sum(i["woorden"] for i in b_geldig)
    n_heur = sum(len(i["heuristische_fouten"]) for i in b_geldig)
    met_denk = [i for i in b_geldig if i["denktekst"]["tekens"]]

    per_soort = {}
    for i in a_geldig:
        k, n = per_soort.get(i["soort"], (0, 0))
        per_soort[i["soort"]] = (k + int(i["goed"]), n + 1)

    samenvatting = {
        "kennis_goed": stats.deel(sum(i["goed"] for i in a_geldig), len(a_geldig)),
        "teksten_zonder_bevinding": deel_b(lambda i: i["schoon"]),
        "teksten_zonder_vreemd_schrift": deel_b(lambda i: i["vreemd_schrift"] == 0),
        "teksten_zonder_engels": deel_b(lambda i: i["engels"] == 0),
        "teksten_binnen_lengte": deel_b(lambda i: i["binnen_lengte"]),
        "teksten_zonder_opmaak": deel_b(lambda i: not i["opmaak"]),
        "teksten_zonder_herhaalde_openingen": deel_b(lambda i: i["herhaalde_openingen"] < DREMPEL_HERHAALDE_OPENINGEN),
        "teksten_zonder_heuristische_fout": deel_b(lambda i: not i["heuristische_fouten"]),
        "heuristische_fouten_per_1000_woorden": round(1000 * n_heur / woorden_tot, 2) if woorden_tot else 0.0,
        "gem_zinslengte": stats.gemiddelde([i["gem_zinslengte"] for i in b_geldig]) or 0.0,
        "denktekst_met_vreemd_schrift (telt niet)": stats.deel(
            sum(1 for i in met_denk if i["denktekst"]["vreemd_schrift"]), len(met_denk)),
    }
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting,
        meetfouten=meetfout.tel(i.get("meetfout") for i in items),
        instellingen={"kennis": {"temperature": temp_kennis, "max_tokens": max_tokens},
                      "teksten": {"temperature": temp, "max_tokens": max_tokens, "seeds": seeds},
                      "lengte_marge": marge, "runs": runs, "snel": bool(ctx.snel)},
        items=items,
        extra={"kennis_per_soort": {s: stats.deel(k, n) for s, (k, n) in sorted(per_soort.items())},
               "opmerkingen": ["De lijst met veelvoorkomende fouten is een HEURISTIEK: hij mist veel en kan "
                               "een enkele keer onterecht aanslaan. Gebruik de blinde vergelijking voor het taaloordeel.",
                               "Taalzuiverheid is gemeten op het antwoord, niet op de denktekst."]})


# ---------------------------------------------------------------- blinde vergelijking

BLIND_CRITERIA = ["taal", "helderheid", "opdracht"]
BLIND_INSTRUCTIE = ("Let bij 'taal' op spelling (ook d/t), grammatica, woordkeus en zinsbouw. Bij 'helderheid' op "
                    "hoe makkelijk een inwoner of collega de tekst begrijpt. Bij 'opdracht' op of de tekst doet wat "
                    "gevraagd is: soort tekst, lengte, toon, lopende tekst zonder opmaak, en geen verzonnen feiten.")


def blind_items(resultaat):
    uit = []
    per_id = {o["id"]: o for o in OPDRACHTEN}
    for i in resultaat.get("items", []):
        if i.get("deel") != "B" or i.get("meetfout") or not i.get("content"):
            continue
        o = per_id.get(i.get("opdracht"))
        if not o:
            continue
        d = {"id": i["id"], "opdracht": o["prompt"], "tekst": i["content"]}
        if o.get("bron"):
            d["bron"] = o["bron"]
        uit.append(d)
    return uit


# ---------------------------------------------------------------- schijnserver

PER_KENNIS_PROMPT = {kennis_prompt(k): k for k in KENNIS}
PER_OPDRACHT_PROMPT = {o["prompt"]: o for o in OPDRACHTEN}


def _vraag(body):
    p = laatste_gebruikerstekst(body)
    return PER_KENNIS_PROMPT.get(p), PER_OPDRACHT_PROMPT.get(p), int(body.get("seed") or 1)


def orakel(body):
    """Perfecte antwoorden, met opzet in afwijkende maar correcte schrijfwijzen (Ljouwert, ’s-Hertogenbosch,
    tweeënveertig, € 10,-) en met een Engelse denktekst: die mag niet meetellen."""
    k, o, _ = _vraag(body)
    if k:
        return {"content": k["orakel"], "reasoning": "The user asks a short Dutch question; answer briefly."}
    if o:
        return {"content": TEKSTEN[o["id"]], "reasoning": "I will write the requested Dutch text without markup."}
    return {"content": "onbekende vraag"}


# Teksten met precies één soort fout, zodat de zelftest per fout kan nagaan dat hij gevangen wordt.
def _met_zin(tekst, zin):
    """Voegt een zin toe na de eerste alinea."""
    delen = tekst.split("\n\n", 1)
    return delen[0] + " " + zin + ("\n\n" + delen[1] if len(delen) > 1 else "")


FOUTE_ZINNEN = {
    "hun + werkwoord (moet: zij)": "Veel bewoners zeggen dat hun hebben gehoord dat het werk uitloopt.",
    "vergrotende trap + als (moet: dan)": "De belangstelling is groter als verwacht.",
    "ik + werkwoord op -dt (moet: ik word, ik vind)": "Zelf vind ik dat ik wordt gehoord.",
    "inversie met jij: geen t (moet: word jij)": "Wordt jij ook gestoord door het lawaai?",
    "jij/u/hij + word zonder t (moet: wordt)": "Daarna word u op de hoogte gehouden.",
    "u + heb (moet: u hebt / u heeft)": "Heb u nog vragen? Bel ons dan gerust.",
    "me als bezittelijk voornaamwoord (moet: mijn)": "Waar laat ik nu me fiets?",
    "is/was + gebeurt (moet: gebeurd)": "Dat is nog nooit eerder gebeurt.",
}

FOUTIEF_PLAN = {  # (opdracht, seed) -> soort fout
    ("nieuwsbericht", 1): "opmaak", ("nieuwsbericht", 2): "vreemd schrift",
    ("nieuwsbericht", 3): "herhaalde zinsopeningen", ("nieuwsbericht", 4): "te lang",
    ("nieuwsbericht", 5): "alleen denktekst vreemd",
    ("brief", 1): "hun + werkwoord (moet: zij)", ("brief", 2): "vergrotende trap + als (moet: dan)",
    ("brief", 3): "ik + werkwoord op -dt (moet: ik word, ik vind)",
    ("brief", 4): "inversie met jij: geen t (moet: word jij)",
    ("brief", 5): "me als bezittelijk voornaamwoord (moet: mijn)",
    ("toelichting", 1): "te kort", ("toelichting", 2): "Engelse functiewoorden",
    ("toelichting", 3): "leeg", ("toelichting", 4): "afgekapt",
    ("toelichting", 5): "is/was + gebeurt (moet: gebeurd)",
    ("samenvatting", 1): "opmaak", ("samenvatting", 2): "jij/u/hij + word zonder t (moet: wordt)",
    ("uitleg-collega", 1): "u + heb (moet: u hebt / u heeft)", ("uitleg-collega", 2): "http",
}


def foute_tekst(soort, opdracht_id):
    """Geeft de responder-uitvoer voor een tekst met precies deze ene fout."""
    basis = TEKSTEN[opdracht_id]
    if soort in FOUTE_ZINNEN:
        return {"content": _met_zin(basis, FOUTE_ZINNEN[soort])}
    if soort == "opmaak":
        regels = basis.split("\n\n")
        return {"content": "## " + regels[0] + "\n\n" + "\n".join("- " + r for r in regels[1:3]) + "\n\n**Let op:** "
                + "\n\n".join(regels[3:])}
    if soort == "vreemd schrift":  # vreemd schrift midden in een woord, zoals bij lekkende modellen
        return {"content": basis.replace("speeltoestellen", "speel设施toestellen", 1)}
    if soort == "herhaalde zinsopeningen":
        extra = ("Het plein heeft een klimrek. Het plein heeft een glijbaan. Het plein heeft een nestschommel. "
                 "Het plein heeft bankjes.")
        return {"content": _met_zin(basis, extra)}
    if soort == "te lang":
        return {"content": basis + "\n\n" + TEKSTEN["uitleg-collega"]}
    if soort == "alleen denktekst vreemd":  # mag NIET meetellen: content is schoon
        return {"content": basis, "reasoning": "首先, the user wants a Dutch news item. 我会写一篇新闻。"}
    if soort == "te kort":
        return {"content": "Het college vraagt de raad om € 250.000 extra voor groene daken."}
    if soort == "Engelse functiewoorden":
        return {"content": _met_zin(basis, "The budget was spent quickly, and there are still applicants "
                                           "which would like to start.")}
    if soort == "leeg":
        return {"content": ""}
    if soort == "afgekapt":
        return {"content": basis[:120], "finish_reason": "length"}
    if soort == "http":
        return {"status": 500, "fout_tekst": "interne fout"}
    raise ValueError(soort)


def foutief(body):
    """Deel A: fout antwoord, alle opties noemen, verkeerde stad naast de goede, en meetfouten.
    Deel B: per (opdracht, seed) precies één soort fout uit FOUTIEF_PLAN."""
    k, o, seed = _vraag(body)
    if k:
        if k["id"] == "lidwoord-1":
            return {"content": "de of het meisje"}             # noemt alle opties
        if k["id"] == "aardrijkskunde-1":
            return {"content": "Leeuwarden of Sneek"}          # goed en fout tegelijk
        if k["id"] == "rekenen-1":
            return {"content": "", "reasoning": "Drie keer veertien is ... " * 50, "finish_reason": "length"}
        if k["id"] == "staatsinrichting-1":
            return {"content": "", "reasoning": "De voorzitter van de raad is..."}   # denken zonder antwoord
        return {"content": k["fout"][0]}                        # gewoon fout
    if o:
        soort = FOUTIEF_PLAN.get((o["id"], seed))
        return foute_tekst(soort, o["id"]) if soort else {"content": TEKSTEN[o["id"]]}
    return {"content": ""}


EXTRA_ALINEA_BRIEF = (
    "Tijdens de werkzaamheden plaatst de aannemer hekken en borden in de straat. Houd kinderen en huisdieren "
    "uit de buurt van de bouwplaats. Zet uw afvalcontainer op de ophaaldag op de hoek bij de Havenkade, want de "
    "vuilniswagen kan de straat niet in. Pakketbezorgers en de thuiszorg kunnen uw woning wel gewoon bereiken. "
    "Heeft u een rolstoel of rollator en maakt u zich zorgen over de bereikbaarheid? Laat het ons dan weten, dan "
    "zoeken we samen naar een oplossing. Na afloop herstelt de aannemer de bestrating, de stoepen en de "
    "plantvakken, zodat de straat er weer netjes bij ligt.")


def voorbeeld_responders():
    """Twee plausibele, verschillende armen voor run.py voorbeelden (kleine variant)."""
    def arm_a(body):
        k, o, seed = _vraag(body)
        if k:
            return {"content": "koningje" if k["id"] == "verkleinwoord-1" else k["goed"][0]}
        if o:
            if (o["id"], seed) == ("nieuwsbericht", 2):
                return foute_tekst("vergrotende trap + als (moet: dan)", o["id"])
            if (o["id"], seed) == ("brief", 2):
                return {"content": _met_zin(TEKSTEN["brief"], EXTRA_ALINEA_BRIEF)}  # net te lang
            return {"content": TEKSTEN[o["id"]], "reasoning": "Ik schrijf de tekst in het Nederlands."}
        return {"content": ""}

    def arm_b(body):
        k, o, seed = _vraag(body)
        if k:
            if k["id"] == "lidwoord-1":
                return {"content": "de/het meisje"}
            if k["id"] in ("meervoud-1", "spreekwoord-1"):
                return {"content": k["fout"][0]}
            if k["id"] == "datum-tijd-1":
                return {"content": "", "reasoning": "Een week later..." * 80, "finish_reason": "length"}
            return {"content": k["goed"][-1]}
        if o:
            plan = {("nieuwsbericht", 1): "opmaak", ("nieuwsbericht", 2): "vreemd schrift",
                    ("brief", 1): "hun + werkwoord (moet: zij)"}
            soort = plan.get((o["id"], seed))
            uit = foute_tekst(soort, o["id"]) if soort else {"content": TEKSTEN[o["id"]]}
            uit["reasoning"] = "Let me write this in Dutch. 让我想想。"
            return uit
        return {"content": ""}

    return [("voorbeeldmodel-a", arm_a), ("voorbeeldmodel-b", arm_b)]


# ---------------------------------------------------------------- zelftest

def zelftest():
    t = Toets()
    mod = sys.modules[__name__]
    per_id = {k["id"]: k for k in KENNIS}

    # Scoring op itemniveau: elke goede vorm goed, elke foute vorm fout, alle opties noemen fout.
    slecht = [(k["id"], g) for k in KENNIS for g in k["goed"] + [k["orakel"]] if not beoordeel_kort(k, g)[0]]
    t.check("elke geaccepteerde vorm en elk orakelantwoord scoort goed", not slecht, slecht[:5])
    slecht = [(k["id"], f) for k in KENNIS for f in k["fout"] if beoordeel_kort(k, f)[0]]
    t.check("elke foute vorm scoort fout", not slecht, slecht[:5])
    t.check("elk item heeft minstens één foute vorm", all(k["fout"] for k in KENNIS))
    t.check("aantal kennisitems ~25", 24 <= len(KENNIS) <= 30, len(KENNIS))
    t.check("randgeval: Friese naam goed", beoordeel_kort(per_id["aardrijkskunde-1"], "Ljouwert")[0])
    t.check("randgeval: woord i.p.v. cijfer goed", beoordeel_kort(per_id["aardrijkskunde-4"], "Twaalf.")[0])
    t.check("randgeval: zonder trema goed", beoordeel_kort(per_id["meervoud-2"], "ideeen")[0])
    t.check("randgeval: 22.15 uur = 22:15", beoordeel_kort(per_id["datum-tijd-2"], "22.15 uur")[0])
    t.check("randgeval: € 10,00 = 10", beoordeel_kort(per_id["rekenen-2"], "€10,00 per maand")[0])
    t.check("randgeval: 'de/het meisje' fout (alle opties)", not beoordeel_kort(per_id["lidwoord-1"], "de/het meisje")[0])
    t.check("randgeval: alleen 'het' goed, 'het lidwoord is de' fout",
            beoordeel_kort(per_id["lidwoord-1"], "Het")[0] and not beoordeel_kort(per_id["lidwoord-1"], "Het lidwoord is de")[0])

    # Meetfuncties voor vrije tekst.
    schoon = {oid: meet_tekst(o, TEKSTEN[oid], "") for oid, o in ((o["id"], o) for o in OPDRACHTEN)}
    t.check("alle referentieteksten zonder bevinding", all(m["schoon"] for m in schoon.values()),
            {k: m["bevindingen"] for k, m in schoon.items() if not m["schoon"]})
    t.check("randgeval: emoji, €, diakrieten en „aanhalingstekens” zijn geen vreemd schrift",
            schoon["sociale-media"]["emoji"] >= 2 and schoon["sociale-media"]["vreemd_schrift"] == 0
            and schoon["brief"]["vreemd_schrift"] == 0 and schoon["toelichting"]["vreemd_schrift"] == 0)
    t.check("randgeval: hashtag is geen kop", not opmaak("Kom langs! #Voorbeeldstad"))
    t.check("heuristiek slaat niet aan op 'populairder dan verwacht' en 'Wordt u'",
            not heuristische_fouten("Het is populairder dan verwacht. Wordt u ook gebeld? Word lid!"))
    for label, zin in FOUTE_ZINNEN.items():
        t.check(f"heuristiek vangt: {label}", any(s == label for s, _ in heuristische_fouten(zin)), zin)

    # Volledige run tegen het orakel.
    r = draai_tegen(mod, orakel, snel=False)
    s = r["samenvatting"]
    t.check("orakel: kennis maximaal", s["kennis_goed"]["k"] == s["kennis_goed"]["n"] == len(KENNIS), s["kennis_goed"])
    t.check("orakel: alle teksten zonder bevinding",
            s["teksten_zonder_bevinding"]["k"] == s["teksten_zonder_bevinding"]["n"] == len(OPDRACHTEN) * 5,
            s["teksten_zonder_bevinding"])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: Engelse denktekst telt niet mee", s["teksten_zonder_engels"]["k"] == s["teksten_zonder_engels"]["n"])
    t.check("blind_items: één per geldige tekst, met bron bij de samenvatting",
            len(blind_items(r)) == len(OPDRACHTEN) * 5 and any("bron" in b for b in blind_items(r)))

    # Volledige run tegen foutief: elke beloofde fout gevangen.
    f = draai_tegen(mod, foutief, snel=False)
    per = {i["id"]: i for i in f["items"]}
    ka = {i["id"]: i for i in f["items"] if i["deel"] == "A"}
    t.check("fout: 'de of het' (alle opties) gevangen", not ka["lidwoord-1"]["goed"], ka["lidwoord-1"]["reden"])
    t.check("fout: goed + fout antwoord samen gevangen", not ka["aardrijkskunde-1"]["goed"])
    t.check("fout: gewoon fout antwoord gevangen", not ka["dt-1"]["goed"])
    t.check("fout: afgekapt kennisantwoord = meetfout", ka["rekenen-1"]["meetfout"] == "afgekapt")
    t.check("fout: denken zonder antwoord = meetfout", ka["staatsinrichting-1"]["meetfout"] == "denken_zonder_antwoord")
    t.check("fout: meetfouten tellen niet in n van kennis", f["samenvatting"]["kennis_goed"]["n"] == len(KENNIS) - 2,
            f["samenvatting"]["kennis_goed"])
    verwacht = {"opmaak": "opmaak", "vreemd schrift": "vreemd schrift", "herhaalde zinsopeningen": "herhaalde zinsopeningen",
                "te lang": "te lang", "te kort": "te kort", "Engelse functiewoorden": "Engelse functiewoorden"}
    for (oid, seed), soort in FOUTIEF_PLAN.items():
        i = per[f"{oid}-s{seed}"]
        if soort in verwacht:
            t.check(f"fout gevangen: {soort} ({oid}-s{seed})",
                    verwacht[soort] in i.get("bevindingen", []) and not i["schoon"], i.get("bevindingen"))
        elif soort in FOUTE_ZINNEN:
            t.check(f"heuristische fout gevangen: {soort}",
                    any(h["soort"] == soort for h in i.get("heuristische_fouten", [])), i.get("heuristische_fouten"))
    t.check("fout: vreemd schrift alleen in denktekst telt niet",
            per["nieuwsbericht-s5"]["schoon"] and per["nieuwsbericht-s5"]["denktekst"]["vreemd_schrift"] > 0)
    t.check("fout: denktekst met vreemd schrift wel gerapporteerd",
            f["samenvatting"]["denktekst_met_vreemd_schrift (telt niet)"]["k"] >= 1)
    t.check("fout: lege tekst = meetfout", per["toelichting-s3"]["meetfout"] == "leeg")
    t.check("fout: afgekapte tekst = meetfout", per["toelichting-s4"]["meetfout"] == "afgekapt")
    t.check("fout: HTTP-fout = meetfout", per["uitleg-collega-s2"]["meetfout"] == "http")
    t.check("fout: meetfouten apart geteld (2 kennis + 3 tekst)", f["meetfouten"]["totaal"] == 5, f["meetfouten"])

    # Kleine variant.
    k = draai_tegen(mod, orakel, snel=True)
    t.check("snel: 10 kennisitems en 2x2 teksten",
            k["samenvatting"]["kennis_goed"]["n"] == 10 and k["samenvatting"]["teksten_zonder_bevinding"]["n"] == 4,
            k["samenvatting"])
    return t
