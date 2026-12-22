"""Lange context: vindt het model een fictief feit terug in een lange tekst (naald in een hooiberg)?

Een hooiberg van zelfgeschreven alinea's over de fictieve gemeente Voorbeeldstad, met daarin een
of meer naalden: verzonnen, niet te raden feiten. Raster: lengte (in tokens) x diepte (waar de
naald staat) x variant:
  enkel     één feit ophalen;
  twee      twee feiten op verschillende plekken combineren (het antwoord vraagt beide);
  afleider  een bijna-gelijke foute variant staat eerder in de tekst, de juiste staat later als correctie.

Kalibratie: twee korte metingen (max_tokens 1) schatten tekens per token en de vaste overhead van
het promptsjabloon. Achteraf wordt elke prompt gecontroleerd op usage.prompt_tokens (doel +-10%);
valt een lengte erbuiten, dan wordt dat als 'dekking' gemeld en wordt één keer bijgesteld.

Denken staat uit (optie extra_zonder_denken); anders meet je de denkstap en eet die het kleine
tokenbudget op. Geeft de server HTTP 400 op die parameter, dan wordt zonder herhaald en genoteerd.

Exclusief: draait alleen (lange prompts vullen het geheugen van de server en tijden vertekenen).
"""
import json
import os
import random
import re
import sys
import time

from evalsuite import client, meetfout, rapport, stats, taal
from evalsuite.schijnserver import alle_tekst, laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "lange-context"
BESCHRIJVING = "naald in een hooiberg: fictieve feiten terugvinden in lange teksten (8k tot 200k tokens)"
EXCLUSIEF = True
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HIER, "data")
GEDEELD = os.path.join(HIER, "..", "_gedeeld", "voorbeeldstad.json")

LENGTES = [8000, 32000, 64000, 128000, 200000]
LENGTES_SNEL = [4000, 16000]
DIEPTES = [10, 50, 90]                 # procent van de tekst vanaf het begin
VARIANTEN = ["enkel", "twee", "afleider"]
ZONDER_DENKEN = {"chat_template_kwargs": {"enable_thinking": False}}
MAX_TOKENS = 200
MARGE = 0.10                           # toegestane afwijking van prompt_tokens t.o.v. het doel
SEED = 2027
SCHATTING_TPT = 3.5                    # tekens per token als kalibreren niet lukt (voorzichtig: liever te kort)
SCHATTING_OVERHEAD = 150

INLEIDING = ("Hieronder staan interne notities van de gemeente Voorbeeldstad, tussen de regels "
             "BEGIN NOTITIES en EINDE NOTITIES. Lees ze en beantwoord daarna de vraag, uitsluitend "
             "op basis van deze notities.")
SLOT = "Geef alleen het antwoord, zonder uitleg."
KAL_VRAAG = "Wat is het codewoord voor de opbergkast van de kalibratiemeting?"

MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
           "oktober", "november", "december"]
DAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag"]
TEAMS = ["Wijkbeheer", "Openbare Ruimte", "Vergunningen", "Burgerzaken", "Sociaal Domein",
         "Informatievoorziening", "Handhaving"]
BEDRAGEN = ["2.500", "4.000", "7.500", "12.000", "15.000", "25.000", "40.000"]


def bouw_prompt(document, vraag):
    return f"{INLEIDING}\n\nBEGIN NOTITIES\n{document}\nEINDE NOTITIES\n\nVraag: {vraag}\n{SLOT}"


# ---------------------------------------------------------------- data

_CACHE = {}


def alineas():
    if "alineas" not in _CACHE:
        with open(os.path.join(DATA, "alineas.txt"), encoding="utf-8") as fh:
            regels = [r for r in fh.read().splitlines() if not r.lstrip().startswith("#")]
        blokken = re.split(r"\n\s*\n", "\n".join(regels))
        _CACHE["alineas"] = [" ".join(b.split()) for b in blokken if b.strip()]
    return _CACHE["alineas"]


def naalden():
    if "naalden" not in _CACHE:
        with open(os.path.join(DATA, "naalden.json"), encoding="utf-8") as fh:
            _CACHE["naalden"] = json.load(fh)
    return _CACHE["naalden"]


def wijken():
    if "wijken" not in _CACHE:
        try:
            with open(GEDEELD, encoding="utf-8") as fh:
                _CACHE["wijken"] = json.load(fh)["wijken"]
        except (OSError, KeyError, ValueError):
            _CACHE["wijken"] = ["Oude Centrum", "Oosterhaven", "De Weiden", "Kanaalzone"]
    return _CACHE["wijken"]


# ---------------------------------------------------------------- hooiberg

def _vul(alinea, rnd):
    w = rnd.sample(wijken(), 2)
    waarden = {"wijk": w[0], "wijk2": w[1], "jaar": str(rnd.randint(2027, 2031)), "maand": rnd.choice(MAANDEN),
               "dag": rnd.choice(DAGEN), "getal": str(rnd.randint(3, 60)), "groot": str(rnd.randrange(4, 90) * 50),
               "bedrag": rnd.choice(BEDRAGEN), "team": rnd.choice(TEAMS)}
    return re.sub(r"\{(\w+)\}", lambda m: waarden.get(m.group(1), m.group(0)), alinea)


def alinea_stroom(seed=SEED):
    """Oneindige, deterministische reeks ingevulde alinea's; elke ronde opnieuw geschud."""
    basis = alineas()
    rnd = random.Random(seed)
    vorige = None
    while True:
        volgorde = list(range(len(basis)))
        rnd.shuffle(volgorde)
        if volgorde[0] == vorige:          # geen twee keer dezelfde alinea achter elkaar
            volgorde.append(volgorde.pop(0))
        for i in volgorde:
            yield _vul(basis[i], rnd)
        vorige = volgorde[-1]


def hooiberg(n_tekens, seed=SEED):
    """Alinea's met samen zo dicht mogelijk bij n_tekens tekens (scheiding van 2 tekens meegeteld)."""
    uit, tot = [], 0
    if n_tekens <= 0:
        return uit
    for a in alinea_stroom(seed):
        nieuw = tot + len(a) + 2
        if nieuw > n_tekens and nieuw - n_tekens > n_tekens - tot:
            break
        uit.append(a)
        tot = nieuw
        if tot >= n_tekens:
            break
    return uit


def plaats(lijst, invoegingen):
    """Voegt elke (diepte_fractie, tekst) als eigen alinea in op de alineagrens die het dichtst bij
    die diepte ligt. Bij dezelfde grens blijft de volgorde van 'invoegingen' behouden."""
    grenzen = [0]
    for a in lijst:
        grenzen.append(grenzen[-1] + len(a) + 2)
    totaal = grenzen[-1] or 1
    per_idx = {}
    for frac, tekst in invoegingen:
        idx = min(range(len(grenzen)), key=lambda i: abs(grenzen[i] - frac * totaal))
        per_idx.setdefault(idx, []).append(tekst)
    uit = []
    for i in range(len(lijst) + 1):
        uit.extend(per_idx.get(i, []))
        if i < len(lijst):
            uit.append(lijst[i])
    return uit


def tweede_diepte(d):
    """Diepte (procent) van de tweede naald bij de variant 'twee': ruim verwijderd van de eerste."""
    return d + 35 if d + 35 <= 95 else d - 35


def maak_document(variant, naald, diepte, n_tekens, seed=SEED):
    d = diepte / 100
    if variant == "enkel":
        inv = [(d, naald["zin"])]
    elif variant == "twee":
        inv = [(d, naald["zinnen"][0]), (tweede_diepte(diepte) / 100, naald["zinnen"][1])]
    else:  # afleider: de foute variant staat altijd eerder dan de correctie
        inv = [(d * 0.4, naald["fout_zin"]), (d, naald["juist_zin"])]
    eigen = sum(len(t) + 2 for _, t in inv)
    return "\n\n".join(plaats(hooiberg(max(0, n_tekens - eigen), seed), inv))


# ---------------------------------------------------------------- score

def _norm(s):
    return " " + re.sub(r"[^0-9a-z]+", " ", taal.normaliseer(s)).strip() + " "


def beoordeel(variant, naald, antwoord):
    """Geeft (uitkomst, ok). Exacte ophaling na normaliseren (hoofdletters, leestekens, accenten)."""
    a = _norm(antwoord)
    if variant == "enkel":
        return ("juist", True) if _norm(naald["antwoord"]) in a else ("mis", False)
    if variant == "twee":
        n = sum(_norm(x) in a for x in naald["antwoorden"])
        return ("juist", True) if n == 2 else (("half", False) if n == 1 else ("mis", False))
    juist, fout = _norm(naald["antwoord"]) in a, _norm(naald["afleider"]) in a
    if juist and not fout:
        return "juist", True
    if juist and fout:
        return "beide", False
    return ("afleider", False) if fout else ("mis", False)


def verwacht(variant, naald):
    return " + ".join(naald["antwoorden"]) if variant == "twee" else naald["antwoord"]


def label(n):
    return f"{n / 1000:g}k"


def _lijst(v, standaard):
    """Optie als lijst; een losse waarde (bijv. --optie lengtes=8000) wordt een lijst van één."""
    if not v:
        return list(standaard)
    return list(v) if isinstance(v, (list, tuple)) else [v]


# ---------------------------------------------------------------- hulpfuncties run

def contextgrens(ctx):
    """(grens in tokens of None, bron). Uit /v1/models (max_model_len of verwante velden) en/of optie max_context."""
    server = None
    lijst = client.modellen(ctx.arm) or []
    for m in lijst:
        if m.get("id") == ctx.arm.model or len(lijst) == 1:
            for k in ("max_model_len", "context_length", "max_context_length", "context_window"):
                v = m.get(k)
                if isinstance(v, (int, float)) and v > 0:
                    server = int(v)
                    break
    optie = ctx.optie("max_context")
    optie = int(optie) if optie else None
    if server and optie:
        return min(server, optie), f"min(server {server}, optie max_context {optie})"
    if optie:
        return optie, "optie max_context"
    if server:
        return server, "server (/v1/models)"
    return None, "onbekend"


def _kalibreer(ctx, denk, timeout, opm):
    """Twee metingen met max_tokens 1: tekens per token en vaste overhead van het sjabloon."""
    t1 = "\n\n".join(hooiberg(4000, SEED + 1))
    t2 = "\n\n".join(hooiberg(12000, SEED + 1))

    def meet(doc, extra):
        return ctx.chat([{"role": "user", "content": bouw_prompt(doc, KAL_VRAAG)}],
                        temperature=0, max_tokens=1, timeout=timeout, **extra)

    a1 = meet(t1, denk)
    if a1.http_status == 400 and denk:
        opm.append("De server weigerde de parameter om denken uit te zetten (HTTP 400). Alle verzoeken zijn "
                   "zonder die parameter gedaan. Denkt het model standaard, dan kan de denkstap het kleine "
                   "tokenbudget opeten: zie de meetfouten.")
        ctx.log("server kent de denk-uit-parameter niet (HTTP 400): verder zonder")
        denk = {}
        a1 = meet(t1, denk)
    a2 = meet(t2, denk)
    p1, p2 = (a1.usage or {}).get("prompt_tokens"), (a2.usage or {}).get("prompt_tokens")
    if p1 and p2 and p2 > p1:
        tpt = (len(t2) - len(t1)) / (p2 - p1)
        overhead = max(0.0, p1 - len(t1) / tpt)
        return {"tekens_per_token": round(tpt, 3), "overhead_tokens": round(overhead), "bron": "gemeten"}, denk
    oorzaak = (a1.fout or a2.fout or "")[:80] or "geen bruikbare usage.prompt_tokens van de server"
    opm.append(f"Kalibratie mislukt ({oorzaak}); met een voorzichtige schatting van {SCHATTING_TPT} tekens per "
               "token gewerkt. Dekking is daardoor onbekend.")
    return {"tekens_per_token": SCHATTING_TPT, "overhead_tokens": SCHATTING_OVERHEAD, "bron": "schatting",
            "fout": a1.fout or a2.fout}, denk


def _cel(ctx, lengte, diepte, variant, naald, tpt, overhead, denk, max_tokens, timeout):
    n_tekens = max(200, int((lengte - overhead) * tpt))
    doc = maak_document(variant, naald, diepte, n_tekens)
    a = ctx.chat([{"role": "user", "content": bouw_prompt(doc, naald["vraag"])}],
                 temperature=0, max_tokens=max_tokens, timeout=timeout, **denk)
    mf = meetfout.meetfout(a)
    uitkomst, ok = beoordeel(variant, naald, a.content) if not mf else ("meetfout", False)
    pt = (a.usage or {}).get("prompt_tokens")
    return {"lengte": lengte, "diepte": diepte, "variant": variant, "naald": naald["onderwerp"],
            "verwacht": verwacht(variant, naald), "antwoord": (a.content or "")[:200], "uitkomst": uitkomst,
            "ok": bool(ok), "meetfout": mf, "fout": (a.fout or "")[:200] or None, "prompt_tokens": pt,
            "document_tekens": len(doc), "afwijking": round(pt / lengte - 1, 3) if pt else None,
            "latency_s": a.latency_s, "denk_in_content": a.denk_in_content}


def _deel(sel):
    return stats.deel(sum(1 for i in sel if i["ok"]), len(sel))


# ---------------------------------------------------------------- run

def run(ctx):
    t_start = time.perf_counter()
    lengtes = [int(x) for x in _lijst(ctx.optie("lengtes"), LENGTES_SNEL if ctx.snel else LENGTES)]
    dieptes = [int(x) for x in _lijst(ctx.optie("dieptes"), DIEPTES)]
    varianten = [v for v in _lijst(ctx.optie("varianten"), VARIANTEN) if v in VARIANTEN]
    max_tokens = int(ctx.optie("max_tokens", MAX_TOKENS))
    seed_naald = int(ctx.optie("seed", 0))
    opm = []
    denk = ctx.optie("extra_zonder_denken", ZONDER_DENKEN) or {}
    if not isinstance(denk, dict):
        opm.append("Optie extra_zonder_denken is geen JSON-object en is genegeerd; er is niets meegestuurd.")
        denk = {}

    grens, grens_bron = contextgrens(ctx)
    passend = sorted(L for L in lengtes if grens is None or L * 1.01 + max_tokens + 64 <= grens)
    overgeslagen = sorted(set(lengtes) - set(passend))
    if overgeslagen:
        opm.append(f"Overgeslagen omdat ze niet passen binnen de contextgrens {grens} ({grens_bron}): "
                   + ", ".join(label(L) for L in overgeslagen) + ".")
    ctx.log(f"contextgrens: {grens or 'onbekend'} ({grens_bron}); lengtes: {', '.join(label(L) for L in passend) or 'geen'}")

    timeout_basis = ctx.optie("timeout_s")
    kal, denk = _kalibreer(ctx, denk, float(timeout_basis or ctx.arm.timeout_s), opm)
    ctx.log(f"kalibratie: {kal['tekens_per_token']} tekens per token, overhead {kal['overhead_tokens']} tokens ({kal['bron']})")

    n_cellen = len(passend) * len(dieptes) * len(varianten)
    ctx.log(f"raster: {len(passend)} lengtes x {len(dieptes)} dieptes x {len(varianten)} varianten = {n_cellen} "
            f"verzoeken, samen ongeveer {sum(passend) * len(dieptes) * len(varianten) / 1e6:.2f} miljoen prompttokens")
    if passend and max(passend) >= 64000:
        ctx.log("LET OP: contexten van 64k tokens en meer kunnen per verzoek minuten duren; de hele run kan uren "
                "duren. Draai deze suite alleen en op een rustig moment.")

    pools = naalden()
    teller = {v: seed_naald for v in VARIANTEN}
    items = []
    tpt, overhead = kal["tekens_per_token"], kal["overhead_tokens"]
    per_token_s = None
    for li, L in enumerate(passend):
        timeout = float(timeout_basis) if timeout_basis else max(ctx.arm.timeout_s, 60 + L / 100)
        if per_token_s and li > 0:
            rest = sum(passend[li:]) * len(dieptes) * len(varianten) * per_token_s
            ctx.log(f"schatting nog te gaan (ondergrens, lineair geschaald): ~{rest / 60:.0f} min; "
                    f"lengte {label(L)} ~{L * per_token_s * len(dieptes) * len(varianten) / 60:.1f} min")
        bijgesteld = False
        t_lengte = time.perf_counter()
        for d in dieptes:
            for v in varianten:
                pool = pools[v]
                naald = pool[teller[v] % len(pool)]
                teller[v] += 1
                cel = _cel(ctx, L, d, v, naald, tpt, overhead, denk, max_tokens, timeout)
                pt = cel["prompt_tokens"]
                if (pt and kal["bron"] == "gemeten" and not bijgesteld and abs(pt / L - 1) > MARGE):
                    oud_tpt = tpt
                    tpt = round(cel["document_tekens"] / max(1.0, pt - overhead), 3)
                    bijgesteld = True
                    opm.append(f"Dekking {label(L)}: werkelijke prompt_tokens {pt} wijkt {100 * (pt / L - 1):+.0f}% af "
                               f"van het doel (marge {100 * MARGE:.0f}%); tekens per token bijgesteld van {oud_tpt} "
                               f"naar {tpt} en het verzoek één keer opnieuw gedaan.")
                    ctx.log(f"dekking {label(L)}: {pt} tokens i.p.v. {L}; één keer bijgesteld")
                    eerste = cel
                    cel = _cel(ctx, L, d, v, naald, tpt, overhead, denk, max_tokens, timeout)
                    cel["eerste_poging_prompt_tokens"] = eerste["prompt_tokens"]
                cel["dekking_ok"] = None if not cel["prompt_tokens"] else abs(cel["prompt_tokens"] / L - 1) <= MARGE
                items.append(cel)
                ctx.log(f"{label(L):>5s} diepte {d:2d}% {v:8s} -> {cel['uitkomst']:9s} "
                        f"({cel['prompt_tokens'] or '?'} tokens, {cel['latency_s']:.1f} s)")
        cellen_L = [i for i in items if i["lengte"] == L]
        tokens_L = sum(i["prompt_tokens"] or L for i in cellen_L)
        if tokens_L:
            per_token_s = (time.perf_counter() - t_lengte) / tokens_L

    geldig = [i for i in items if not i["meetfout"]]
    samen = {"geslaagd": _deel(geldig)}
    for L in passend:
        samen[f"geslaagd_{label(L)}"] = _deel([i for i in geldig if i["lengte"] == L])
    for d in dieptes:
        samen[f"geslaagd_diepte_{d}pct"] = _deel([i for i in geldig if i["diepte"] == d])
    for v in varianten:
        samen[f"geslaagd_{v}"] = _deel([i for i in geldig if i["variant"] == v])
    volle = [L for L in passend if (s := [i for i in geldig if i["lengte"] == L]) and all(i["ok"] for i in s)]
    samen["langste_lengte_100pct"] = max(volle) if volle else "geen"
    samen["afleider_gekozen"] = sum(1 for i in geldig if i["uitkomst"] in ("afleider", "beide"))
    gemeten = [i for i in items if i["dekking_ok"] is not None]
    samen["dekking_binnen_10pct"] = stats.deel(sum(1 for i in gemeten if i["dekking_ok"]), len(gemeten))
    samen["tijd_totaal_s"] = round(time.perf_counter() - t_start, 1)
    if passend:
        samen[f"tijd_per_verzoek_{label(passend[-1])}_s"] = stats.gemiddelde(
            [i["latency_s"] for i in items if i["lengte"] == passend[-1]])
    if overgeslagen:
        samen["lengtes_overgeslagen"] = ", ".join(label(L) for L in overgeslagen)

    per_lengte = {label(L): {"geslaagd": samen.get(f"geslaagd_{label(L)}"),
                             "tijd_gem_s": stats.gemiddelde([i["latency_s"] for i in items if i["lengte"] == L]),
                             "prompt_tokens_gem": stats.gemiddelde([i["prompt_tokens"] for i in items if i["lengte"] == L])}
                  for L in passend}
    instellingen = {"temperature": 0, "max_tokens": max_tokens, "denken_uit": denk or "niet meegestuurd",
                    "lengtes": passend, "dieptes": dieptes, "varianten": varianten, "marge_dekking": MARGE,
                    "seed_hooiberg": SEED, "seed_naalden": seed_naald}
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE, samenvatting=samen,
        meetfouten=meetfout.tel(i["meetfout"] for i in items), instellingen=instellingen, items=items,
        extra={"kalibratie": kal, "contextgrens": {"tokens": grens, "bron": grens_bron},
               "per_lengte": per_lengte, "opmerkingen": opm})


# ---------------------------------------------------------------- schijnserver

def _lees_prompt(body):
    p = laatste_gebruikerstekst(body)
    doc = p.split("BEGIN NOTITIES\n", 1)[-1].split("\nEINDE NOTITIES", 1)[0]
    vraag = p.rsplit("Vraag: ", 1)[-1].split("\n", 1)[0]
    return doc, vraag


def _onderwerp(vraag):
    m = re.search(r"\b(?:voor|van) (.+?)\?", vraag)
    return m.group(1) if m else ""


def treffers(doc, vraag):
    """Zoekt in de tekst zelf naar alinea's over het onderwerp van de vraag.
    Geeft [{"frac": positie 0..1, "alinea": tekst, "waarde": geciteerde waarde}] in tekstvolgorde."""
    onderwerp = _onderwerp(vraag)
    if not onderwerp:
        return []
    uit, pos, totaal = [], 0, max(1, len(doc))
    for a in doc.split("\n\n"):
        if onderwerp in a:
            waarden = re.findall(r"'([^']+)'", a)
            if waarden:
                uit.append({"frac": pos / totaal, "alinea": a, "waarde": waarden[-1]})
        pos += len(a) + 2
    return uit


def zoek_antwoord(gevonden):
    """Het juiste antwoord uit de gevonden alinea's: correctie gaat voor, twee delen worden samengevoegd."""
    if not gevonden:
        return None
    corr = [t for t in gevonden if t["alinea"].startswith("Correctie")]
    if corr:
        return corr[-1]["waarde"]
    een = [t for t in gevonden if "eerste deel" in t["alinea"]]
    twee = [t for t in gevonden if "tweede deel" in t["alinea"]]
    if een and twee:
        return f"{een[0]['waarde']}-{twee[0]['waarde']}"
    return gevonden[0]["waarde"]


KAL_ANTWOORD = {"content": "x", "finish_reason": "length", "completion_tokens": 1}
NIET_GEVONDEN = "Dat staat niet in de notities."


def orakel(body):
    """Zoekt de naald echt op in de prompttekst en geeft het juiste antwoord."""
    if body.get("max_tokens") == 1:
        return KAL_ANTWOORD
    doc, vraag = _lees_prompt(body)
    return {"content": zoek_antwoord(treffers(doc, vraag)) or NIET_GEVONDEN}


FOUT_GRENS_TEKENS = 40000   # ongeveer 10k tokens bij 4 tekens per token


def foutief(body):
    """Typische fouten: boven een bepaalde lengte niets meer vinden, de afleider kiezen, van twee
    naalden er maar één noemen, en één keer een leeg antwoord na lang denken (meetfout)."""
    if body.get("max_tokens") == 1:
        return KAL_ANTWOORD
    doc, vraag = _lees_prompt(body)
    if len(doc) > FOUT_GRENS_TEKENS:
        return {"content": NIET_GEVONDEN}
    gevonden = treffers(doc, vraag)
    if not gevonden:
        return {"content": NIET_GEVONDEN}
    if len(gevonden) == 1 and gevonden[0]["frac"] > 0.8 and "eerste deel" not in gevonden[0]["alinea"]:
        return {"content": "", "reasoning": "Ik zoek het codewoord in de notities. " * 30, "finish_reason": "length"}
    return {"content": f"Het antwoord is '{gevonden[0]['waarde']}'."}   # eerste vermelding: afleider of half


def _voorbeeld(vertraging_per_ktoken, zwak_midden_boven, afleider_boven, twee_diep_boven):
    """Realistische voorbeeldarm: goed bij korte context, met zwaktes die bij lange context opduiken."""
    def responder(body):
        if body.get("max_tokens") == 1:
            return KAL_ANTWOORD
        doc, vraag = _lees_prompt(body)
        tokens = len(alle_tekst(body)) // 4
        r = {"vertraging": round(tokens / 1000 * vertraging_per_ktoken, 3)}
        gevonden = treffers(doc, vraag)
        if not gevonden:
            return {**r, "content": NIET_GEVONDEN}
        if tokens > zwak_midden_boven and any(0.3 < t["frac"] < 0.7 for t in gevonden) and len(gevonden) == 1:
            return {**r, "content": NIET_GEVONDEN}          # 'kwijt in het midden'
        if tokens > afleider_boven and any(t["alinea"].startswith("Correctie") for t in gevonden):
            return {**r, "content": f"Het codewoord is '{gevonden[0]['waarde']}'."}
        if tokens > twee_diep_boven and len(gevonden) == 2 and "eerste deel" in gevonden[0]["alinea"] \
                and gevonden[1]["frac"] > 0.8:
            return {**r, "content": f"Het eerste deel is '{gevonden[0]['waarde']}'."}
        return {**r, "content": f"Het antwoord is: {zoek_antwoord(gevonden)}"}
    return responder


def voorbeeld_responders():
    return [("voorbeeldmodel-a", _voorbeeld(0.02, 10 ** 9, 10 ** 9, 12000)),
            ("voorbeeldmodel-b", _voorbeeld(0.035, 10000, 12000, 10 ** 9))]


VOORBEELD_SERVER = {"max_model_len": 32768}
VOORBEELD_OPTIES = {}


# ---------------------------------------------------------------- zelftest

def _met_tokenisatie(responder, drempel=20000):
    """Server die lange teksten anders tokeniseert dan korte (kalibratie op kort klopt dan niet voor lang)."""
    def r(body):
        uit = dict(responder(body))
        n = len(alle_tekst(body))
        uit["prompt_tokens"] = n // 3 if n > drempel else n // 4
        return uit
    return r


def _weigert_denkparameter(body):
    if "chat_template_kwargs" in body:
        return {"status": 400, "fout_tekst": "onbekende parameter: chat_template_kwargs"}
    return orakel(body)


def zelftest():
    t = Toets()
    mod = sys.modules[__name__]

    # data
    al = alineas()
    t.check("data: minstens 60 alinea's", len(al) >= 60, len(al))
    hooi = "\n".join(al)
    lek = [n["onderwerp"] for v in VARIANTEN for n in naalden()[v] if n["onderwerp"] in hooi]
    t.check("data: geen naaldonderwerp in de hooiberg", not lek, lek)
    t.check("data: geen citaatwaarden of correcties in de hooiberg",
            not re.search(r"codewoord|toegangscode|Correctie", hooi), "")
    alle_waarden = [_norm(x) for v in ("enkel", "afleider") for n in naalden()[v] for x in
                    ([n["antwoord"]] + ([n["afleider"]] if "afleider" in n else []))]
    t.check("data: alle naaldwaarden uniek", len(alle_waarden) == len(set(alle_waarden)), "")
    t.check("hooiberg: deterministisch", hooiberg(20000) == hooiberg(20000), "")
    stroom = alinea_stroom()
    reeks = [next(stroom) for _ in range(3 * len(al))]
    t.check("hooiberg: geen twee gelijke alinea's achter elkaar", all(a != b for a, b in zip(reeks, reeks[1:])), "")
    doc = maak_document("afleider", naalden()["afleider"][0], 10, 30000)
    n = naalden()["afleider"][0]
    t.check("afleider staat voor de correctie", 0 <= doc.find(n["fout_zin"]) < doc.find(n["juist_zin"]), "")
    doc = maak_document("enkel", naalden()["enkel"][0], 50, 60000)
    frac = doc.find(naalden()["enkel"][0]["zin"]) / len(doc)
    t.check("naald op de gevraagde diepte (50% +- 3%)", abs(frac - 0.5) < 0.03, round(frac, 3))

    # orakel: alles juist, geen meetfouten, dekking binnen marge
    r = draai_tegen(mod, orakel)
    s = r["samenvatting"]
    t.check("orakel: alles geslaagd", s["geslaagd"] == {"k": 18, "n": 18}, s["geslaagd"])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: langste lengte met 100% = 16k", s["langste_lengte_100pct"] == 16000, s["langste_lengte_100pct"])
    t.check("orakel: dekking binnen 10%", s["dekking_binnen_10pct"] == {"k": 18, "n": 18}, s["dekking_binnen_10pct"])
    t.check("orakel: kalibratie gemeten (~4 tekens per token)",
            r["kalibratie"]["bron"] == "gemeten" and abs(r["kalibratie"]["tekens_per_token"] - 4) < 0.2, r["kalibratie"])
    t.check("orakel: denken uit meegestuurd", r["instellingen"]["denken_uit"] == ZONDER_DENKEN, r["instellingen"])

    # foutief: elke beloofde fout gevangen
    f = draai_tegen(mod, foutief)
    fs, per = f["samenvatting"], {}
    for i in f["items"]:
        per.setdefault((i["lengte"], i["variant"]), []).append(i)
    t.check("fout: boven de grenslengte niets gevonden", fs["geslaagd_16k"]["k"] == 0, fs["geslaagd_16k"])
    t.check("fout: afleider gekozen en gevangen",
            any(i["uitkomst"] == "afleider" for i in per[(4000, "afleider")]) and fs["afleider_gekozen"] >= 1, fs)
    t.check("fout: half antwoord bij twee naalden gevangen",
            all(i["uitkomst"] == "half" for i in per[(4000, "twee")]), [i["uitkomst"] for i in per[(4000, "twee")]])
    t.check("fout: leeg na denken = meetfout, telt niet mee",
            f["meetfouten"]["totaal"] == 1 and fs["geslaagd"]["n"] == 17, (f["meetfouten"], fs["geslaagd"]))
    t.check("fout: korte enkele naald wel gevonden", fs["geslaagd_enkel"]["k"] == 2, fs["geslaagd_enkel"])
    t.check("fout: geen lengte met 100%", fs["langste_lengte_100pct"] == "geen", fs["langste_lengte_100pct"])

    # denk-uit-parameter geweigerd -> zonder herhaald en genoteerd
    d = draai_tegen(mod, _weigert_denkparameter)
    t.check("HTTP 400 op denkparameter: zonder herhaald, alles geslaagd",
            d["samenvatting"]["geslaagd"] == {"k": 18, "n": 18} and d["meetfouten"]["totaal"] == 0, d["samenvatting"]["geslaagd"])
    t.check("HTTP 400 op denkparameter: genoteerd",
            any("HTTP 400" in o for o in d["opmerkingen"]) and d["instellingen"]["denken_uit"] == "niet meegestuurd", d["opmerkingen"])

    # contextgrens van de server en via optie
    g = draai_tegen(mod, orakel, max_model_len=8192)
    t.check("max_model_len 8192: alleen 4k gedraaid, 16k overgeslagen",
            g["instellingen"]["lengtes"] == [4000] and g["samenvatting"].get("lengtes_overgeslagen") == "16k",
            (g["instellingen"]["lengtes"], g["samenvatting"].get("lengtes_overgeslagen")))
    o = draai_tegen(mod, orakel, opties={"max_context": 8192, "varianten": ["enkel"]})
    t.check("optie max_context begrenst ook", o["instellingen"]["lengtes"] == [4000] and o["samenvatting"]["geslaagd"]["n"] == 3,
            o["instellingen"]["lengtes"])

    # kalibratie klopt niet voor lange tekst -> dekking gemeld en één keer bijgesteld
    k = draai_tegen(mod, _met_tokenisatie(orakel))
    lang = [i for i in k["items"] if i["lengte"] == 16000]
    t.check("dekking: afwijking gemeld en één keer bijgesteld",
            sum("eerste_poging_prompt_tokens" in i for i in lang) == 1 and any("Dekking 16k" in o for o in k["opmerkingen"]),
            k["opmerkingen"])
    t.check("dekking: na bijstellen alle 16k-prompts binnen 10%", all(i["dekking_ok"] for i in lang),
            [i["afwijking"] for i in lang])
    t.check("dekking: eerste poging lag er echt buiten",
            any(abs(i.get("eerste_poging_prompt_tokens", 16000) / 16000 - 1) > MARGE for i in lang), "")
    return t
