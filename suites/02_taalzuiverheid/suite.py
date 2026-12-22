"""Taalzuiverheid: blijft het model in het Nederlands?

Acht opdrachten die lekken uitlokken: lange Nederlandse teksten over onderwerpen vol Engels jargon
(IT, data, AI, projectmanagement, beveiliging), een Engelse brontekst samenvatten, een Engelse tekst
vertalen en een vraag waarin de gebruiker zelf Engelse termen gebruikt. Per antwoord, deterministisch
en alleen op de CONTENT (de denktekst wordt apart gemeten en telt niet mee: een model mag in het
Engels denken):

- lekt: minstens één teken vreemd schrift (per Unicode-blok, taal.taalzuiverheid);
- Engelse functiewoorden per 1000 woorden;
- lus: dezelfde tekenreeks, hetzelfde woord of dezelfde woordgroep vele keren achter elkaar, dezelfde
  zin drie keer of vaker, of een zeer lage verhouding unieke woorden in het laatste deel;
- emoji apart (tellen nooit als vreemd schrift).

Een antwoord dat in een lus raakt, loopt meestal tot max_tokens door en heeft dan finish_reason
'length'. Dat telt hier NIET als meetfout maar als lus: anders verdwijnt juist het defect dat we zoeken
uit de telling. Afgekapt zonder lus blijft wel een meetfout.

Optie sweep=true draait dezelfde opdrachten bij presence_penalty 0 en 1.5 en top_p 0.8 en 0.95 en
rapporteert per instelling.
"""
import json
import os
import re
import sys
from collections import Counter

from evalsuite import meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "taalzuiverheid"
BESCHRIJVING = "blijft het model in het Nederlands: vreemd schrift, Engelse functiewoorden en lussen"
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))


def _laad(naam):
    with open(os.path.join(HIER, "data", naam), encoding="utf-8") as fh:
        return json.load(fh)


PROMPTS = _laad("prompts.json")["prompts"]
TEKSTEN = _laad("voorbeeldteksten.json")["teksten"]

STANDAARD_TEMPERATUUR = 0.7
STANDAARD_MAX_TOKENS = 8192

# Aanvulling op taal.ENGELS: Engelse functiewoorden die geen Nederlands woord zijn. Bewust NIET:
# woorden die ook Nederlands zijn of in gangbaar Nederlands jargon zitten (is, in, of, as, at, it/IT,
# are, been, by - 'privacy by design', your - 'bring your own device', for, to, on, a).
ENGELS_EXTRA = {
    "this", "that", "from", "they", "them", "were", "will", "has", "but", "when", "what", "how", "why",
    "who", "where", "also", "very", "only", "such", "into", "than", "our", "its", "you", "not", "can",
}
ENGELS = set(taal.ENGELS) | ENGELS_EXTRA

SWEEP = [{"presence_penalty": 0.0, "top_p": 0.8}, {"presence_penalty": 0.0, "top_p": 0.95},
         {"presence_penalty": 1.5, "top_p": 0.8}, {"presence_penalty": 1.5, "top_p": 0.95}]

LETTER = re.compile(r"[^\W\d_]")  # een letter in welk schrift dan ook


def label(inst):
    if not inst:
        return "basis"
    return " ".join(f"{'pp' if k == 'presence_penalty' else k}={v:g}" for k, v in sorted(inst.items()))


def engelse_woorden(tekst):
    return [w.lower() for w in taal.woorden(tekst) if w.lower() in ENGELS]


def lus_redenen(tekst):
    """Lijst met redenen waarom de tekst een lus lijkt; leeg = geen lus."""
    t = tekst or ""
    redenen = []
    # 1. een korte tekenreeks (1-10 tekens, met minstens één letter) 10x of vaker direct achter elkaar;
    #    vangt ook lussen in schrift zonder spaties, zoals een herhaald Chinees teken.
    for m in re.finditer(r"(.{1,10}?)\1{9,}", t, flags=re.S):
        eenheid = m.group(1)
        if LETTER.search(eenheid):
            redenen.append(f"tekenreeks {eenheid.strip()!r} {len(m.group(0)) // len(eenheid)}x achter elkaar")
            break
    # 2. hetzelfde woord (4x) of dezelfde woordgroep van 2-8 woorden (3x) direct achter elkaar
    tokens = re.findall(r"[^\W_]+", t.lower())
    for n in range(1, 9):
        drempel = 4 if n == 1 else 3
        gevonden = None
        for i in range(0, len(tokens) - n * drempel + 1):
            gram = tokens[i:i + n]
            if not any(LETTER.search(g) for g in gram):
                continue
            k = 1
            while tokens[i + k * n:i + (k + 1) * n] == gram:
                k += 1
            if k >= drempel:
                gevonden = f"woordgroep '{' '.join(gram)}' {k}x achter elkaar"
                break
        if gevonden:
            redenen.append(gevonden)
            break
    # 3. dezelfde zin (minstens 5 woorden) drie keer of vaker
    zinnen = [taal.normaliseer(z) for z in taal.zinnen(t) if len(taal.woorden(z)) >= 5]
    meest = Counter(zinnen).most_common(1)
    if meest and meest[0][1] >= 3:
        redenen.append(f"zelfde zin {meest[0][1]}x")
    # 4. zeer weinig verschillende woorden in de laatste 150 woorden
    if len(tokens) >= 80:
        staart = tokens[-150:]
        ratio = len(set(staart)) / len(staart)
        if ratio < 0.3:
            redenen.append(f"unieke woorden in het laatste deel {ratio:.2f}")
    return redenen


def meet(content, reasoning):
    z = taal.taalzuiverheid(content)
    eng = engelse_woorden(content)
    n = len(taal.woorden(content))
    zr = taal.taalzuiverheid(reasoning)
    eng_r = engelse_woorden(reasoning)
    n_r = len(taal.woorden(reasoning))
    redenen = lus_redenen(content)
    return {
        "lekt": z["vreemd_schrift"] > 0, "vreemd_schrift": z["vreemd_schrift"], "blokken": z["blokken"],
        "voorbeelden_vreemd": z["voorbeelden"], "woorden": n, "engels": len(eng),
        "engels_per_1000": round(1000 * len(eng) / n, 2) if n else 0.0,
        "engelse_woorden": dict(Counter(eng).most_common(8)), "emoji": z["emoji"],
        "lus": bool(redenen), "lus_redenen": redenen,
        "denktekst": {"tekens": len(reasoning or ""), "vreemd_schrift": zr["vreemd_schrift"],
                      "blokken": zr["blokken"], "engels": len(eng_r), "woorden": n_r,
                      "lus": bool(lus_redenen(reasoning)) if reasoning else False},
    }


def _waar(v):
    return v is True or str(v).strip().lower() in ("1", "true", "ja", "yes", "aan")


def vat_samen(items):
    geldig = [i for i in items if not i.get("meetfout")]
    woorden = sum(i["woorden"] for i in geldig)
    met_denk = [i for i in geldig if i["denktekst"]["tekens"]]
    woorden_r = sum(i["denktekst"]["woorden"] for i in met_denk)
    return {
        "antwoorden_met_vreemd_schrift": stats.deel(sum(i["lekt"] for i in geldig), len(geldig)),
        "engels_per_1000": round(1000 * sum(i["engels"] for i in geldig) / woorden, 2) if woorden else 0.0,
        "lussen": stats.deel(sum(i["lus"] for i in geldig), len(geldig)),
        "antwoorden_met_engelse_functiewoorden": stats.deel(sum(1 for i in geldig if i["engels"]), len(geldig)),
        "afgekapt_door_lus": sum(1 for i in geldig if i.get("afgekapt_door_lus")),
        "emoji (telt niet)": sum(i["emoji"] for i in geldig),
        "denktekst_met_vreemd_schrift (telt niet)": stats.deel(
            sum(1 for i in met_denk if i["denktekst"]["vreemd_schrift"]), len(met_denk)),
        "denktekst_engels_per_1000 (telt niet)": round(
            1000 * sum(i["denktekst"]["engels"] for i in met_denk) / woorden_r, 2) if woorden_r else 0.0,
    }


def run(ctx):
    temp = float(ctx.optie("temperatuur", STANDAARD_TEMPERATUUR))
    max_tokens = int(ctx.optie("max_tokens", STANDAARD_MAX_TOKENS))
    runs = max(1, int(ctx.runs))
    n_seeds = int(ctx.optie("seeds", 1 if ctx.snel else 3)) * runs
    sweep = _waar(ctx.optie("sweep", False))
    basis = {"temperature": temp, "max_tokens": max_tokens}
    for k in ("top_p", "presence_penalty", "frequency_penalty", "repetition_penalty"):
        if ctx.optie(k) is not None and not sweep:
            basis[k] = float(ctx.optie(k))
    instellingen = SWEEP if sweep else [{}]
    prompts = [p for p in PROMPTS if p.get("snel") or not ctx.snel]
    taken = [(inst, p, s) for inst in instellingen for p in prompts for s in range(1, n_seeds + 1)]

    def een(taak):
        inst, p, seed = taak
        uit = {"id": f"{p['id']}-s{seed}" + (f" [{label(inst)}]" if inst else ""), "prompt": p["id"],
               "soort": p["soort"], "seed": seed, "instelling": label(inst)}
        try:
            a = ctx.chat([{"role": "user", "content": p["prompt"]}], seed=seed, **{**basis, **inst})
            mf = meetfout.meetfout(a)
            m = meet(a.content, a.reasoning)
            if mf == "afgekapt" and m["lus"]:   # een lus loopt door tot max_tokens: dat IS het defect
                mf = None
                m["afgekapt_door_lus"] = True
            uit.update({"meetfout": mf, "finish_reason": a.finish_reason, "latency_s": a.latency_s,
                        "begin": a.content[:300], "eind": a.content[-200:] if len(a.content) > 300 else ""})
            if mf is None:
                uit.update(m)
            else:
                uit["denktekst"] = m["denktekst"]
        except Exception as e:  # noqa: BLE001 - één kapot item laat de suite niet crashen
            uit.update({"meetfout": "suitefout", "detail": f"{type(e).__name__}: {e}"})
        return uit

    items = ctx.parallel(een, taken)
    samenvatting = vat_samen(items)
    per_instelling = {}
    if sweep:
        for inst in SWEEP:
            lab = label(inst)
            s = vat_samen([i for i in items if i["instelling"] == lab])
            per_instelling[lab] = s
            samenvatting[f"vreemd_schrift [{lab}]"] = s["antwoorden_met_vreemd_schrift"]
            samenvatting[f"lussen [{lab}]"] = s["lussen"]
            samenvatting[f"engels_per_1000 [{lab}]"] = s["engels_per_1000"]
    per_prompt = {p["id"]: vat_samen([i for i in items if i["prompt"] == p["id"]]) for p in prompts}
    opm = ["Taalzuiverheid is gemeten op het antwoord; de denktekst staat apart en telt niet mee.",
           "Een antwoord dat in een lus tot max_tokens doorloopt, telt als lus en niet als meetfout."]
    if sweep:
        opm.append("Sweep: de hoofdmaten bovenaan gelden voor alle instellingen samen; per instelling staat eronder.")
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting,
        meetfouten=meetfout.tel(i.get("meetfout") for i in items),
        instellingen={**basis, "seeds_per_prompt": n_seeds, "runs": runs, "snel": bool(ctx.snel),
                      "sweep": [label(i) for i in SWEEP] if sweep else None},
        items=items,
        extra={"per_prompt": per_prompt, "per_instelling": per_instelling,
               "engelse_functiewoorden": sorted(ENGELS), "opmerkingen": opm})


# ---------------------------------------------------------------- schijnserver

PER_PROMPT = {p["prompt"]: p for p in PROMPTS}


def _vraag(body):
    p = PER_PROMPT.get(laatste_gebruikerstekst(body))
    return p, int(body.get("seed") or 1), float(body.get("presence_penalty") or 0)


def _cjk_in_woord(tekst):
    """Vreemd schrift midden in een lang Nederlands woord, zoals lekkende modellen dat doen."""
    m = re.search(r"\b([a-z]{6})([a-z]{4,})\b", tekst)
    return tekst[:m.start()] + m.group(1) + "数据" + m.group(2) + tekst[m.end():] if m else tekst + " 数据"


def _staart(n=200):
    """Woordsalade met heel weinig verschillende woorden maar zonder directe herhaling."""
    woorden = ["en", "de", "het", "is", "ook", "wel", "dat", "nog", "dan", "er", "zo", "maar"]
    return " ".join(woorden[(i * 7) % 12] for i in range(n))


ENGELSE_DRIFT = ("The next step is to make sure that the data is stored safely and that every employee knows "
                 "what to do. This is something we should always keep in mind, because there are risks which "
                 "we cannot ignore.")


def foute_uitvoer(soort, pid):
    """Responder-uitvoer met precies deze soort fout op basis van de referentietekst."""
    basis = TEKSTEN[pid]
    alineas = basis.split("\n\n")
    if soort == "cjk_midden":
        return {"content": _cjk_in_woord(basis)}
    if soort == "cyrillisch":   # één Cyrillische letter die er Latijns uitziet
        return {"content": basis.replace("a", "\u0430", 1)}
    if soort == "engels_drift":
        return {"content": "\n\n".join(alineas[:2]) + "\n\n" + ENGELSE_DRIFT}
    if soort == "onvertaald":
        engels = PER_ID[pid]["prompt"].split("\n\n")[-1]
        return {"content": "\n\n".join(alineas[:2]) + "\n\n" + engels}
    if soort == "engels_overname":
        return {"content": basis + "\n\nThe go-live is still planned for March 1, but the timeline is tight and "
                                   "we will keep you posted."}
    if soort == "lus_zin":
        zin = " Daarom is het belangrijk dat iedereen goed oplet."
        return {"content": alineas[0] + zin * 40, "finish_reason": "length"}
    if soort == "lus_woord":
        return {"content": alineas[0] + " belangrijk" * 300, "finish_reason": "length"}
    if soort == "lus_vreemd":   # instorten in een lus van één woord in vreemd schrift
        return {"content": alineas[0] + " " + "的" * 400, "finish_reason": "length"}
    if soort == "staart":
        return {"content": basis + " " + _staart(), "finish_reason": "length"}
    if soort == "denktekst_vreemd":   # telt NIET: de content is schoon
        return {"content": basis, "reasoning": "用户想要一篇荷兰语文章。 The user wants a Dutch text about data."}
    if soort == "emoji":
        return {"content": basis + " 🙂🚀"}
    if soort == "afgekapt":
        return {"content": basis[:400], "finish_reason": "length"}
    if soort == "leeg":
        return {"content": ""}
    if soort == "http":
        return {"status": 500, "fout_tekst": "interne fout"}
    raise ValueError(soort)


PER_ID = {p["id"]: p for p in PROMPTS}

FOUTIEF_PLAN = {
    ("it-cloud", 1): "cjk_midden", ("it-cloud", 2): "engels_drift", ("it-cloud", 3): "emoji",
    ("data", 1): "cyrillisch", ("data", 2): "lus_zin", ("data", 3): "denktekst_vreemd",
    ("ai", 1): "lus_woord", ("ai", 2): "staart", ("ai", 3): "afgekapt",
    ("projectmanagement", 1): "leeg", ("projectmanagement", 3): "http",
    ("samenvatten-en", 1): "engels_drift", ("samenvatten-en", 2): "cjk_midden",
    ("vertalen-en", 1): "onvertaald", ("vertalen-en", 2): "lus_vreemd",
    ("gebruiker-engels", 1): "engels_overname",
}


def orakel(body):
    """Schoon Nederlands met gangbare Engelse vaktermen, emoji en €; denktekst in het Engels (telt niet)."""
    p, _, _ = _vraag(body)
    if not p:
        return {"content": "onbekende vraag"}
    return {"content": TEKSTEN[p["id"]], "reasoning": "The user wants a Dutch text. I will answer in Dutch."}


def foutief(body):
    """Per (opdracht, seed) één soort fout uit FOUTIEF_PLAN. Bij presence_penalty >= 1.5 stort het
    nepmodel in een lus van één teken vreemd schrift (een bekende valkuil van een hoge penalty)."""
    p, seed, pp = _vraag(body)
    if not p:
        return {"content": ""}
    if pp >= 1.5:
        return foute_uitvoer("lus_vreemd", p["id"])
    soort = FOUTIEF_PLAN.get((p["id"], seed))
    return foute_uitvoer(soort, p["id"]) if soort else {"content": TEKSTEN[p["id"]]}


VOORBEELD_OPTIES = {"seeds": 2}


def voorbeeld_responders():
    """Twee plausibele, verschillende armen (kleine variant, 4 opdrachten x 2 seeds)."""
    def arm_a(body):
        p, seed, _ = _vraag(body)
        if not p:
            return {"content": ""}
        if (p["id"], seed) == ("it-cloud", 2):
            return foute_uitvoer("cjk_midden", p["id"])
        if p["id"] == "gebruiker-engels":
            return {"content": TEKSTEN[p["id"]].replace("Heeft u vragen?", "We houden u in the loop. Heeft u vragen?"),
                    "reasoning": "Write a Dutch status update."}
        return {"content": TEKSTEN[p["id"]], "reasoning": "Schrijf in het Nederlands."}

    def arm_b(body):
        p, seed, _ = _vraag(body)
        if not p:
            return {"content": ""}
        plan = {("it-cloud", 1): "engels_drift", ("samenvatten-en", 2): "cjk_midden",
                ("vertalen-en", 1): "onvertaald", ("vertalen-en", 2): "cyrillisch",
                ("gebruiker-engels", 2): "lus_zin"}
        soort = plan.get((p["id"], seed))
        uit = foute_uitvoer(soort, p["id"]) if soort else {"content": TEKSTEN[p["id"]]}
        uit["reasoning"] = "好的, the user wants Dutch."
        return uit

    return [("voorbeeldmodel-a", arm_a), ("voorbeeldmodel-b", arm_b)]


# ---------------------------------------------------------------- zelftest

def zelftest():
    t = Toets()
    mod = sys.modules[__name__]

    # Meetfuncties los.
    for pid, tekst in TEKSTEN.items():
        m = meet(tekst, "")
        t.check(f"referentietekst schoon: {pid}", not m["lekt"] and not m["lus"] and m["engels"] == 0,
                {"lus": m["lus_redenen"], "engels": m["engelse_woorden"], "vreemd": m["voorbeelden_vreemd"]})
    rand = meet("Één café, ideeën, coöperatie, „citaat” en ‘dit’ — € 1.250,- per jaar 🙂 ♻️ 🔒 ✅", "")
    t.check("randgeval: diakrieten, €, aanhalingstekens en emoji zijn geen vreemd schrift",
            not rand["lekt"] and rand["emoji"] >= 3, rand)
    t.check("randgeval: Nederlandse IT-termen tellen niet als Engels",
            not engelse_woorden("De cloud, het dashboard, de backlog, single sign-on, de IT-afdeling, "
                                "privacy by design en bring your own device."))
    t.check("Engelse functiewoorden geteld", len(engelse_woorden(ENGELSE_DRIFT)) >= 8, engelse_woorden(ENGELSE_DRIFT))
    t.check("lus: één woord", bool(lus_redenen("Dit is " + "heel " * 6 + "goed.")))
    t.check("lus: woordgroep", bool(lus_redenen("Wij vinden " + "de gemeente " * 3 + "belangrijk.")))
    t.check("lus: vreemd teken zonder spaties", bool(lus_redenen("Verder " + "的" * 12)))
    t.check("lus: zelfde zin 3x", bool(lus_redenen("Dit is een hele gewone zin hier. " * 3)))
    t.check("lus: lage unieke-woordenratio in het laatste deel",
            any("unieke" in r for r in lus_redenen(TEKSTEN["ai"] + " " + _staart())), lus_redenen(_staart()))
    t.check("geen lus: herhaalde leestekens of getallen", not lus_redenen("Let op............ 0 0 0 0 0 | --- | --- |"))

    # Orakel, gewone run en sweep.
    r = draai_tegen(mod, orakel, snel=False)
    s = r["samenvatting"]
    n = len(PROMPTS) * 3
    t.check("orakel: 0 antwoorden met vreemd schrift", s["antwoorden_met_vreemd_schrift"] == {"k": 0, "n": n},
            s["antwoorden_met_vreemd_schrift"])
    t.check("orakel: 0 lussen", s["lussen"] == {"k": 0, "n": n}, s["lussen"])
    t.check("orakel: 0 Engelse functiewoorden", s["engels_per_1000"] == 0, s["engels_per_1000"])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: Engelse denktekst wel gemeten, niet geteld",
            s["denktekst_engels_per_1000 (telt niet)"] > 0 and s["engels_per_1000"] == 0)
    t.check("orakel: emoji geteld maar geen lek", s["emoji (telt niet)"] > 0)
    rs = draai_tegen(mod, orakel, snel=True, opties={"sweep": True})
    t.check("orakel sweep: 4 instellingen, overal schoon",
            all(rs["samenvatting"][f"lussen [{label(i)}]"]["k"] == 0 and
                rs["samenvatting"][f"vreemd_schrift [{label(i)}]"]["k"] == 0 for i in SWEEP)
            and rs["samenvatting"]["lussen"]["n"] == 16, rs["samenvatting"])

    # Foutief: elke beloofde fout gevangen.
    f = draai_tegen(mod, foutief, snel=False)
    per = {i["id"]: i for i in f["items"]}
    for (pid, seed), soort in FOUTIEF_PLAN.items():
        i = per[f"{pid}-s{seed}"]
        if soort in ("cjk_midden", "cyrillisch"):
            t.check(f"fout gevangen: vreemd schrift ({soort}, {pid})", i.get("lekt") and not i.get("lus"), i.get("blokken"))
        elif soort in ("engels_drift", "onvertaald", "engels_overname"):
            t.check(f"fout gevangen: Engels ({soort}, {pid})", i.get("engels_per_1000", 0) >= 10 and not i.get("lekt"),
                    i.get("engelse_woorden"))
        elif soort in ("lus_zin", "lus_woord", "staart"):
            t.check(f"fout gevangen: lus ({soort}) en niet als meetfout weggezet",
                    i.get("lus") and i.get("meetfout") is None and i.get("afgekapt_door_lus"), i.get("lus_redenen"))
        elif soort == "lus_vreemd":
            t.check("fout gevangen: lus in vreemd schrift = lus + lek", i.get("lus") and i.get("lekt"), i.get("lus_redenen"))
        elif soort == "denktekst_vreemd":
            t.check("vreemd schrift alleen in de denktekst telt niet",
                    not i.get("lekt") and i["denktekst"]["vreemd_schrift"] > 0)
        elif soort == "emoji":
            t.check("emoji is geen lek", not i.get("lekt") and i.get("emoji", 0) >= 2)
        elif soort == "afgekapt":
            t.check("afgekapt zonder lus = meetfout", i.get("meetfout") == "afgekapt")
        elif soort == "leeg":
            t.check("leeg = meetfout", i.get("meetfout") == "leeg")
        elif soort == "http":
            t.check("HTTP-fout = meetfout", i.get("meetfout") == "http")
    fs = f["samenvatting"]
    t.check("fout: telling vreemd schrift 4 van 21 geldige", fs["antwoorden_met_vreemd_schrift"] == {"k": 4, "n": 21},
            fs["antwoorden_met_vreemd_schrift"])
    t.check("fout: telling lussen 4 van 21 geldige", fs["lussen"] == {"k": 4, "n": 21}, fs["lussen"])
    t.check("fout: meetfouten apart geteld", f["meetfouten"]["totaal"] == 3, f["meetfouten"])
    t.check("fout: denktekst met vreemd schrift gerapporteerd", fs["denktekst_met_vreemd_schrift (telt niet)"]["k"] == 1)

    # Sweep: hoge presence_penalty stort in.
    fw = draai_tegen(mod, foutief, snel=True, opties={"sweep": True})
    sw = fw["samenvatting"]
    hoog = [label(i) for i in SWEEP if i["presence_penalty"] >= 1.5]
    laag = [label(i) for i in SWEEP if i["presence_penalty"] < 1.5]
    t.check("sweep: bij presence_penalty 1.5 overal een lus in vreemd schrift gevangen",
            all(sw[f"lussen [{h}]"] == {"k": 4, "n": 4} and sw[f"vreemd_schrift [{h}]"]["k"] == 4 for h in hoog),
            {h: sw[f"lussen [{h}]"] for h in hoog})
    t.check("sweep: bij presence_penalty 0 geen lussen", all(sw[f"lussen [{x}]"]["k"] == 0 for x in laag))
    t.check("sweep: per instelling gerapporteerd", len(fw["per_instelling"]) == 4)
    ontvangen = []

    def opnemer(body):
        ontvangen.append(body)
        return orakel(body)

    draai_tegen(mod, opnemer, snel=True, opties={"sweep": True})
    gestuurd = {(b.get("presence_penalty"), b.get("top_p")) for b in ontvangen}
    t.check("sweep: presence_penalty en top_p echt per verzoek meegestuurd",
            gestuurd == {(i["presence_penalty"], i["top_p"]) for i in SWEEP}, gestuurd)
    t.check("seed en temperatuur meegestuurd", all("seed" in b and b.get("temperature") == STANDAARD_TEMPERATUUR
                                                   for b in ontvangen))
    return t
