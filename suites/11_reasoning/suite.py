"""Effect van denkinstellingen: wat levert extra denken op, en wat kost het?

Zes taken met een deterministisch antwoord (logische puzzel, rekenvraagstuk, roosterpuzzel,
datumredenering, een fictieve regeling met voorwaarden, een strikvraag). Elke taak draait bij
elke denkstand (standaard: uit, low, medium, high). Het antwoord moet eindigen op
'Eindantwoord: ...'; dat wordt ruim gelezen (markdown, euroteken, schrijfwijzen van datums).

Per stand: juistheid, meetfouten (leeg na denken, afgekapt), denktokens, totale tokens en tijd.
Hoe je een denkstand instelt verschilt per server; dat is instelbaar met de optie 'instellingen'.
Weigert de server een stand (HTTP 400), dan heet die 'niet ondersteund': geen score, geen crash.

Daarnaast een demonstratie: de hoogste stand met een krap max_tokens-budget geeft lege
antwoorden. Dat is een meetfout van de opstelling, geen eigenschap van het model.
"""
import json
import os
import re
import sys

from evalsuite import meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "reasoning"
BESCHRIJVING = "effect van denkstanden (uit/low/medium/high) op juistheid, tokens en tijd bij taken met één juist antwoord"
EXCLUSIEF = False
VERSIE = "1"

_HIER = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HIER, "data", "taken.json"), encoding="utf-8") as _fh:
    DATA = json.load(_fh)
TAKEN = DATA["taken"]

STANDAARD_INSTELLINGEN = {
    "uit": {"chat_template_kwargs": {"enable_thinking": False}},
    "low": {"reasoning_effort": "low"},
    "medium": {"reasoning_effort": "medium"},
    "high": {"reasoning_effort": "high"},
}


def prompt_van(taak):
    return f"{taak['vraag']}\n\n{DATA['formaatregel']} ({taak['vorm']})."


# ---------------------------------------------------------------- eindantwoord ruim lezen

RE_EIND = re.compile(r"eind\s*-?\s*antwoord\s*(?:\*\*|__)?\s*[:：=]\s*(.*)", re.I)
MAANDEN = {"januari": 1, "jan": 1, "februari": 2, "feb": 2, "maart": 3, "mrt": 3, "april": 4, "apr": 4,
           "mei": 5, "juni": 6, "jun": 6, "juli": 7, "jul": 7, "augustus": 8, "aug": 8, "september": 9,
           "sep": 9, "sept": 9, "oktober": 10, "okt": 10, "november": 11, "nov": 11, "december": 12, "dec": 12}
RE_DATUM_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
RE_DATUM_NL = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
RE_DATUM_TEKST = re.compile(r"\b(\d{1,2})\s+(" + "|".join(sorted(MAANDEN, key=len, reverse=True)) + r")\.?(?:\s+(\d{4}))?\b", re.I)


def _schoon(s):
    s = re.sub(r"\\boxed\s*\{([^}]*)\}", r"\1", s or "")
    s = re.sub(r"\\text\s*\{([^}]*)\}", r"\1", s)
    return re.sub(r"[*_`$]", "", s).strip()


def eindantwoord(content):
    """(antwoordtekst, formaat_gevolgd). Zonder 'Eindantwoord:' valt het terug op de laatste regel."""
    regels = [r for r in (content or "").splitlines()]
    for idx in range(len(regels) - 1, -1, -1):
        m = RE_EIND.search(regels[idx])
        if m:
            tekst = _schoon(m.group(1))
            if not tekst:  # 'Eindantwoord:' met het antwoord op de volgende regel
                tekst = next((_schoon(r) for r in regels[idx + 1:] if _schoon(r)), "")
            return tekst, True
    rest = [_schoon(r) for r in regels if _schoon(r)]
    return (rest[-1] if rest else ""), False


def _eerste_datum(tekst):
    kandidaten = []
    for m in RE_DATUM_ISO.finditer(tekst):
        kandidaten.append((m.start(), int(m.group(3)), int(m.group(2)), int(m.group(1))))
    for m in RE_DATUM_NL.finditer(tekst):
        kandidaten.append((m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in RE_DATUM_TEKST.finditer(tekst):
        kandidaten.append((m.start(), int(m.group(1)), MAANDEN[m.group(2).lower()], int(m.group(3)) if m.group(3) else None))
    return min(kandidaten)[1:] if kandidaten else None


def is_juist(antwoordtekst, antwoord):
    """Vergelijkt het gelezen eindantwoord met het verwachte antwoord."""
    soort, verwacht = antwoord["type"], antwoord["verwacht"]
    if soort == "getal":
        m = re.search(r"\d[\d.,]*\d|\d", antwoordtekst)
        return bool(m) and taal.getallen(m.group(0)) == {str(verwacht)}
    if soort == "naam":
        norm = taal.normaliseer(antwoordtekst)
        posities = []
        for k in antwoord["kandidaten"]:
            m = re.search(r"(?<!\w)" + re.escape(taal.normaliseer(k)) + r"(?!\w)", norm)
            if m:
                posities.append((m.start(), k))
        return bool(posities) and min(posities)[1] == verwacht
    if soort == "datum":
        d = _eerste_datum(antwoordtekst)
        if not d:
            return False
        j, mnd, dag = (int(x) for x in verwacht.split("-"))
        return d[0] == dag and d[1] == mnd and (d[2] is None or d[2] == j)
    raise ValueError(f"onbekend antwoordtype {soort}")


def denktokens(a):
    """(aantal, bron). Uit usage.completion_tokens_details.reasoning_tokens als de server dat meldt,
    anders een schatting: tekens van de denktekst / 4."""
    details = (a.usage or {}).get("completion_tokens_details") or {}
    rt = details.get("reasoning_tokens") if isinstance(details, dict) else None
    if isinstance(rt, (int, float)) and not isinstance(rt, bool) and (rt > 0 or not (a.reasoning or "").strip()):
        return int(rt), "gemeten"
    return round(len(a.reasoning or "") / 4), "schatting"


# ---------------------------------------------------------------- meten

def _rij(taak, run, a):
    mf = meetfout.meetfout(a, tool_ok=False)  # er zijn geen tools: alleen een toolaanroep is een leeg antwoord
    tekst, formaat = eindantwoord(a.content) if not mf else ("", False)
    dtok, bron = denktokens(a)
    return {
        "taak": taak["id"], "run": run, "meetfout": mf,
        "juist": (is_juist(tekst, taak["antwoord"]) if not mf else None),
        "eindantwoord": tekst[:120], "verwacht": taak["antwoord"]["verwacht"],
        "formaat_gevolgd": formaat if not mf else None,
        "finish_reason": a.finish_reason,
        "leeg_na_denken": not (a.content or "").strip() and bool((a.reasoning or "").strip()),
        "denktokens": dtok, "denktokens_bron": bron,
        "completion_tokens": (a.usage or {}).get("completion_tokens"),
        "totaal_tokens": (a.usage or {}).get("total_tokens"),
        "latency_s": a.latency_s, "http_status": a.http_status,
        "content_einde": (a.content or "")[-200:],
    }


def _instellingen_uit(ctx, opmerkingen):
    inst = ctx.optie("instellingen", STANDAARD_INSTELLINGEN)
    if isinstance(inst, str):
        try:
            inst = json.loads(inst)
        except json.JSONDecodeError:
            inst = None
    if not (isinstance(inst, dict) and inst and all(isinstance(v, dict) for v in inst.values())):
        opmerkingen.append("Optie 'instellingen' is geen object {naam: {extra body-parameters}}; de standaard is gebruikt.")
        inst = STANDAARD_INSTELLINGEN
    return inst


def _bron_label(bronnen):
    b = set(bronnen)
    if not b:
        return "geen"
    if b == {"gemeten"}:
        return "gemeten (usage.reasoning_tokens)"
    if b == {"schatting"}:
        return "schatting (tekens/4)"
    return "gemengd (deels gemeten, deels tekens/4)"


def _per_stand(naam, extra, rijen, status):
    gescoord = [r for r in rijen if not r["meetfout"]]
    return {
        "instelling": naam, "body_extra": extra, "status": status,
        "juistheid": stats.deel(sum(bool(r["juist"]) for r in gescoord), len(gescoord)),
        "formaat_gevolgd": stats.deel(sum(bool(r["formaat_gevolgd"]) for r in gescoord), len(gescoord)),
        "meetfouten": meetfout.tel(r["meetfout"] for r in rijen),
        "leeg_na_denken": sum(r["leeg_na_denken"] for r in rijen),
        "afgekapt": sum(r["finish_reason"] == "length" for r in rijen),
        "denktokens_mediaan": stats.mediaan([r["denktokens"] for r in rijen if not r["http_status"]]),
        "denktokens_bron": _bron_label(r["denktokens_bron"] for r in rijen if not r["http_status"]),
        "completion_tokens_mediaan": stats.mediaan([r["completion_tokens"] for r in rijen]),
        "totaal_tokens_mediaan": stats.mediaan([r["totaal_tokens"] for r in rijen]),
        "latency_mediaan_s": stats.mediaan([r["latency_s"] for r in rijen if not r["http_status"]]),
        "tabel": rijen,
    }


def run(ctx):
    opmerkingen = []
    instellingen = _instellingen_uit(ctx, opmerkingen)
    max_tokens = int(ctx.optie("max_tokens", 16000))
    temperature = float(ctx.optie("temperature", 0.6))
    krap = int(ctx.optie("krap_budget", 512))
    krap_stand = ctx.optie("krap_stand", "high")
    taken = [t for t in TAKEN if t["snel"] or not ctx.snel]
    basis = {"temperature": temperature, "max_tokens": max_tokens}
    if any(k in (ctx.arm.extra or {}) for k in ("chat_template_kwargs", "reasoning_effort", "thinking")):
        opmerkingen.append("Let op: de arm-configuratie zet zelf al een denkinstelling ('extra'). Die kan de standen van "
                           "deze suite overschrijven of aanvullen; haal hem weg voor deze suite.")

    def vraag(taak, extra, params):
        p = dict(params)
        p.update(extra)
        return ctx.chat([{"role": "user", "content": prompt_van(taak)}], **p)

    items, ondersteund = [], []
    for naam, extra in instellingen.items():
        werk = [(t, r) for r in range(ctx.runs) for t in taken]
        eerste = vraag(werk[0][0], extra, basis)  # peiling: weigert de server deze stand?
        if eerste.http_status == 400:
            ctx.log(f"stand {naam}: HTTP 400, niet ondersteund")
            items.append(_per_stand(naam, extra, [_rij(werk[0][0], werk[0][1], eerste)], "niet ondersteund (HTTP 400)"))
            opmerkingen.append(f"Stand '{naam}' gaf HTTP 400: niet ondersteund door deze server of dit chatsjabloon "
                               f"({(eerste.fout or '')[:120]}). Geen score.")
            continue
        rest = ctx.parallel(lambda tr: vraag(tr[0], extra, basis), werk[1:])
        rijen = [_rij(t, r, a) for (t, r), a in zip(werk, [eerste] + rest)]
        items.append(_per_stand(naam, extra, rijen, "ok"))
        ondersteund.append(naam)
        ctx.log(f"stand {naam}: {items[-1]['juistheid']}, meetfouten {items[-1]['meetfouten']['totaal']}")

    # demonstratie: hoge denkstand met krap budget
    krap_item = None
    denkstanden = [n for n in ondersteund if n != "uit"]
    stand = krap_stand if krap_stand in ondersteund else (denkstanden[-1] if denkstanden else None)
    if krap > 0 and stand:
        demo = [t for t in TAKEN if t["snel"]]
        antw = ctx.parallel(lambda t: vraag(t, instellingen[stand], dict(basis, max_tokens=krap)), demo)
        rijen = [_rij(t, 0, a) for t, a in zip(demo, antw)]
        krap_item = _per_stand(f"demonstratie: {stand} met max_tokens {krap}", instellingen[stand], rijen, "demonstratie")
        krap_item["gebruikte_stand"] = stand
        krap_item["leeg"] = stats.deel(sum(not r["http_status"] and not r["content_einde"].strip() for r in rijen),
                                       sum(not r["http_status"] for r in rijen))

    # samenvatting: eerst juistheid per stand (de hoofdmaat), dan meetfouten, denktokens, tijd
    per = {i["instelling"]: i for i in items}
    samenvatting = {}
    for naam in instellingen:
        i = per[naam]
        samenvatting[f"juistheid_{naam}"] = i["juistheid"] if i["status"] == "ok" else i["status"]
    for naam in instellingen:
        if per[naam]["status"] == "ok":
            samenvatting[f"meetfouten_{naam}"] = per[naam]["meetfouten"]["totaal"]
    for naam in instellingen:
        if per[naam]["status"] == "ok":
            samenvatting[f"denktokens_mediaan_{naam}"] = per[naam]["denktokens_mediaan"]
    for naam in instellingen:
        if per[naam]["status"] == "ok":
            samenvatting[f"latency_mediaan_s_{naam}"] = per[naam]["latency_mediaan_s"]
    samenvatting["denktokens_bron"] = _bron_label(r["denktokens_bron"] for i in items if i["status"] == "ok"
                                                  for r in i["tabel"])
    aandelen = {n: per[n]["juistheid"]["k"] / per[n]["juistheid"]["n"] for n in ondersteund if per[n]["juistheid"]["n"]}
    if aandelen:
        beste = max(aandelen.values())
        samenvatting["laagste_stand_gelijk_aan_beste"] = next(n for n in instellingen if aandelen.get(n) == beste)
    if krap_item:
        samenvatting["krap_budget_leeg_demonstratie"] = krap_item["leeg"]

    gescoord = [i for i in items if i["status"] == "ok"]
    if "uit" in per and per["uit"]["status"] == "ok" and (per["uit"]["denktokens_mediaan"] or 0) > 0:
        opmerkingen.append("Bij 'uit' kwam er toch denktekst: deze server negeert die instelling waarschijnlijk.")
    if aandelen:
        opmerkingen.append("laagste_stand_gelijk_aan_beste: de laagste stand met hetzelfde aandeel juist als de beste. "
                           "Bij kleine aantallen zegt een gelijk aandeel weinig; kijk naar de intervallen en herhaal met --runs.")
    if krap_item:
        opmerkingen.append(f"Demonstratie (geen score): stand '{stand}' met max_tokens {krap} gaf "
                           f"{krap_item['leeg']['k']} van {krap_item['leeg']['n']} keer een leeg antwoord. "
                           "Een krap budget meet de opstelling, niet het model.")
    alle_rijen = [r for i in gescoord for r in i["tabel"]]
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting,
        meetfouten=meetfout.tel(r["meetfout"] for r in alle_rijen),
        instellingen={"temperature": temperature, "max_tokens": max_tokens, "standen": instellingen,
                      "krap_budget": krap, "krap_stand": krap_stand, "taken": len(taken), "runs": ctx.runs,
                      "snel": ctx.snel},
        items=items + ([krap_item] if krap_item else []), extra={"opmerkingen": opmerkingen})


def _deel_tekst(d):
    return f"{d['k']}/{d['n']}" if isinstance(d, dict) and d.get("n") else "—"


def markdown_extra(r):
    """Tabellen voor het .md-rapport: een overzicht per denkstand en per stand elke taak."""
    items = r.get("items") or []
    if not items:
        return ""
    overzicht = [[i["instelling"], i["status"], _deel_tekst(i["juistheid"]), _deel_tekst(i["formaat_gevolgd"]),
                  i["meetfouten"]["totaal"], i["leeg_na_denken"], i["afgekapt"],
                  i["denktokens_mediaan"] if i["denktokens_mediaan"] is not None else "—", i["denktokens_bron"],
                  i["completion_tokens_mediaan"] if i["completion_tokens_mediaan"] is not None else "—",
                  i["latency_mediaan_s"] if i["latency_mediaan_s"] is not None else "—"] for i in items]
    regels = ["## Per denkstand", "",
              rapport.tabel(["stand", "status", "juist", "formaat gevolgd", "meetfouten", "leeg na denken", "afgekapt",
                             "denktokens (mediaan)", "bron denktokens", "uitvoertokens (mediaan)", "tijd s (mediaan)"], overzicht),
              ""]
    for i in items:
        regels += [f"### {i['instelling']}", ""]
        if i["status"] not in ("ok", "demonstratie"):
            regels += [f"{i['status']}: geen tabel.", ""]
            continue
        rijen = []
        for x in i["tabel"]:
            juist = "—" if x["juist"] is None else ("ja" if x["juist"] else "nee")
            dtok = f"{x['denktokens']}" + (" (schatting)" if x["denktokens_bron"] == "schatting" else "")
            rijen.append([x["taak"], x["run"] + 1, juist, x["eindantwoord"] or "—", x["verwacht"],
                          x["finish_reason"] or "—", x["meetfout"] or "—", dtok,
                          x["completion_tokens"] if x["completion_tokens"] is not None else "—", x["latency_s"]])
        regels += [rapport.tabel(["taak", "run", "juist", "eindantwoord", "verwacht", "finish", "meetfout",
                                  "denktokens", "uitvoertokens", "tijd s"], rijen), ""]
    return "\n".join(regels)


# ---------------------------------------------------------------- schijnserver

_TAAK_PER_PROMPT = {prompt_van(t): t for t in TAKEN}
DENKTOKENS_ORAKEL = {"uit": 0, "low": 300, "medium": 900, "high": 2400}
_DENKZIN = "Ik loop de gegevens stap voor stap na en controleer elke voorwaarde. "


def _stand(body):
    if (body.get("chat_template_kwargs") or {}).get("enable_thinking") is False:
        return "uit"
    return body.get("reasoning_effort") or "medium"


def _budget(body, reasoning, content, vertraging_per_token=0.0):
    """Bootst max_tokens na: eerst de denktekst, dan het antwoord; wat niet past, valt weg."""
    mt = int(body.get("max_tokens") or 10 ** 9)
    rt, ct = len(reasoning) // 4, len(content) // 4
    uit = {"content": content, "reasoning": reasoning}
    if rt >= mt:
        uit = {"content": "", "reasoning": reasoning[:mt * 4], "finish_reason": "length", "completion_tokens": mt}
    elif rt + ct > mt:
        uit = {"content": content[:(mt - rt) * 4], "reasoning": reasoning, "finish_reason": "length", "completion_tokens": mt}
    if vertraging_per_token:
        uit["vertraging"] = min(rt + ct, mt) * vertraging_per_token
    return uit


def _denk(n_tokens):
    return (_DENKZIN * (n_tokens * 4 // len(_DENKZIN) + 1))[:n_tokens * 4]


def _antwoord(body, eind, denk_tokens, met_formaat=True, vertraging_per_token=0.0, meld_denktokens=False):
    """meld_denktokens: de nepserver meldt usage.completion_tokens_details.reasoning_tokens, zoals sommige servers doen."""
    toelichting = "Ik heb de gegevens nagelopen."
    content = f"{toelichting}\n\nEindantwoord: {eind}" if met_formaat else f"{toelichting}\nHet antwoord is {eind}."
    uit = _budget(body, _denk(denk_tokens), content, vertraging_per_token)
    if meld_denktokens:
        uit["usage_extra"] = {"completion_tokens_details": {"reasoning_tokens": len(uit["reasoning"]) // 4}}
    return uit


def orakel(body):
    taak = _TAAK_PER_PROMPT.get(laatste_gebruikerstekst(body))
    if not taak:
        return {"content": "onbekende vraag"}
    return _antwoord(body, taak["orakel"], DENKTOKENS_ORAKEL.get(_stand(body), 900))


def foutief(body):
    """Typische fouten: strikvraag en rekenfout zonder denken, geen 'Eindantwoord:'-regel, leeg na
    denken, afgekapt, een fout antwoord, en een stand die het chatsjabloon weigert (HTTP 400)."""
    taak = _TAAK_PER_PROMPT.get(laatste_gebruikerstekst(body))
    if not taak:
        return {"content": ""}
    stand, tid = _stand(body), taak["id"]
    if stand == "high":
        return {"status": 400, "fout_tekst": "chatsjabloon: waarde 'high' voor reasoning_effort wordt niet ondersteund"}
    if stand == "uit":
        if tid in ("strikvraag", "rekenen"):
            return _antwoord(body, taak["valkuil"], 0)
        return _antwoord(body, taak["orakel"], 0)
    if stand == "low":
        return _antwoord(body, taak["orakel"], 300, met_formaat=False)
    # medium
    if tid == "logisch":
        return {"content": "", "reasoning": _denk(900)}
    if tid == "datum":
        return {"content": "De termijn eindigt op", "reasoning": _denk(900), "finish_reason": "length"}
    if tid == "regeling":
        return _antwoord(body, taak["valkuil"], 900)
    return _antwoord(body, taak["orakel"], 900)


def voorbeeld_responders():
    """Twee verzonnen armen. A: meer denken helpt tot 'medium', 'uit' werkt, de server meldt denktokens.
    B: denken laat zich niet uitzetten, het chatsjabloon weigert 'high', denktokens zijn een schatting."""
    traag = 1 / 3000  # schijnserver: seconden per token, zodat het tijdsverschil zichtbaar wordt

    def arm_a(body):
        taak = _TAAK_PER_PROMPT.get(laatste_gebruikerstekst(body))
        if not taak:
            return {"content": ""}
        stand, tid = _stand(body), taak["id"]
        tokens = {"uit": 0, "low": 450, "medium": 1200, "high": 3100}.get(stand, 1200)
        fout = (stand == "uit" and tid in ("datum", "strikvraag")) or (stand == "low" and tid == "datum")
        return _antwoord(body, taak["valkuil"] if fout else taak["orakel"], tokens, vertraging_per_token=traag,
                         meld_denktokens=True)

    def arm_b(body):
        taak = _TAAK_PER_PROMPT.get(laatste_gebruikerstekst(body))
        if not taak:
            return {"content": ""}
        stand, tid = _stand(body), taak["id"]
        if stand == "high":
            return {"status": 400, "fout_tekst": "chatsjabloon weigert reasoning_effort=high"}
        tokens = {"uit": 700, "low": 350, "medium": 1000}.get(stand, 1000)  # 'uit' wordt genegeerd
        fout = stand == "low" and tid == "strikvraag"
        return _antwoord(body, taak["valkuil"] if fout else taak["orakel"], tokens, vertraging_per_token=traag)

    return [("voorbeeldmodel-a", arm_a), ("voorbeeldmodel-b", arm_b)]


# ---------------------------------------------------------------- zelftest

def zelftest():
    from evalsuite.client import Antwoord
    t = Toets()
    mod = sys.modules[__name__]

    # 1. ruim lezen van het eindantwoord
    t.check("lezen: markdown en euroteken", is_juist(eindantwoord("blabla\n**Eindantwoord:** € 1.500,-")[0], {"type": "getal", "verwacht": 1500}))
    t.check("lezen: eerste getal telt", not is_juist(eindantwoord("Eindantwoord: 1630, afgetopt tot 1500")[0], {"type": "getal", "verwacht": 1500}))
    t.check("lezen: antwoord op de volgende regel", eindantwoord("Eindantwoord:\n\nLotte") == ("Lotte", True))
    t.check("lezen: zonder formaat terugval op laatste regel", eindantwoord("Dus.\nHet is Femke.") == ("Het is Femke.", False))
    t.check("lezen: \\boxed{} en 'Eindantwoord**:'", eindantwoord("**Eindantwoord**: $\\boxed{5}$")[0] == "5")
    t.check("lezen: eerste kandidaat-naam telt", is_juist("Lotte (niet Thijs)", TAKEN[0]["antwoord"]) and not is_juist("Thijs, niet Lotte", TAKEN[0]["antwoord"]))
    datum = {"type": "datum", "verwacht": "2028-01-03"}
    t.check("lezen: datums in vier schrijfwijzen", all(is_juist(s, datum) for s in ("maandag 3 januari 2028", "3-1-2028", "2028-01-03", "3 jan. 2028")))
    t.check("lezen: verkeerde datum of jaar fout", not is_juist("1 januari 2028", datum) and not is_juist("3 januari 2027", datum))
    t.check("denktokens: gemeten uit usage", denktokens(Antwoord(reasoning="x" * 40, usage={"completion_tokens_details": {"reasoning_tokens": 77}})) == (77, "gemeten"))
    t.check("denktokens: schatting als usage ontbreekt of 0 meldt", denktokens(Antwoord(reasoning="x" * 40, usage={"completion_tokens_details": {"reasoning_tokens": 0}})) == (10, "schatting"))
    for taak in TAKEN:
        t.check(f"data: orakel-antwoord {taak['id']} juist, valkuil fout",
                is_juist(eindantwoord("Eindantwoord: " + taak["orakel"])[0], taak["antwoord"])
                and not is_juist(eindantwoord("Eindantwoord: " + taak["valkuil"])[0], taak["antwoord"]))

    # 2. orakel: alles juist bij elke stand, geen meetfouten, denken neemt toe met de stand
    r = draai_tegen(mod, orakel, snel=False, runs=2)
    sv, per = r["samenvatting"], {i["instelling"]: i for i in r["items"]}
    for n in STANDAARD_INSTELLINGEN:
        t.check(f"orakel: juistheid_{n} maximaal", sv[f"juistheid_{n}"] == {"k": 12, "n": 12}, sv.get(f"juistheid_{n}"))
        t.check(f"orakel: formaat gevolgd bij {n}", per[n]["formaat_gevolgd"] == {"k": 12, "n": 12})
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: denktokens nemen toe met de stand",
            sv["denktokens_mediaan_uit"] < sv["denktokens_mediaan_low"] < sv["denktokens_mediaan_medium"] < sv["denktokens_mediaan_high"], sv)
    t.check("orakel: denktokens als schatting gelabeld (schijnserver meldt geen reasoning_tokens)", sv["denktokens_bron"] == "schatting (tekens/4)")
    t.check("orakel: krap budget geeft lege antwoorden (demonstratie)",
            sv.get("krap_budget_leeg_demonstratie", {}).get("k") == 3 == sv["krap_budget_leeg_demonstratie"]["n"], sv)
    t.check("orakel: demonstratie telt niet mee in de meetfouten", r["meetfouten"]["totaal"] == 0)
    t.check("orakel: tabel per stand in de items", all(len(per[n]["tabel"]) == 12 for n in STANDAARD_INSTELLINGEN))

    # 3. foutief: elke soort fout gevangen
    f = draai_tegen(mod, foutief, snel=False)
    fs, fp = f["samenvatting"], {i["instelling"]: i for i in f["items"]}
    rij = lambda stand, taak: next(x for x in fp[stand]["tabel"] if x["taak"] == taak)
    t.check("fout: HTTP 400 = niet ondersteund, geen score, geen crash",
            fs["juistheid_high"] == "niet ondersteund (HTTP 400)" and "meetfouten_high" not in fs, fs.get("juistheid_high"))
    t.check("fout: niet ondersteund telt niet als meetfout", f["meetfouten"]["http"] == 0, f["meetfouten"])
    t.check("fout: strikvraag-valkuil zonder denken gevangen", rij("uit", "strikvraag")["juist"] is False)
    t.check("fout: rekenfout zonder denken gevangen", rij("uit", "rekenen")["juist"] is False)
    t.check("fout: zonder 'Eindantwoord:' toch ruim gelezen", fs["juistheid_low"] == {"k": 6, "n": 6}, fs["juistheid_low"])
    t.check("fout: ontbrekend formaat wel zichtbaar", fp["low"]["formaat_gevolgd"] == {"k": 0, "n": 6})
    t.check("fout: leeg na denken = meetfout denken_zonder_antwoord",
            rij("medium", "logisch")["meetfout"] == "denken_zonder_antwoord" and fp["medium"]["leeg_na_denken"] == 1)
    t.check("fout: afgekapt = meetfout", rij("medium", "datum")["meetfout"] == "afgekapt" and fp["medium"]["afgekapt"] == 1)
    t.check("fout: meetfouten niet in de noemer", fs["juistheid_medium"] == {"k": 3, "n": 4}, fs["juistheid_medium"])
    t.check("fout: meetfouten apart geteld", f["meetfouten"]["denken_zonder_antwoord"] == 1 and f["meetfouten"]["afgekapt"] == 1, f["meetfouten"])
    t.check("fout: demonstratie valt terug op hoogste ondersteunde stand",
            [i.get("gebruikte_stand") for i in f["items"] if i["status"] == "demonstratie"] == ["medium"])

    # 4. eigen instellingen via de optie, en een onbruikbare optie
    eigen = {"zonder": {"chat_template_kwargs": {"enable_thinking": False}}, "met": {"reasoning_effort": "high"}}
    e = draai_tegen(mod, orakel, opties={"instellingen": eigen, "krap_budget": 0})
    t.check("optie: eigen standen gebruikt", set(k for k in e["samenvatting"] if k.startswith("juistheid_")) == {"juistheid_zonder", "juistheid_met"}
            and "krap_budget_leeg_demonstratie" not in e["samenvatting"], e["samenvatting"])
    k = draai_tegen(mod, orakel, opties={"instellingen": "geen json", "krap_budget": 0})
    t.check("optie: onbruikbare instellingen -> standaard, met opmerking",
            "juistheid_high" in k["samenvatting"] and any("standaard" in o for o in k["opmerkingen"]))

    # 5. gemeten route: de server meldt reasoning_tokens in usage (7 meer dan de schatting, om ze te onderscheiden)
    def meldt_denktokens(body):
        uit = orakel(body)
        uit["usage_extra"] = {"completion_tokens_details": {"reasoning_tokens": len(uit.get("reasoning") or "") // 4 + 7}}
        return uit

    g = draai_tegen(mod, meldt_denktokens, opties={"krap_budget": 0})
    gs = g["samenvatting"]
    t.check("gemeten: reasoning_tokens uit usage via de schijnserver, geen schatting",
            gs["denktokens_bron"] == "gemeten (usage.reasoning_tokens)" and gs["denktokens_mediaan_high"] == 2407
            and gs["denktokens_mediaan_uit"] == 7, gs)
    t.check("gemeten: elke rij gelabeld als gemeten",
            all(x["denktokens_bron"] == "gemeten" for i in g["items"] for x in i["tabel"]))

    # 6. markdown_extra: overzicht per stand en een tabel per stand
    md = markdown_extra(f)
    t.check("markdown: overzicht en tabel per stand", "## Per denkstand" in md and all(f"### {n}" in md for n in STANDAARD_INSTELLINGEN)
            and "niet ondersteund (HTTP 400): geen tabel." in md and "| strikvraag | 1 | nee |" in md, md[:300])
    t.check("markdown: schatting zichtbaar gelabeld", "(schatting)" in markdown_extra(r) and "(schatting)" not in markdown_extra(g))
    t.check("markdown: leeg resultaat geeft geen fout", markdown_extra({"items": []}) == "")
    return t
