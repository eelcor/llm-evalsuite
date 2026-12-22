"""Doorvoer: hoe snel is het endpoint, alleen en onder last?

Onderdelen (in deze volgorde):
  opwarmen     een paar verzoeken die worden weggegooid: het eerste verzoek na een herstart is traag.
  decode       gelijktijdigheid c in [1, 8, 32] met gevarieerde prompts, vaste max_tokens, streaming.
               Per niveau: totale doorvoer (som completion_tokens / wandtijd), decode-snelheid per
               verzoek (tokens na het eerste token / tijd na het eerste token), TTFT p50/p95 en het
               aandeel verzoeken dat max_tokens haalde. Minstens 3 runs per niveau -> gemiddelde en CV.
  prefill      lange unieke prompts (willekeurig kenmerk vooraan, zodat een prefix-cache niet helpt),
               max_tokens 1: prefill tokens/s = prompt_tokens / TTFT. Alleen geldig als
               usage.prompt_tokens minstens 95% van het doel is.
  verdringing  (optie verdringing=true) decode-stromen lopen, dan start een lange prefill. Telt de
               decode-tokens in het prefill-venster tegenover een even lang venster ervoor.
  kv           (informatief) piek van het KV-cachegebruik uit /metrics tijdens het hoogste niveau.
  stress       (optie stress=true) fasen met oplopende gelijktijdigheid tot hooguit 16, met afbreekcriteria.

Exclusief: draait alleen. Het slot beschermt alleen tegen runs uit deze map, niet tegen ander verkeer.
"""
import json
import os
import random
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from evalsuite import client, meetfout, rapport, stats
from evalsuite.schijnserver import alle_tekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "doorvoer"
BESCHRIJVING = "snelheid en capaciteit: doorvoer bij gelijktijdigheid, TTFT, prefill, decode tijdens prefill, KV-gebruik, stresstest"
EXCLUSIEF = True
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HIER, "data")
GEDEELD = os.path.join(HIER, "..", "_gedeeld", "voorbeeldstad.json")

NIVEAUS = [1, 8, 32]
NIVEAUS_SNEL = [1, 4]
MAX_GELIJKTIJDIG = 32
MAX_TOKENS = 400
TEMPERATUUR = 0.7
OPWARM_TOKENS = 32
PREFILL = [8000, 32000]
PREFILL_SNEL = [2000]
PREFILL_DEKKING = 0.95
STRESS_GRENS = 16
STRESS_FOUTGRENS = 0.05
STRESS_P95_S = 120.0
ONDERDELEN = ["decode", "prefill", "verdringing", "stress"]
# Bijvoorbeeld de namen die een gangbare open-source inference-server gebruikt. Andere servers:
# geef eigen namen mee met --optie metrics_kv='["naam"]' en --optie metrics_wachtend='["naam"]'.
KV_NAMEN = ["vllm:kv_cache_usage_perc", "vllm:gpu_cache_usage_perc"]
WACHT_NAMEN = ["vllm:num_requests_waiting"]

_CACHE = {}


def prompts():
    if "prompts" not in _CACHE:
        with open(os.path.join(DATA, "prompts.json"), encoding="utf-8") as fh:
            _CACHE["prompts"] = json.load(fh)["prompts"]
    return _CACHE["prompts"]


def wijken():
    if "wijken" not in _CACHE:
        try:
            with open(GEDEELD, encoding="utf-8") as fh:
                _CACHE["wijken"] = json.load(fh)["wijken"]
        except (OSError, KeyError, ValueError):
            _CACHE["wijken"] = ["Oude Centrum", "Oosterhaven", "De Weiden"]
    return _CACHE["wijken"]


def label(n):
    return f"{n / 1000:g}k"


def _lijst(v, standaard):
    if v is None:
        return list(standaard)
    return list(v) if isinstance(v, (list, tuple)) else [v]


# ---------------------------------------------------------------- één verzoek meten

def meting(a, max_tokens):
    """Meetgegevens van één gestreamd antwoord.

    Een denkstap zonder zichtbaar antwoord is hier GEEN meetfout: tokens zijn tokens. Een
    afgekapt antwoord (finish_reason 'length') is juist de bedoeling.
    """
    mf = meetfout.meetfout(a, lengte_ok=True)
    if mf == "denken_zonder_antwoord":
        mf = None
    ct = (a.usage or {}).get("completion_tokens")
    geschat = False
    if ct is None and a.token_tijden:
        ct, geschat = len(a.token_tijden), True     # zonder usage: delta's tellen (onderschatting mogelijk)
    ct = ct or 0
    decode = None
    if ct > 1 and a.ttft_s is not None and a.token_tijden and a.token_tijden[-1] > a.ttft_s:
        decode = (ct - 1) / (a.token_tijden[-1] - a.ttft_s)
    return {"ttft_s": a.ttft_s, "latency_s": a.latency_s, "completion_tokens": ct,
            "tokens_geschat": geschat, "decode_tok_s": round(decode, 1) if decode else None,
            "max_gehaald": ct >= max_tokens, "finish_reason": a.finish_reason, "meetfout": mf,
            "http_status": a.http_status, "fout": (a.fout or "")[:200] or None}


def _vraag(ctx, tekst, max_tokens, extra, timeout, temperatuur=TEMPERATUUR):
    return ctx.chat([{"role": "user", "content": tekst}], stream=True, temperature=temperatuur,
                    max_tokens=max_tokens, timeout=timeout, pogingen=1, **extra)


# ---------------------------------------------------------------- opwarmen

def _opwarmen(ctx, n, extra, timeout, opm):
    metingen = []
    for i in range(n):
        p = prompts()[i % len(prompts())]
        a = _vraag(ctx, p["tekst"], OPWARM_TOKENS, extra, timeout)
        if a.http_status == 400 and "ignore_eos" in extra:
            opm.append("De server weigerde ignore_eos (HTTP 400); alle metingen zijn zonder die parameter gedaan. "
                       "Verzoeken kunnen dan eerder stoppen dan max_tokens: zie max_tokens_gehaald.")
            ctx.log("server kent ignore_eos niet (HTTP 400): verder zonder")
            extra = {k: v for k, v in extra.items() if k != "ignore_eos"}
            a = _vraag(ctx, p["tekst"], OPWARM_TOKENS, extra, timeout)
        metingen.append({"ttft_s": a.ttft_s, "latency_s": a.latency_s, "fout": (a.fout or "")[:200] or None})
    if any(m["fout"] for m in metingen):
        opm.append("Een of meer opwarmverzoeken mislukten; controleer of de server goed draait.")
    uit = {"verzoeken": n, "metingen": metingen}
    if metingen:
        uit["eerste_ttft_s"], uit["laatste_ttft_s"] = metingen[0]["ttft_s"], metingen[-1]["ttft_s"]
    return uit, extra


# ---------------------------------------------------------------- KV uit /metrics

def _metrics_namen(ctx):
    tekst = client.metrics(ctx.arm, timeout=10)
    if tekst is None:
        return None, None, "geen /metrics op dit endpoint"
    kv_namen = _lijst(ctx.optie("metrics_kv"), []) + KV_NAMEN
    wacht_namen = _lijst(ctx.optie("metrics_wachtend"), []) + WACHT_NAMEN
    kv = next((n for n in kv_namen if client.metric_som(tekst, n) is not None), None)
    wacht = next((n for n in wacht_namen if client.metric_som(tekst, n) is not None), None)
    return kv, wacht, ("gevonden" if kv or wacht else "/metrics zonder bekende namen")


class Peiler:
    """Leest /metrics op de achtergrond zolang het hoogste niveau loopt en onthoudt de pieken."""

    def __init__(self, arm, kv_naam, wacht_naam, interval=0.5):
        self.arm, self.kv_naam, self.wacht_naam, self.interval = arm, kv_naam, wacht_naam, interval
        self.kv, self.wacht = [], []
        self._stop = threading.Event()
        self._draad = None

    def _lus(self):
        while not self._stop.is_set():
            tekst = client.metrics(self.arm, timeout=5)
            if tekst:
                if self.kv_naam:
                    v = client.metric_som(tekst, self.kv_naam)
                    if v is not None:
                        self.kv.append(v)
                if self.wacht_naam:
                    v = client.metric_som(tekst, self.wacht_naam)
                    if v is not None:
                        self.wacht.append(v)
            self._stop.wait(self.interval)

    def __enter__(self):
        if self.kv_naam or self.wacht_naam:
            self._draad = threading.Thread(target=self._lus, daemon=True)
            self._draad.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        if self._draad:
            self._draad.join(timeout=10)


# ---------------------------------------------------------------- decode bij gelijktijdigheid

def _niveau(ctx, c, n_runs, golven, min_verzoeken, max_tokens, extra, timeout):
    ps = prompts()
    n = max(c * golven, min_verzoeken)
    runs, alle = [], []
    for r in range(n_runs):
        keuze = [ps[(r * n + i) % len(ps)] for i in range(n)]

        def een(p):
            m = meting(_vraag(ctx, p["tekst"], max_tokens, extra, timeout), max_tokens)
            m["prompt"] = p["id"]
            return m

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=c) as ex:
            ms = list(ex.map(een, keuze))
        wand = time.perf_counter() - t0
        tokens = sum(m["completion_tokens"] for m in ms if not m["meetfout"])
        runs.append({"run": r + 1, "wandtijd_s": round(wand, 3), "tokens": tokens,
                     "doorvoer_tok_s": round(tokens / wand, 1) if wand > 0 else None})
        for m in ms:
            m.update({"soort": "decode", "niveau": c, "run": r + 1})
        alle.extend(ms)
        ctx.log(f"c={c:<3d} run {r + 1}: {tokens} tokens in {wand:.1f} s = {tokens / wand if wand else 0:.1f} tok/s")
    ok = [m for m in alle if not m["meetfout"]]
    doorvoer = [x["doorvoer_tok_s"] for x in runs]
    return {"niveau": c, "verzoeken_per_run": n, "runs": runs,
            "doorvoer_gem_tok_s": stats.gemiddelde(doorvoer), "doorvoer_cv": stats.cv(doorvoer),
            "decode_per_verzoek_mediaan_tok_s": stats.mediaan([m["decode_tok_s"] for m in ok]),
            "ttft_p50_s": stats.percentiel([m["ttft_s"] for m in ok], 50),
            "ttft_p95_s": stats.percentiel([m["ttft_s"] for m in ok], 95),
            "max_tokens_gehaald": stats.deel(sum(m["max_gehaald"] for m in ok), len(ok)),
            "meetfouten": meetfout.tel(m["meetfout"] for m in alle)["totaal"]}, alle


# ---------------------------------------------------------------- prefill

ONDERWERPEN = ["De aanvraag", "Het verzoek", "De melding", "Het bezwaar", "De subsidieaanvraag", "Het advies",
               "De klacht", "Het raadsvoorstel", "De offerte", "Het verslag", "De vergunningaanvraag", "De vraag"]
WERKWOORDEN = ["is ontvangen door", "wordt behandeld door", "is doorgestuurd naar", "ligt ter beoordeling bij",
               "is afgerond door", "wacht op een reactie van", "is teruggestuurd naar"]
AFDELINGEN = ["team Vergunningen", "het sociaal team", "de afdeling Belastingen", "team Openbare Ruimte",
              "de griffie", "het klantcontactcentrum", "team Burgerzaken", "team Wijkbeheer"]
DETAILS = ["De termijn loopt tot {d} {m}.", "Het zaaknummer is {n}.", "Er zijn {k} bijlagen toegevoegd.",
           "De behandelaar belt de aanvrager terug.", "Er is aanvullende informatie gevraagd.",
           "Het dossier is compleet.", "De aanvrager krijgt binnen {k} weken bericht."]
MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
           "oktober", "november", "december"]


def _logboek(n_tekens, rnd):
    regels, tot, i = [], 0, 1
    while tot < n_tekens:
        r = (f"{i}. {rnd.choice(ONDERWERPEN)} uit {rnd.choice(wijken())} {rnd.choice(WERKWOORDEN)} "
             f"{rnd.choice(AFDELINGEN)}. " + rnd.choice(DETAILS).format(
                 d=rnd.randint(1, 28), m=rnd.choice(MAANDEN), n=rnd.randint(10000, 99999), k=rnd.randint(2, 9)))
        regels.append(r)
        tot += len(r) + 1
        i += 1
    return "\n".join(regels)


def prefill_prompt(n_tekens, kenmerk):
    """Unieke lange prompt: het kenmerk staat vooraan, zodat geen enkel voorvoegsel uit een cache komt."""
    return (f"Kenmerk {kenmerk}. Hieronder staat een logboek van binnengekomen zaken bij de gemeente "
            f"Voorbeeldstad.\n\n{_logboek(n_tekens, random.Random(kenmerk))}\n\n"
            "Hoeveel regels telt dit logboek? Antwoord met één getal.")


def _prefill_een(ctx, doel, kal, timeout):
    kenmerk = uuid.uuid4().hex[:12]
    kop = len(prefill_prompt(0, kenmerk))
    tekst = prefill_prompt(max(0, int((doel - kal["overhead_tokens"]) * kal["tekens_per_token"]) - kop), kenmerk)
    t0 = time.perf_counter()
    a = _vraag(ctx, tekst, 1, {}, timeout, temperatuur=0)
    ttft = a.ttft_s if a.ttft_s is not None else (a.latency_s if not a.fout else None)
    return a, t0, ttft


def _kalibreer_prefill(ctx, timeout):
    p1, p2 = prefill_prompt(4000, uuid.uuid4().hex[:12]), prefill_prompt(12000, uuid.uuid4().hex[:12])
    a1 = _vraag(ctx, p1, 1, {}, timeout, temperatuur=0)
    a2 = _vraag(ctx, p2, 1, {}, timeout, temperatuur=0)
    t1, t2 = (a1.usage or {}).get("prompt_tokens"), (a2.usage or {}).get("prompt_tokens")
    if t1 and t2 and t2 > t1:
        tpt = (len(p2) - len(p1)) / (t2 - t1)
        return {"tekens_per_token": round(tpt, 3), "overhead_tokens": round(max(0.0, t1 - len(p1) / tpt)), "bron": "gemeten"}
    return {"tekens_per_token": 3.5, "overhead_tokens": 100, "bron": "schatting", "fout": a1.fout or a2.fout}


def _prefill(ctx, lengtes, n_runs, grens, timeout, opm):
    kal = _kalibreer_prefill(ctx, timeout)
    if kal["bron"] != "gemeten":
        opm.append("Prefill: kalibratie mislukt" + (f" ({kal['fout'][:80]})" if kal.get("fout") else
                   " (geen usage.prompt_tokens van de server)") + "; zonder prompt_tokens is de dekking niet te "
                   "controleren en gelden prefill-metingen als ongeldig.")
    per, items = [], []
    for T in lengtes:
        if grens and T + 16 > grens:
            opm.append(f"Prefill {label(T)} overgeslagen: past niet binnen de contextgrens {grens}.")
            continue
        doel = T * 1.02 if (grens is None or T * 1.02 + 16 <= grens) else T
        ms = []
        for r in range(n_runs):
            a, _, ttft = _prefill_een(ctx, doel, kal, timeout)
            pt = (a.usage or {}).get("prompt_tokens")
            mf = meetfout.meetfout(a, lengte_ok=True, tool_ok=True)
            mf = None if mf in ("leeg", "denken_zonder_antwoord") else mf    # één token kan leeg ogen
            geldig = bool(pt and ttft and not mf and pt >= PREFILL_DEKKING * T)
            m = {"soort": "prefill", "doel_tokens": T, "run": r + 1, "prompt_tokens": pt, "ttft_s": ttft,
                 "prefill_tok_s": round(pt / ttft, 1) if pt and ttft else None, "geldig": geldig,
                 "meetfout": mf, "fout": (a.fout or "")[:200] or None}
            ms.append(m)
            ctx.log(f"prefill {label(T)} run {r + 1}: {pt or '?'} tokens, TTFT {ttft or 0:.2f} s"
                    + ("" if geldig else "  (ongeldig)"))
        items.extend(ms)
        geldige = [m["prefill_tok_s"] for m in ms if m["geldig"]]
        if not geldige and any(m["prompt_tokens"] for m in ms):
            opm.append(f"Prefill {label(T)}: prompt_tokens onder {100 * PREFILL_DEKKING:.0f}% van het doel "
                       f"(gemeten {max(m['prompt_tokens'] or 0 for m in ms)}); de server kapt de prompt mogelijk af.")
        if geldige:
            status = "geldig"
        elif all(m["meetfout"] for m in ms):
            status = "mislukt (meetfout)"
        elif not any(m["prompt_tokens"] for m in ms):
            status = "onbekend (geen usage)"
        else:
            status = "ongeldig (dekking)"
        per.append({"doel_tokens": T, "status": status,
                    "prefill_gem_tok_s": stats.gemiddelde(geldige) if geldige else None,
                    "prefill_cv": stats.cv(geldige) if geldige else None, "geldig": stats.deel(len(geldige), len(ms)),
                    "ttft_gem_s": stats.gemiddelde([m["ttft_s"] for m in ms])})
    return {"kalibratie": kal, "lengtes": per}, items


# ---------------------------------------------------------------- decode tijdens prefill

def tel_vensters(stromen, t_start, duur):
    """Telt decode-tokens in het prefill-venster [t_start, t_start+duur) tegenover een even lang
    venster ervoor. stromen: [{"tijden": [absolute tijden per delta], "tokens_per_delta": float}].

    Waarom tellen en niet de mediaan van de tijd tussen tokens: een stroom die tijdens een prefill
    een seconde stilvalt, heeft daarna weer honderden korte tussenpozen; de mediaan verandert
    nauwelijks, het aantal tokens in het venster wel.
    """
    eerste = [s["tijden"][0] for s in stromen if s["tijden"]]
    t_alle = max(eerste) if len(eerste) == len(stromen) and eerste else None
    begin = max(t_start - duur, t_alle) if t_alle is not None else t_start
    venster_ervoor = max(0.0, t_start - begin)
    ervoor = sum(s["tokens_per_delta"] * sum(1 for t in s["tijden"] if begin <= t < t_start) for s in stromen)
    tijdens = sum(s["tokens_per_delta"] * sum(1 for t in s["tijden"] if t_start <= t < t_start + duur)
                  for s in stromen)
    tempo_ervoor = ervoor / venster_ervoor if venster_ervoor > 0 else None
    tempo_tijdens = tijdens / duur if duur > 0 else None
    gaten = [b - a for s in stromen for a, b in zip(s["tijden"], s["tijden"][1:])]
    return {"venster_s": round(duur, 3), "venster_ervoor_s": round(venster_ervoor, 3),
            "tokens_ervoor": round(ervoor, 1), "tokens_tijdens": round(tijdens, 1),
            "tok_s_ervoor": round(tempo_ervoor, 1) if tempo_ervoor is not None else None,
            "tok_s_tijdens": round(tempo_tijdens, 1) if tempo_tijdens is not None else None,
            "verhouding": round(tempo_tijdens / tempo_ervoor, 3) if tempo_ervoor else None,
            "venster_gedekt": all(s["tijden"] and s["tijden"][-1] >= t_start + duur for s in stromen),
            "mediaan_tussentijd_ms": round(1000 * stats.mediaan(gaten), 1) if gaten else None,
            "langste_gat_ms": round(1000 * max(gaten), 1) if gaten else None}


def _verdringing(ctx, n_stromen, doel, kal, p_schat, decode_schat, ttft_schat, extra, timeout, opm):
    wacht = max(1.0, 1.5 * p_schat) + ttft_schat
    nodig = wacht + 1.3 * p_schat + 0.5
    mt = int(min(8192, max(64, decode_schat * nodig * 1.3)))
    ps = prompts()
    starts, uitkomst = [None] * n_stromen, [None] * n_stromen

    def stroom(i):
        starts[i] = time.perf_counter()
        uitkomst[i] = _vraag(ctx, ps[(i * 5 + 3) % len(ps)]["tekst"], mt, extra, timeout)

    draden = [threading.Thread(target=stroom, args=(i,), daemon=True) for i in range(n_stromen)]
    for d in draden:
        d.start()
    time.sleep(wacht)
    a_p, t_ps, ttft = _prefill_een(ctx, doel, kal, timeout)
    for d in draden:
        d.join(timeout=timeout + 30)
    if not ttft or any(a is None or a.fout for a in uitkomst):
        opm.append("Verdringing: meting mislukt (een stroom of de prefill gaf een fout).")
        return {"gelukt": False, "fout": (a_p.fout or "")[:200] or None}
    stromen = []
    for a, t0 in zip(uitkomst, starts):
        ct = (a.usage or {}).get("completion_tokens") or len(a.token_tijden)
        stromen.append({"tijden": [t0 + t for t in a.token_tijden],
                        "tokens_per_delta": ct / len(a.token_tijden) if a.token_tijden else 0.0})
    uit = tel_vensters(stromen, t_ps, ttft)
    uit.update({"gelukt": True, "stromen": n_stromen, "max_tokens_stroom": mt, "prefill_tokens":
                (a_p.usage or {}).get("prompt_tokens"), "wacht_voor_prefill_s": round(wacht, 2)})
    if not uit["venster_gedekt"]:
        opm.append("Verdringing: niet alle stromen liepen tot het einde van het prefill-venster (te vroeg gestopt). "
                   "Zet ignore_eos=true als de server dat kent, anders is de verhouding te gunstig of onbetrouwbaar.")
    if uit["venster_ervoor_s"] < 0.5 * uit["venster_s"]:
        opm.append("Verdringing: het venster voor de prefill was korter dan bedoeld; vergelijking per seconde.")
    return uit


# ---------------------------------------------------------------- stress

def _serverfout(m):
    return bool(m["fout"]) and (m["http_status"] is None or m["http_status"] >= 500)


def _stress(ctx, max_c, fase_s, p95_grens, foutgrens, max_tokens, extra, timeout):
    niveaus, c = [], 1
    while c < max_c:
        niveaus.append(c)
        c *= 2
    niveaus.append(max_c)
    ps = prompts()
    fasen, reden, afgebroken = [], None, None
    for c in niveaus:
        stop, slot, res = threading.Event(), threading.Lock(), []
        eind = time.perf_counter() + fase_s

        def werker(w):
            i = 0
            while time.perf_counter() < eind and not stop.is_set():
                a = _vraag(ctx, ps[(w + i * c) % len(ps)]["tekst"], max_tokens, extra, timeout)
                i += 1
                m = {"latency_s": a.latency_s, "ttft_s": a.ttft_s, "http_status": a.http_status,
                     "fout": (a.fout or "")[:120] or None,
                     "tokens": (a.usage or {}).get("completion_tokens") or 0}
                with slot:
                    res.append(m)
                if _serverfout(m):
                    stop.set()

        t0 = time.perf_counter()
        draden = [threading.Thread(target=werker, args=(w,), daemon=True) for w in range(c)]
        for d in draden:
            d.start()
        for d in draden:
            d.join()
        wand = time.perf_counter() - t0
        goed = [m for m in res if not m["fout"]]
        n_fout = len(res) - len(goed)
        p95 = stats.percentiel([m["latency_s"] for m in goed], 95)
        fase = {"gelijktijdig": c, "verzoeken": len(res), "fouten": n_fout,
                "foutpercentage": round(100 * n_fout / len(res), 1) if res else None,
                "latency_p50_s": stats.percentiel([m["latency_s"] for m in goed], 50), "latency_p95_s": p95,
                "doorvoer_tok_s": round(sum(m["tokens"] for m in goed) / wand, 1) if wand > 0 else None,
                "voorbeeldfout": next((m["fout"] for m in res if m["fout"]), None)}
        if any(_serverfout(m) for m in res):
            reden = "serverfout (HTTP 5xx of verbroken verbinding)"
        elif res and n_fout / len(res) > foutgrens:
            reden = f"foutpercentage {100 * n_fout / len(res):.0f}% > {100 * foutgrens:.0f}%"
        elif p95 is not None and p95 > p95_grens:
            reden = f"p95-latency {p95:.1f} s > grens {p95_grens:g} s"
        ctx.log(f"stress c={c}: {len(res)} verzoeken, {n_fout} fouten, p95 {p95 or 0:.1f} s"
                + (f"  -> AFGEBROKEN: {reden}" if reden else ""))
        if reden:
            fase["afgebroken"] = reden
            afgebroken = c
        fasen.append(fase)
        if reden:
            break
    return {"fasen": fasen, "afgebroken_bij_c": afgebroken, "reden": reden,
            "hoogste_fase_zonder_problemen": max([f["gelijktijdig"] for f in fasen if "afgebroken" not in f], default=None),
            "server_reageert_na_afloop": client.modellen(ctx.arm, timeout=15) is not None}


# ---------------------------------------------------------------- run

def contextgrens(ctx):
    lijst = client.modellen(ctx.arm) or []
    for m in lijst:
        if m.get("id") == ctx.arm.model or len(lijst) == 1:
            for k in ("max_model_len", "context_length", "max_context_length", "context_window"):
                v = m.get(k)
                if isinstance(v, (int, float)) and v > 0:
                    return int(v)
    return None


def run(ctx):
    snel = ctx.snel
    opm = []
    onderdelen = _lijst(ctx.optie("onderdelen"), ONDERDELEN)
    max_tokens = int(ctx.optie("max_tokens", MAX_TOKENS))
    timeout = float(ctx.optie("timeout_s") or ctx.arm.timeout_s)
    n_runs = max(int(ctx.runs or 1), 2 if snel else 3)
    golven = int(ctx.optie("golven", 1 if snel else 2))
    min_verzoeken = int(ctx.optie("min_verzoeken", 2 if snel else 4))
    max_c = int(ctx.optie("max_gelijktijdig", MAX_GELIJKTIJDIG))
    gevraagd = sorted({int(c) for c in _lijst(ctx.optie("niveaus"), NIVEAUS_SNEL if snel else NIVEAUS)})
    niveaus = [c for c in gevraagd if 1 <= c <= max_c]
    ctx.log(f"gekozen maximum gelijktijdigheid: {max_c} (optie max_gelijktijdig); niveaus: {niveaus}")
    if len(niveaus) < len(gevraagd):
        opm.append(f"Niveaus boven max_gelijktijdig={max_c} overgeslagen: "
                   + ", ".join(str(c) for c in gevraagd if c not in niveaus) + ".")
    extra = {"ignore_eos": True} if ctx.optie("ignore_eos") else {}
    grens = contextgrens(ctx)
    items = []

    opwarm, extra = _opwarmen(ctx, int(ctx.optie("opwarmen", 1 if snel else 3)), extra, timeout, opm)

    # decode + KV-piek tijdens het hoogste niveau
    kv_naam, wacht_naam, kv_status = _metrics_namen(ctx)
    peiler = Peiler(ctx.arm, kv_naam, wacht_naam, float(ctx.optie("metrics_interval_s", 0.5)))
    resultaten = []
    if "decode" in onderdelen:
        for c in niveaus:
            if c == max(niveaus):
                with peiler:
                    agg, ms = _niveau(ctx, c, n_runs, golven, min_verzoeken, max_tokens, extra, timeout)
            else:
                agg, ms = _niveau(ctx, c, n_runs, golven, min_verzoeken, max_tokens, extra, timeout)
            resultaten.append(agg)
            items.extend(ms)

    prefill = None
    lengtes = [int(x) for x in _lijst(ctx.optie("prefill_lengtes"), PREFILL_SNEL if snel else PREFILL)]
    if "prefill" in onderdelen:
        prefill, pi = _prefill(ctx, lengtes, n_runs, grens, timeout, opm)
        items.extend(pi)

    verdringing = None
    if ctx.optie("verdringing") and "verdringing" in onderdelen:
        if prefill is None or not prefill["lengtes"]:
            prefill_v, pi = _prefill(ctx, lengtes[-1:], 1, grens, timeout, opm)
            items.extend(pi)
        else:
            prefill_v = prefill
        if prefill_v["lengtes"]:
            laatste = prefill_v["lengtes"][-1]
            c1 = next((r for r in resultaten if r["niveau"] == min(niveaus)), None) if resultaten else None
            verdringing = _verdringing(
                ctx, int(ctx.optie("verdringing_stromen", 2 if snel else 4)), laatste["doel_tokens"],
                prefill_v["kalibratie"], laatste["ttft_gem_s"] or 5.0,
                (c1 or {}).get("decode_per_verzoek_mediaan_tok_s") or 30.0,
                (c1 or {}).get("ttft_p95_s") or 1.0, extra, timeout, opm)
            ctx.log(f"verdringing: verhouding decode tijdens/voor prefill = {verdringing.get('verhouding')}")

    stress = None
    if ctx.optie("stress") and "stress" in onderdelen:
        expliciet = "stress_max" in ctx.opties
        s_max = int(ctx.optie("stress_max", STRESS_GRENS)) if expliciet else STRESS_GRENS
        if s_max > STRESS_GRENS:
            opm.append(f"Stresstest: stress_max={s_max} is expliciet boven de standaardgrens {STRESS_GRENS} gekozen.")
        stress = _stress(ctx, max(1, s_max), float(ctx.optie("stress_fase_s", 15 if snel else 60)),
                         float(ctx.optie("stress_p95_s", STRESS_P95_S)),
                         float(ctx.optie("stress_foutgrens", STRESS_FOUTGRENS)), max_tokens, extra, timeout)
        if stress["afgebroken_bij_c"]:
            opm.append(f"Stresstest afgebroken bij {stress['afgebroken_bij_c']} gelijktijdige verzoeken: {stress['reden']}.")

    # samenvatting: belangrijkste maat (doorvoer per niveau) bovenaan
    samen = {}
    for r in resultaten:
        samen[f"doorvoer_c{r['niveau']}_tok_s"] = r["doorvoer_gem_tok_s"]
    for r in resultaten:
        soort = "alleen" if r["niveau"] == 1 else "onder_last"
        samen[f"ttft_p50_{soort}_c{r['niveau']}_s"] = r["ttft_p50_s"]
        samen[f"decode_per_verzoek_{soort}_c{r['niveau']}_tok_s"] = r["decode_per_verzoek_mediaan_tok_s"]
    for p in (prefill or {}).get("lengtes", []):
        samen[f"prefill_{label(p['doel_tokens'])}_tok_s"] = (p["prefill_gem_tok_s"] if p["prefill_gem_tok_s"] is not None
                                                             else p["status"])
    for r in resultaten:
        samen[f"cv_doorvoer_c{r['niveau']}"] = r["doorvoer_cv"]
    dec = [m for m in items if m.get("soort") == "decode" and not m["meetfout"]]
    if resultaten:
        samen["max_tokens_gehaald"] = stats.deel(sum(m["max_gehaald"] for m in dec), len(dec))
    samen["kv_piek_pct"] = (round(100 * max(peiler.kv), 1) if max(peiler.kv) <= 1.0 else max(peiler.kv)) if peiler.kv \
        else "onbekend"
    samen["wachtend_piek"] = max(peiler.wacht) if peiler.wacht else "onbekend"
    if verdringing is not None:
        samen["decode_tijdens_prefill_verhouding"] = verdringing.get("verhouding") if verdringing.get("gelukt") else "mislukt"
    if stress is not None:
        samen["stress_afgebroken_bij_c"] = stress["afgebroken_bij_c"] or "niet afgebroken"
    alle_mf = [m["meetfout"] for m in items]
    samen["meetfouten"] = sum(1 for x in alle_mf if x)

    instellingen = {"temperature": TEMPERATUUR, "max_tokens": max_tokens, "stream": True,
                    "ignore_eos": bool(extra.get("ignore_eos")), "niveaus": niveaus, "max_gelijktijdig": max_c,
                    "runs_per_niveau": n_runs, "golven": golven, "min_verzoeken": min_verzoeken,
                    "opwarmen": opwarm["verzoeken"], "prompts": len(prompts()),
                    "prefill_lengtes": lengtes if "prefill" in onderdelen else [], "onderdelen": onderdelen}
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE, samenvatting=samen, meetfouten=meetfout.tel(alle_mf),
        instellingen=instellingen, items=items,
        extra={"niveaus": resultaten, "opwarmen": opwarm, "prefill": prefill, "verdringing": verdringing,
               "kv": {"status": kv_status, "kv_metriek": kv_naam, "wachtend_metriek": wacht_naam,
                      "metingen": len(peiler.kv), "piek_ruw": max(peiler.kv) if peiler.kv else None},
               "stress": stress, "opmerkingen": opm})


# ---------------------------------------------------------------- schijnserver

_ACTIEF = []                 # geschatte eindtijden van lopende schijnverzoeken (voor schijn-metrics en drukte)
_ACTIEF_SLOT = threading.Lock()


def _actief(nu):
    with _ACTIEF_SLOT:
        _ACTIEF[:] = [e for e in _ACTIEF if e > nu]
        return len(_ACTIEF)


def _registreer(eind):
    with _ACTIEF_SLOT:
        _ACTIEF.append(eind)


def schijn_metrics():
    """Prometheus-tekst zoals een inference-server die zou geven; het KV-gebruik groeit met de drukte."""
    n = _actief(time.time())
    return ("# TYPE vllm:kv_cache_usage_perc gauge\n"
            f'vllm:kv_cache_usage_perc{{model_name="schijn"}} {min(0.97, 0.02 + 0.05 * n):.3f}\n'
            "# TYPE vllm:num_requests_waiting gauge\n"
            f'vllm:num_requests_waiting{{model_name="schijn"}} {max(0, n - 24)}\n')


class _Tempo:
    """Tokens per seconde die tijdens een gesimuleerde prefill instort. De schijnserver wacht na elk
    stukje van drie tokens 3 / tokens_per_s seconden; dit object levert die deling, afhankelijk van
    of er op dat moment een prefill loopt."""

    def __init__(self, staat, tps, stil_tps):
        self.staat, self.tps, self.stil_tps = staat, tps, stil_tps

    def __bool__(self):
        return True

    def __rtruediv__(self, x):
        return x / (self.stil_tps if time.time() < self.staat["stil_tot"] else self.tps)


def maak_responder(tps=500.0, ttft=0.2, prefill_tps=4000.0, koude_start=0.0, stil_tps=None, vroeg_stop_elke=0,
                   fout_500_elke=0, prompt_max=None, weiger_ignore_eos=False, druk=0.0, overbelast_vanaf=None,
                   fout_400_elke=0):
    """Nepserver met bekende timing: TTFT = ttft, daarna tps tokens/s; prefill duurt prompt_tokens/prefill_tps.

    koude_start       extra wachttijd op het allereerste antwoord (opwarmeffect)
    stil_tps          decode valt tijdens een prefill terug naar dit tempo (verdringing)
    vroeg_stop_elke   elk k-de meetverzoek stopt na een derde van max_tokens
    fout_500_elke     elk k-de meetverzoek geeft HTTP 500
    prompt_max        server kapt prompts af op zoveel tokens (dekkingsfout)
    weiger_ignore_eos HTTP 400 als ignore_eos wordt meegestuurd
    druk              tempo en TTFT verslechteren met het aantal lopende verzoeken
    overbelast_vanaf  HTTP 500 zodra er zoveel verzoeken lopen
    fout_400_elke     elk k-de verzoek geeft HTTP 400 (voor het foutpercentage in de stresstest)
    """
    staat = {"stil_tot": 0.0, "warm": False, "n": 0, "n_meet": 0}
    slot = threading.Lock()

    def responder(body):
        nu = time.time()
        mt = int(body.get("max_tokens") or 16)
        with slot:
            staat["n"] += 1
            nr = staat["n"]
        actief = _actief(nu)
        if weiger_ignore_eos and "ignore_eos" in body:
            return {"status": 400, "fout_tekst": "onbekende parameter: ignore_eos"}
        if fout_400_elke and nr % fout_400_elke == 0:
            return {"status": 400, "fout_tekst": "ongeldig verzoek"}
        if overbelast_vanaf is not None and actief >= overbelast_vanaf:
            return {"status": 500, "fout_tekst": "server overbelast"}
        if mt == 1:  # prefill-meting
            pt = len(alle_tekst(body)) // 4
            if prompt_max:
                pt = min(pt, prompt_max)
            duur = pt / prefill_tps
            if stil_tps:
                with slot:
                    staat["stil_tot"] = max(staat["stil_tot"], nu + duur)
            _registreer(nu + duur)
            return {"content": "7", "prompt_tokens": pt, "completion_tokens": 1, "finish_reason": "length",
                    "vertraging": round(duur, 4)}
        with slot:
            koud = 0.0 if staat["warm"] else koude_start
            staat["warm"] = True
            if mt >= 100:
                staat["n_meet"] += 1
            nm = staat["n_meet"] if mt >= 100 else 0
        if fout_500_elke and nm and nm % fout_500_elke == 0:
            return {"status": 500, "fout_tekst": "interne fout"}
        n, fin = mt, "length"
        if vroeg_stop_elke and nm and nm % vroeg_stop_elke == 0:
            n, fin = max(2, mt // 3), "stop"
        tempo = tps / (1 + druk * actief)
        wacht = ttft * (1 + druk * actief) + koud
        _registreer(nu + wacht + n / tempo)
        return {"content": ("tok " * n)[:4 * n], "completion_tokens": n, "finish_reason": fin,
                "vertraging": round(wacht, 4), "tokens_per_s": _Tempo(staat, tempo, stil_tps) if stil_tps else tempo}

    return responder


def orakel(body):
    """Ideale server: vaste TTFT en vast tempo, geen verdringing, geen fouten."""
    return _ORAKEL(body)


def foutief(body):
    """Server met de valkuilen die deze suite moet vangen (zie maak_responder)."""
    return _FOUTIEF(body)


ORAKEL_INSTELLING = {"tps": 500.0, "ttft": 0.2, "prefill_tps": 4000.0}
FOUTIEF_INSTELLING = {"tps": 500.0, "ttft": 0.2, "prefill_tps": 4000.0, "koude_start": 1.5, "stil_tps": 15.0,
                      "vroeg_stop_elke": 3, "fout_500_elke": 5, "prompt_max": 1500, "weiger_ignore_eos": True}
_ORAKEL = maak_responder(**ORAKEL_INSTELLING)
_FOUTIEF = maak_responder(**FOUTIEF_INSTELLING)


def voorbeeld_responders():
    return [("voorbeeldmodel-a", maak_responder(tps=480.0, ttft=0.12, prefill_tps=6000.0, koude_start=1.0, druk=0.05)),
            ("voorbeeldmodel-b", maak_responder(tps=420.0, ttft=0.25, prefill_tps=3500.0, koude_start=2.0, druk=0.12,
                                                stil_tps=20.0, vroeg_stop_elke=6, overbelast_vanaf=5))]


VOORBEELD_SERVER = {"max_model_len": 32768, "metrics": schijn_metrics}
VOORBEELD_OPTIES = {"verdringing": True, "stress": True, "stress_max": 6, "stress_fase_s": 1.5}


# ---------------------------------------------------------------- zelftest

def _binnen(x, doel, marge):
    return x is not None and abs(x - doel) <= marge * doel


def zelftest():
    t = Toets()
    mod = sys.modules[__name__]

    # pure telling van het prefill-venster met bekende tijden: 10 delta's per seconde, gat van 1 s bij t=5
    tijden = [i / 10 for i in range(50)] + [6.0 + i / 10 for i in range(40)]
    v = tel_vensters([{"tijden": tijden, "tokens_per_delta": 2.0}], 5.0, 1.0)
    t.check("telling: 20 tokens ervoor, 0 tijdens het gat", v["tokens_ervoor"] == 20 and v["tokens_tijdens"] == 0, v)
    t.check("telling: verhouding 0 bij volledig stilvallen", v["verhouding"] == 0, v["verhouding"])
    t.check("telling: mediaan tussentijd verbergt het gat (100 ms), langste gat niet (1100 ms)",
            v["mediaan_tussentijd_ms"] == 100.0 and v["langste_gat_ms"] == 1100.0, v)
    gelijk = tel_vensters([{"tijden": [i / 10 for i in range(100)], "tokens_per_delta": 1.0}], 5.0, 1.0)
    t.check("telling: zonder gat verhouding 1", gelijk["verhouding"] == 1.0 and gelijk["venster_gedekt"], gelijk)

    # orakel: rekenkunde met bekende vertragingen (TTFT 0,2 s, 500 tok/s, prefill 4000 tok/s)
    gezien = {"ignore_eos": False}

    def kijk(body):
        gezien["ignore_eos"] |= bool(body.get("ignore_eos"))
        return orakel_vers(body)

    orakel_vers = maak_responder(**ORAKEL_INSTELLING)
    r = draai_tegen(mod, kijk, metrics=schijn_metrics,
                    opties={"ignore_eos": True, "verdringing": True, "niveaus": [1, 4, 64], "max_gelijktijdig": 4})
    s, niv = r["samenvatting"], {x["niveau"]: x for x in r["niveaus"]}
    t.check("orakel: niveau boven max_gelijktijdig overgeslagen en gemeld",
            r["instellingen"]["niveaus"] == [1, 4] and any("64" in o for o in r["opmerkingen"]), r["opmerkingen"])
    t.check("orakel: ignore_eos meegestuurd", gezien["ignore_eos"] and r["instellingen"]["ignore_eos"], "")
    t.check("orakel: decode per verzoek c1 ~ 500 tok/s (+-15%)", _binnen(s["decode_per_verzoek_alleen_c1_tok_s"], 500, 0.15),
            s["decode_per_verzoek_alleen_c1_tok_s"])
    t.check("orakel: TTFT p50 c1 ~ 0,2 s", 0.18 <= (s["ttft_p50_alleen_c1_s"] or 0) <= 0.32, s["ttft_p50_alleen_c1_s"])
    verwacht_c4 = 4 * 400 / (0.2 + 399 / 500)
    t.check(f"orakel: doorvoer c4 ~ {verwacht_c4:.0f} tok/s (+-20%)", _binnen(s["doorvoer_c4_tok_s"], verwacht_c4, 0.20),
            s["doorvoer_c4_tok_s"])
    t.check("orakel: doorvoer c1 ~ 400 tok/s (+-20%)", _binnen(s["doorvoer_c1_tok_s"], 400 / (0.2 + 399 / 500), 0.20),
            s["doorvoer_c1_tok_s"])
    t.check("orakel: prefill 2k ~ 4000 tok/s (+-15%)", _binnen(s.get("prefill_2k_tok_s") if isinstance(
        s.get("prefill_2k_tok_s"), float) else None, 4000, 0.15), s.get("prefill_2k_tok_s"))
    t.check("orakel: alle verzoeken haalden max_tokens", s["max_tokens_gehaald"]["k"] == s["max_tokens_gehaald"]["n"] > 0,
            s["max_tokens_gehaald"])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: CV per niveau berekend (2 runs)", all(isinstance(s.get(f"cv_doorvoer_c{c}"), float) for c in (1, 4))
            and all(len(niv[c]["runs"]) == 2 for c in (1, 4)), s)
    t.check("orakel: KV-piek uit /metrics gelezen", isinstance(s["kv_piek_pct"], float) and s["kv_piek_pct"] > 2
            and r["kv"]["kv_metriek"] == KV_NAMEN[0], (s["kv_piek_pct"], r["kv"]))
    vd = r["verdringing"] or {}
    t.check("orakel: geen verdringing (verhouding 0,75-1,3, venster gedekt)",
            vd.get("gelukt") and 0.75 <= (vd.get("verhouding") or 0) <= 1.3 and vd.get("venster_gedekt"), vd)

    # zonder /metrics: KV onbekend
    z = draai_tegen(mod, maak_responder(**ORAKEL_INSTELLING), opties={"onderdelen": ["decode"], "niveaus": [1], "max_tokens": 100, "opwarmen": 0})
    t.check("zonder /metrics: KV-piek 'onbekend'", z["samenvatting"]["kv_piek_pct"] == "onbekend", z["samenvatting"])

    # foutief: elke valkuil gevangen
    f = draai_tegen(mod, maak_responder(**FOUTIEF_INSTELLING), metrics=schijn_metrics,
                    opties={"ignore_eos": True, "verdringing": True})
    fs = f["samenvatting"]
    t.check("fout: ignore_eos geweigerd -> zonder herhaald en gemeld",
            not f["instellingen"]["ignore_eos"] and any("ignore_eos" in o for o in f["opmerkingen"]), f["opmerkingen"])
    t.check("fout: trage koude start zat in het opwarmen", (f["opwarmen"].get("eerste_ttft_s") or 0) >= 1.4, f["opwarmen"])
    t.check("fout: koude start niet meegemeten in TTFT c1", (fs["ttft_p50_alleen_c1_s"] or 9) < 0.5, fs["ttft_p50_alleen_c1_s"])
    t.check("fout: HTTP 500 als meetfout geteld, niet als score", f["meetfouten"]["http"] == 2, f["meetfouten"])
    t.check("fout: vroeg gestopte verzoeken zichtbaar in max_tokens_gehaald",
            fs["max_tokens_gehaald"] == {"k": 6, "n": 10}, fs["max_tokens_gehaald"])
    t.check("fout: afgekapte prompt -> prefill ongeldig (dekking)", fs.get("prefill_2k_tok_s") == "ongeldig (dekking)",
            fs.get("prefill_2k_tok_s"))
    fv = f["verdringing"] or {}
    t.check("fout: decode valt stil tijdens prefill (verhouding < 0,5)",
            fv.get("gelukt") and fv.get("verhouding") is not None and fv["verhouding"] < 0.5, fv)

    # stress: met de juiste reden afgebroken, of netjes doorgelopen
    # max_tokens 100: elk verzoek duurt dan ~0,2 + 99/500 = 0,4 s
    basis = {"onderdelen": ["stress"], "stress": True, "stress_max": 4, "stress_fase_s": 0.5, "opwarmen": 0,
             "max_tokens": 100}
    a = draai_tegen(mod, maak_responder(**ORAKEL_INSTELLING), opties=basis)["stress"]
    t.check("stress: gezonde server loopt alle fasen door (1, 2, 4)",
            [x["gelijktijdig"] for x in a["fasen"]] == [1, 2, 4] and a["afgebroken_bij_c"] is None
            and a["server_reageert_na_afloop"], a)
    b = draai_tegen(mod, maak_responder(**ORAKEL_INSTELLING, overbelast_vanaf=3), opties=basis)["stress"]
    t.check("stress: serverfout -> afgebroken bij c=4", b["afgebroken_bij_c"] == 4 and "serverfout" in (b["reden"] or ""), b)
    c = draai_tegen(mod, maak_responder(**ORAKEL_INSTELLING), opties={**basis, "stress_p95_s": 0.25})["stress"]
    t.check("stress: p95 boven de grens -> afgebroken bij c=1", c["afgebroken_bij_c"] == 1 and "p95" in (c["reden"] or ""), c)
    d = draai_tegen(mod, maak_responder(**ORAKEL_INSTELLING, fout_400_elke=2), opties=basis)["stress"]
    t.check("stress: foutpercentage > 5% -> afgebroken", d["afgebroken_bij_c"] is not None
            and "foutpercentage" in (d["reden"] or ""), d)
    e = draai_tegen(mod, maak_responder(**ORAKEL_INSTELLING), opties={**basis, "stress_max": 32, "stress_fase_s": 0.1})
    t.check("stress: boven 16 alleen als stress_max expliciet is gezet (en gemeld)",
            e["stress"]["fasen"][-1]["gelijktijdig"] == 32 and any("boven de standaardgrens" in o for o in e["opmerkingen"]),
            [x["gelijktijdig"] for x in e["stress"]["fasen"]])
    return t
