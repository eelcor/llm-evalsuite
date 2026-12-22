"""Code schrijven, getoetst met VERBORGEN tests in een afgeschermde container.

Drie soorten opgaven (data/):
  - functies in drie moeilijkheidsgraden (tier 1-3, elk 5): het model krijgt een opdracht met een paar
    zichtbare voorbeelden en levert één module; verborgen tests (ruimer, met randgevallen) beslissen;
  - een backend-opgave: één bestand met http.server + sqlite3; de verborgen test start de server in de
    container op 127.0.0.1 en praat er via urllib mee;
  - agent-opgaven: een kleine repository die het model via tools (list_files, read_file, write_file,
    replace_in_file, run_tests, finish) moet repareren of uitbreiden; daarna draaien de verborgen tests.

Score per opgave: geslaagd als ALLE verborgen tests slagen. Daarnaast het aandeel geslaagde tests.
Een afgekapt antwoord (finish_reason length) telt als GEFAALD (afgekapte code is onbruikbaar) en staat
apart in de samenvatting. Andere meetfouten (verbinding, HTTP, leeg antwoord) tellen niet mee.

De code van het model draait nooit op de host: alleen in een wegwerpcontainer via evalsuite/sandbox.py
(geen netwerk, alleen-lezen, geen docker-socket). Bestanden schrijft de suite zelf, op de host, in een
tijdelijke werkmap; de container koppelt die alleen-lezen.
"""
import ast
import doctest
import functools
import io
import json
import os
import re
import shutil
import sys
import tempfile
import textwrap
import uuid
from concurrent.futures import ThreadPoolExecutor

from evalsuite import meetfout, rapport, sandbox, stats
from evalsuite.schijnserver import alle_tekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "code"
BESCHRIJVING = "code schrijven, getoetst met verborgen tests in een afgeschermde container (functies, backend, agent)"
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HIER, "data")
TIERS = (1, 2, 3)
VOLGORDE = {1: 0, 2: 1, 3: 2, "backend": 3, "agent": 4}

INSTRUCTIE_FUNCTIE = """Eisen aan je antwoord:
- Python 3.11, alleen de standaardbibliotheek.
- Geef de volledige oplossing, met alle imports, in één codeblok (```python ... ```).
- Je code wordt als module geïmporteerd en getest met verborgen tests die ruimer zijn dan de voorbeelden
  hierboven. Gebruik precies de naam `{naam}`. Zet eventuele voorbeeldaanroepen alleen in een
  `if __name__ == "__main__":`-blok."""

INSTRUCTIE_BACKEND = """Eisen aan je antwoord:
- Python 3.11, alleen de standaardbibliotheek.
- Geef het volledige bestand `{bestand}` in één codeblok (```python ... ```)."""

AGENT_SYSTEEM = """Je werkt als programmeur in een kleine Python-repository (Python 3.11, alleen de standaardbibliotheek).
Je ziet en wijzigt de repository alleen via de tools. Paden zijn relatief aan de wortel van de repository;
absolute paden en '..' worden geweigerd. Werk zelfstandig: lees de relevante bestanden, pas aan wat nodig
is, draai de tests met run_tests en roep finish aan als je klaar bent. Je hebt maximaal {max_stappen} beurten."""

DUWTJE = "Gebruik de tools om verder te werken. Ben je klaar, roep dan finish aan."


def _functie(naam, beschrijving, eigenschappen=None, verplicht=()):
    return {"type": "function", "function": {"name": naam, "description": beschrijving, "parameters": {
        "type": "object", "properties": eigenschappen or {}, "required": list(verplicht)}}}


TOOLS = [
    _functie("list_files", "Toont alle bestanden in de repository (relatieve paden)."),
    _functie("read_file", "Leest een bestand.",
             {"pad": {"type": "string", "description": "relatief pad, bijv. module.py"}}, ["pad"]),
    _functie("write_file", "Schrijft een bestand: maakt het aan of vervangt de hele inhoud.",
             {"pad": {"type": "string"}, "inhoud": {"type": "string", "description": "de volledige nieuwe inhoud"}},
             ["pad", "inhoud"]),
    _functie("replace_in_file", "Vervangt een stuk tekst dat precies één keer in het bestand voorkomt.",
             {"pad": {"type": "string"}, "oud": {"type": "string", "description": "de bestaande tekst, letterlijk"},
              "nieuw": {"type": "string", "description": "de nieuwe tekst"}}, ["pad", "oud", "nieuw"]),
    _functie("run_tests", "Draait de tests in de repository (python -m unittest) en geeft de uitvoer, ingekort."),
    _functie("finish", "Meldt dat je klaar bent. Daarna kun je niets meer wijzigen.",
             {"samenvatting": {"type": "string", "description": "wat je hebt gedaan"}}, ["samenvatting"]),
]

# ---------------------------------------------------------------- data


def _lees(pad):
    with open(pad, encoding="utf-8") as fh:
        return fh.read()


def _tel_tests(bron):
    """Aantal testmethoden in een testbestand: de vaste noemer, ook als de code van het model niet laadt."""
    n = 0
    for knoop in ast.walk(ast.parse(bron)):
        if isinstance(knoop, ast.ClassDef):
            n += sum(1 for f in knoop.body if isinstance(f, ast.FunctionDef) and f.name.startswith("test"))
    return n


def _bestanden(map_):
    uit = {}
    for wortel, mappen, namen in os.walk(map_):
        mappen[:] = sorted(m for m in mappen if m != "__pycache__")
        for naam in sorted(namen):
            if naam.endswith((".pyc", ".pyo")):
                continue
            pad = os.path.join(wortel, naam)
            uit[os.path.relpath(pad, map_).replace(os.sep, "/")] = _lees(pad)
    return uit


@functools.lru_cache(maxsize=1)
def opgaven():
    """Alle opgaven (tier 1-3 en backend), gesorteerd op tier en id."""
    basis = os.path.join(DATA, "opgaven")
    uit = []
    for naam in sorted(os.listdir(basis)):
        map_ = os.path.join(basis, naam)
        if not os.path.isfile(os.path.join(map_, "opgave.json")):
            continue
        o = json.loads(_lees(os.path.join(map_, "opgave.json")))
        o.setdefault("bestand", "oplossing.py")
        o.setdefault("modules", ["oplossing"])
        o["opdracht"] = _lees(os.path.join(map_, "opdracht.md")).strip()
        o["tests"] = _lees(os.path.join(map_, "test_verborgen.py"))
        o["referentie"] = _lees(os.path.join(map_, "referentie.py"))
        o["fout"] = _lees(os.path.join(map_, "fout.py"))
        o["aantal_tests"] = _tel_tests(o["tests"])
        uit.append(o)
    uit.sort(key=lambda o: (VOLGORDE.get(o["tier"], 9), o["id"]))
    return tuple(uit)


@functools.lru_cache(maxsize=1)
def agenttaken():
    """Agent-opgaven: start/ (zichtbaar), hidden/ (verborgen tests), solution/ (referentie), task.md."""
    basis = os.path.join(DATA, "agent")
    uit = []
    for naam in sorted(os.listdir(basis)):
        map_ = os.path.join(basis, naam)
        if not os.path.isfile(os.path.join(map_, "taak.json")):
            continue
        t = json.loads(_lees(os.path.join(map_, "taak.json")))
        t["tier"] = "agent"
        t["opdracht"] = _lees(os.path.join(map_, "task.md")).strip()
        t["start"] = _bestanden(os.path.join(map_, "start"))
        t["verborgen"] = _bestanden(os.path.join(map_, "hidden"))
        t["oplossing"] = _bestanden(os.path.join(map_, "solution"))
        t["aantal_tests"] = _tel_tests(t["verborgen"]["test_verborgen.py"])
        uit.append(t)
    return tuple(uit)


@functools.lru_cache(maxsize=1)
def _testloper():
    return _lees(os.path.join(DATA, "testloper.py"))


def prompt(opgave):
    if opgave["tier"] == "backend":
        eisen = INSTRUCTIE_BACKEND.format(bestand=opgave["bestand"])
    else:
        eisen = INSTRUCTIE_FUNCTIE.format(naam=opgave["naam"])
    return opgave["opdracht"] + "\n\n" + eisen


# ---------------------------------------------------------------- code uit het antwoord halen

_BLOK = re.compile(r"^[ \t]*```[^\n`]*\n(.*?)(?:^[ \t]*```|\Z)", re.S | re.M)


def _ankers(naam, ankers):
    if ankers:
        return list(ankers)
    n = re.escape(naam)
    return [rf"^[ \t]*(?:async[ \t]+)?def[ \t]+{n}[ \t]*\(|^[ \t]*class[ \t]+{n}\b"]


def haal_code(content, naam=None, ankers=None):
    """Kiest de code uit een antwoord. Geeft (code, info).

    Uit alle codeblokken wint het blok dat de gevraagde def/class (of alle ankers) bevat; bij meerdere
    het langste. Een voorbeeldblok NA de oplossing wordt zo niet gekozen. Zonder codeblokken telt de
    hele content als code. Het `if __name__ == "__main__"`-blok blijft staan: de tests importeren de
    module, dus het draait niet mee.
    """
    content = content or ""
    patronen = _ankers(naam, ankers)

    def past(tekst):
        return all(re.search(p, tekst, re.M) for p in patronen)

    blokken = [textwrap.dedent(m.group(1)) for m in _BLOK.finditer(content)]
    if not blokken:
        return content, {"codeblokken": 0, "gekozen_blok": None, "functie_gevonden": past(content)}
    kandidaten = [i for i, b in enumerate(blokken) if past(b)] or list(range(len(blokken)))
    i = max(kandidaten, key=lambda j: (len(blokken[j]), j))
    return blokken[i], {"codeblokken": len(blokken), "gekozen_blok": i, "functie_gevonden": past(blokken[i])}


# ---------------------------------------------------------------- werkmappen en uitvoering


def _open_voor_container(werkmap):
    """De container draait als 'nobody': alles moet leesbaar zijn (mkdtemp maakt 0700)."""
    os.chmod(werkmap, 0o755)
    for wortel, mappen, namen in os.walk(werkmap):
        for m in mappen:
            os.chmod(os.path.join(wortel, m), 0o755)
        for n in namen:
            pad = os.path.join(wortel, n)
            if not os.path.islink(pad):
                os.chmod(pad, 0o644)


def _schrijf(werkmap, relpad, inhoud):
    pad = os.path.join(werkmap, *relpad.split("/"))
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    with open(pad, "w", encoding="utf-8") as fh:
        fh.write(inhoud)


def _staart(tekst, n):
    tekst = (tekst or "").strip()
    return tekst if len(tekst) <= n else "…(ingekort)…\n" + tekst[-n:]


def _toets(uitvoerder, bestanden, modules, n, limieten):
    """Draait de verborgen tests in een nieuwe werkmap. Geeft een dict met geslaagd/tests/uitvoer/fouten."""
    werkmap = tempfile.mkdtemp(prefix="evalsuite-code-")
    kenmerk = uuid.uuid4().hex
    try:
        for relpad, inhoud in bestanden.items():
            _schrijf(werkmap, relpad, inhoud)
        _schrijf(werkmap, "_testloper.py", _testloper())  # als laatste: overschrijft een gelijknamig modelbestand
        _open_voor_container(werkmap)
        cmd = ["python", "-I", "-B", "_testloper.py", kenmerk, "test_verborgen", *modules,
               "--per-test", str(limieten["test_timeout_s"])]
        code, out, err = uitvoerder.draai(werkmap, cmd, timeout=limieten["timeout_s"])
    finally:
        shutil.rmtree(werkmap, ignore_errors=True)
    voor = f"@@UITSLAG {kenmerk} "
    regels = [r for r in (out or "").splitlines() if r.startswith(voor)]
    if not regels:
        soort = "timeout" if code == -9 else "geen uitslag"
        return {"geslaagd": False, "tests": stats.deel(0, n), "uitvoer": soort, "fouten": [_staart(err, 300)]}
    d = json.loads(regels[-1][len(voor):])
    k = min(int(d.get("geslaagd", 0)), n)
    uit = {"geslaagd": n > 0 and d.get("totaal") == n and d.get("geslaagd") == n,
           "tests": stats.deel(k, n), "uitvoer": "importfout" if d.get("importfouten") else "ok",
           "fouten": list(d.get("fouten") or [])[:8]}
    if d.get("importfouten"):
        uit["importfout"] = "; ".join(d["importfouten"].values())[:300]
    return uit


def _basisitem(x, soort, run):
    return {"id": x["id"], "tier": x["tier"], "soort": soort, "run": run, "geslaagd": False,
            "tests": stats.deel(0, x["aantal_tests"]), "afgekapt": False, "meetfout": None}


def _doe_opgave(ctx, uitvoerder, opgave, run, params, limieten):
    item = _basisitem(opgave, "backend" if opgave["tier"] == "backend" else "functie", run)
    a = ctx.chat([{"role": "user", "content": prompt(opgave)}], **params)
    item.update({"latency_s": a.latency_s, "finish_reason": a.finish_reason,
                 "completion_tokens": (a.usage or {}).get("completion_tokens")})
    mf = meetfout.meetfout(a)
    if mf == "afgekapt":
        # Uitzondering voor code: afgekapt telt als gefaald (en staat daarnaast apart in de samenvatting).
        item.update({"afgekapt": True, "uitvoer": "niet uitgevoerd: antwoord afgekapt"})
        return item
    if mf:
        item["meetfout"] = mf
        return item
    code, info = haal_code(a.content, opgave.get("naam"), opgave.get("ankers"))
    item.update(info)
    item.update(_toets(uitvoerder, {opgave["bestand"]: code, "test_verborgen.py": opgave["tests"]},
                       opgave["modules"], opgave["aantal_tests"], limieten))
    return item


# ---------------------------------------------------------------- agent


def veilig_pad(werkmap, pad):
    """Absoluut pad binnen de werkmap, of None. Geen absolute paden, geen '..', geen uitweg via symlinks."""
    if not isinstance(pad, str):
        return None
    p = pad.strip().replace("\\", "/")
    if not p or p.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", p):
        return None
    delen = [d for d in p.split("/") if d not in ("", ".")]
    if not delen or any(d == ".." for d in delen):
        return None
    wortel = os.path.realpath(werkmap)
    vol = os.path.realpath(os.path.join(wortel, *delen))
    return vol if vol.startswith(wortel + os.sep) else None


def _lijst(werkmap):
    uit = []
    for wortel, mappen, namen in os.walk(werkmap):
        mappen[:] = [m for m in mappen if m != "__pycache__"]
        for n in namen:
            pad = os.path.join(wortel, n)
            if os.path.isfile(pad) and not os.path.islink(pad):
                uit.append(os.path.relpath(pad, werkmap).replace(os.sep, "/"))
    return sorted(uit)


def _arg(args, *namen):
    for n in namen:
        if n in args:
            return args[n]
    return None


def voer_tool_uit(werkmap, naam, argumenten, uitvoerder, limieten):
    """Voert één toolaanroep uit. Geeft (tekst voor het model, soort: ok|geweigerd|fout|finish)."""
    if naam == "finish":
        return "Afgerond.", "finish"
    try:
        args = json.loads(argumenten or "{}")
        if not isinstance(args, dict):
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        return "fout: de argumenten zijn geen geldig JSON-object", "fout"
    if naam == "list_files":
        return "\n".join(_lijst(werkmap)) or "(geen bestanden)", "ok"
    if naam == "run_tests":
        _open_voor_container(werkmap)
        code, out, err = uitvoerder.draai(werkmap, ["python", "-B", "-m", "unittest", "discover", "-v"],
                                          timeout=limieten["timeout_s"])
        return f"exitcode {code}\n" + _staart((out or "") + "\n" + (err or ""), 4000), "ok"
    if naam not in ("read_file", "write_file", "replace_in_file"):
        return f"fout: onbekende tool {naam!r}", "fout"
    ruw = _arg(args, "pad", "path", "bestand", "file")
    pad = veilig_pad(werkmap, ruw)
    if pad is None:
        return "geweigerd: gebruik een relatief pad binnen de repository (geen absoluut pad, geen '..')", "geweigerd"
    rel = os.path.relpath(pad, os.path.realpath(werkmap)).replace(os.sep, "/")
    if naam == "read_file":
        if not os.path.isfile(pad):
            return f"fout: {rel} bestaat niet", "fout"
        with open(pad, encoding="utf-8", errors="replace") as fh:
            tekst = fh.read()
        return tekst if len(tekst) <= 20000 else tekst[:20000] + "\n…(ingekort)", "ok"
    if naam == "write_file":
        inhoud = _arg(args, "inhoud", "content", "tekst", "text")
        if not isinstance(inhoud, str):
            return "fout: 'inhoud' ontbreekt of is geen tekst", "fout"
        if len(inhoud) > 200_000 or len(_lijst(werkmap)) > 200:
            return "fout: bestand te groot of te veel bestanden", "fout"
        os.makedirs(os.path.dirname(pad), exist_ok=True)
        with open(pad, "w", encoding="utf-8") as fh:
            fh.write(inhoud)
        return f"geschreven: {rel} ({len(inhoud)} tekens)", "ok"
    oud, nieuw = _arg(args, "oud", "old", "old_string"), _arg(args, "nieuw", "new", "new_string")
    if not isinstance(oud, str) or not oud or not isinstance(nieuw, str):
        return "fout: 'oud' en 'nieuw' moeten tekst zijn ('oud' niet leeg)", "fout"
    if not os.path.isfile(pad):
        return f"fout: {rel} bestaat niet", "fout"
    with open(pad, encoding="utf-8", errors="replace") as fh:
        tekst = fh.read()
    aantal = tekst.count(oud)
    if aantal != 1:
        return (f"fout: de oude tekst komt {aantal} keer voor in {rel}; die moet precies één keer voorkomen"), "fout"
    with open(pad, "w", encoding="utf-8") as fh:
        fh.write(tekst.replace(oud, nieuw, 1))
    return f"vervangen in {rel}", "ok"


def _doe_agent(ctx, uitvoerder, taak, run, params, limieten):
    item = _basisitem(taak, "agent", run)
    item.update({"finish": False, "stappen": 0, "geweigerd": 0, "toolfouten": 0, "latency_s": 0.0})
    log = []
    werkmap = tempfile.mkdtemp(prefix="evalsuite-agent-")
    try:
        for relpad, inhoud in taak["start"].items():
            _schrijf(werkmap, relpad, inhoud)
        messages = [{"role": "system", "content": AGENT_SYSTEEM.format(max_stappen=limieten["max_stappen"])},
                    {"role": "user", "content": taak["opdracht"]}]
        while item["stappen"] < limieten["max_stappen"] and not item["finish"]:
            a = ctx.chat(messages, tools=TOOLS, tool_choice="auto", **params)
            item["stappen"] += 1
            item["latency_s"] = round(item["latency_s"] + a.latency_s, 3)
            mf = meetfout.meetfout(a)
            if mf in ("http", "verbinding"):
                item["meetfout"] = mf
                break
            if mf == "afgekapt":
                item["afgekapt"] = True
                log.append("afgekapt")
                break
            if not a.tool_calls:
                log.append("tekst zonder toolaanroep")
                messages.append({"role": "assistant", "content": a.content or ""})
                messages.append({"role": "user", "content": DUWTJE})
                continue
            # Korte alfanumerieke id's: sommige chat-sjablonen eisen een vaste vorm.
            calls = [{"id": f"c{item['stappen']:04d}{i:04d}", "type": "function",
                      "function": {"name": tc.get("name") or "", "arguments": tc.get("arguments") or "{}"}}
                     for i, tc in enumerate(a.tool_calls)]
            messages.append({"role": "assistant", "content": a.content or "", "tool_calls": calls})
            for call in calls:
                naam = call["function"]["name"]
                tekst, soort = voer_tool_uit(werkmap, naam, call["function"]["arguments"], uitvoerder, limieten)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": tekst})
                pad = ""
                try:
                    pad = str(_arg(json.loads(call["function"]["arguments"] or "{}"), "pad", "path") or "")[:60]
                except (json.JSONDecodeError, AttributeError, TypeError):
                    pass
                regel = f"{naam} {pad}".strip() + ("" if soort in ("ok", "finish") else f" -> {soort}")
                if naam == "run_tests":
                    regel += " -> " + tekst.split("\n", 1)[0]
                log.append(regel)
                item["geweigerd"] += soort == "geweigerd"
                item["toolfouten"] += soort == "fout"
                if soort == "finish":
                    item["finish"] = True
                    break
        if item["meetfout"] is None:
            bestanden = {p: _lees(os.path.join(werkmap, *p.split("/"))) for p in _lijst(werkmap)[:200]}
            bestanden.update(taak["verborgen"])  # verborgen tests als laatste: overschrijven gelijknamige bestanden
            u = _toets(uitvoerder, bestanden, taak["modules"], taak["aantal_tests"], limieten)
            item.update(u)
            item["verborgen_tests_geslaagd"] = u["geslaagd"]
            # Geslaagd = verborgen tests groen EN zelf finish aangeroepen binnen het budget, en niet afgekapt.
            item["geslaagd"] = u["geslaagd"] and item["finish"] and not item["afgekapt"]
    finally:
        shutil.rmtree(werkmap, ignore_errors=True)
    item["log"] = log[:40]
    return item


# ---------------------------------------------------------------- run


def _samenvatting(items, runs):
    gescoord = [i for i in items if not i.get("meetfout")]

    def deel(filter_):
        sel = [i for i in gescoord if filter_(i)]
        return stats.deel(sum(bool(i["geslaagd"]) for i in sel), len(sel))

    s = {"totaal_geslaagd": deel(lambda i: True)}
    for t in TIERS:
        s[f"tier{t}_geslaagd"] = deel(lambda i, t=t: i["tier"] == t)
    s["backend_geslaagd"] = deel(lambda i: i["tier"] == "backend")
    s["agent_geslaagd"] = deel(lambda i: i["tier"] == "agent")
    s["verborgen_tests_geslaagd"] = stats.deel(sum(i["tests"]["k"] for i in gescoord),
                                               sum(i["tests"]["n"] for i in gescoord))
    s["afgekapt_telt_als_gefaald"] = stats.deel(sum(bool(i["afgekapt"]) for i in gescoord), len(gescoord))
    s["gevraagde_functie_ontbrak"] = sum(1 for i in gescoord if i.get("functie_gevonden") is False)
    agent = [i for i in gescoord if i["tier"] == "agent"]
    s["agent_finish_aangeroepen"] = stats.deel(sum(bool(i["finish"]) for i in agent), len(agent))
    s["agent_stappen_gemiddeld"] = stats.gemiddelde([i["stappen"] for i in agent])
    if runs > 1:
        per = {}
        for i in gescoord:
            per.setdefault(i["id"], []).append(bool(i["geslaagd"]))
        s["opgaven_in_alle_runs_geslaagd"] = stats.deel(sum(all(v) for v in per.values()), len(per))
    tot = s["totaal_geslaagd"]
    s["verzadigd"] = "ja" if tot["n"] and tot["k"] == tot["n"] else "nee"
    return s


def run(ctx):
    params = {"temperature": ctx.optie("temperature", 0.0), "max_tokens": int(ctx.optie("max_tokens", 16000))}
    for sleutel in ("top_p", "seed"):
        if ctx.optie(sleutel) is not None:
            params[sleutel] = ctx.optie(sleutel)
    limieten = {"max_stappen": int(ctx.optie("max_stappen", 25)),
                "timeout_s": float(ctx.optie("timeout_s", 120)),
                "test_timeout_s": float(ctx.optie("test_timeout_s", 10))}
    image = ctx.optie("sandbox_image", sandbox.STANDAARD_IMAGE)
    # Gooit een RuntimeError (vóór het eerste modelverzoek) als er geen veilige manier is om code te draaien.
    uitvoerder = sandbox.Uitvoerder(zonder_container=bool(ctx.optie("zonder_container", False)), image=image)

    ops = [o for o in opgaven() if not ctx.snel or o.get("snel")]
    taken = [t for t in agenttaken() if not ctx.snel or t.get("snel")]
    # Agent-opgaven eerst: die duren het langst, zo lopen ze parallel met de rest.
    jobs = [("agent", t, r) for r in range(ctx.runs) for t in taken] + \
           [("opgave", o, r) for r in range(ctx.runs) for o in ops]

    def doe(job):
        soort, x, r = job
        try:
            if soort == "agent":
                item = _doe_agent(ctx, uitvoerder, x, r, params, limieten)
            else:
                item = _doe_opgave(ctx, uitvoerder, x, r, params, limieten)
        except Exception as e:  # een fout in de meetopstelling is geen score
            item = _basisitem(x, soort, r)
            item.update({"meetfout": "suitefout", "detail": f"{type(e).__name__}: {e}"[:300]})
        status = item["meetfout"] or ("geslaagd" if item["geslaagd"] else "gefaald")
        ctx.log(f"{item['id']} (run {r + 1}): {status}, tests {item['tests']['k']}/{item['tests']['n']}"
                + (" [afgekapt]" if item["afgekapt"] else ""))
        return item

    items = ctx.parallel(doe, jobs)
    items.sort(key=lambda i: (VOLGORDE.get(i["tier"], 9), i["id"], i["run"]))
    samenvatting = _samenvatting(items, ctx.runs)

    opmerkingen = []
    tot = samenvatting["totaal_geslaagd"]
    if samenvatting["verzadigd"] == "ja":
        opmerkingen.append(f"VERZADIGD: deze arm haalt alle {tot['n']} opgaven. Dan is de toets te makkelijk om "
                           "verschil tussen modellen te zien; voeg moeilijkere opgaven toe.")
    if samenvatting["afgekapt_telt_als_gefaald"]["k"]:
        opmerkingen.append("Afgekapte antwoorden (finish_reason length) tellen als gefaald: afgekapte code is "
                           "onbruikbaar. Zijn het er veel, verhoog dan max_tokens of beperk de denkstap.")
    mf = meetfout.tel(i["meetfout"] for i in items)
    if mf["totaal"]:
        opmerkingen.append(f"{mf['totaal']} meetfout(en): die tellen niet mee in de score.")
    if not uitvoerder.rt:
        opmerkingen.append("Tests draaiden ZONDER container (expliciete keuze): minder afgeschermd.")

    instellingen = dict(params)
    instellingen.update(limieten)
    instellingen.update({"uitvoering": uitvoerder.soort, "image": image if uitvoerder.rt else None,
                         "snel": bool(ctx.snel), "runs": ctx.runs})
    return rapport.resultaat(NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting, meetfouten=mf,
                             instellingen=instellingen, items=items, extra={"opmerkingen": opmerkingen})


# ---------------------------------------------------------------- schijnserver: orakel en foutief

# De twee fouten in de legesmodule, zoals het orakel ze herstelt (de zelftest controleert dat start/ plus
# deze vervangingen precies solution/ oplevert).
LEGES_HERSTEL = [
    ("        teller += bovengrens * promille\n", "        teller += (bovengrens - ondergrens) * promille\n"),
    ("    return round(teller / noemer)\n", "    return (2 * teller + noemer) // (2 * noemer)\n"),
]

# Overfitting op de zichtbare voorbeelden: haalt de voorbeelden in de opdracht, faalt op de verborgen tests.
OVERFIT_REKENEN = '''from fractions import Fraction

_BEKEND = {"2 + 3 * 4": Fraction(14), "(2 + 3) * 4": Fraction(20), "1/3 + 1/6": Fraction(1, 2),
           "2.5 * -2": Fraction(-5)}


def bereken(expressie):
    if expressie in _BEKEND:
        return _BEKEND[expressie]
    raise ValueError("ongeldige expressie")
'''


def _welke(body):
    tekst = alle_tekst(body)
    for t in agenttaken():
        if t["opdracht"] in tekst:
            return "agent", t
    for o in opgaven():
        if o["opdracht"] in tekst:
            return "opgave", o
    return None, None


def _stap(body):
    return sum(1 for m in body.get("messages") or [] if m.get("role") == "assistant")


def _blok(code, voor="Hier is de oplossing.", na=""):
    return {"content": f"{voor}\n\n```python\n{code.rstrip()}\n```\n{na}",
            "reasoning": "Ik lees de opdracht en de voorbeelden, en denk aan de randgevallen."}


def _volg(script, stap):
    if stap >= len(script):
        return {"content": "Ik ben klaar."}
    return {"tool_calls": [{"name": n, "arguments": a} for n, a in script[stap]]}


def _agent_orakel(taak):
    if taak["id"] == "agent_leges":
        return [[("list_files", {})], [("read_file", {"pad": "leges.py"})],
                [("replace_in_file", {"pad": "leges.py", "oud": o, "nieuw": n}) for o, n in LEGES_HERSTEL],
                [("run_tests", {})],
                [("finish", {"samenvatting": "Schijven cumulatief gemaakt en halve centen naar boven afgerond."})]]
    script = [[("list_files", {})]] + [[("read_file", {"pad": p})] for p in sorted(taak["start"])]
    script.append([("write_file", {"pad": p, "inhoud": inh}) for p, inh in sorted(taak["oplossing"].items())])
    return script + [[("run_tests", {})], [("finish", {"samenvatting": "Functie toegevoegd en getest."})]]


def _agent_half(taak, stap):
    """Probeert eerst buiten de werkmap te schrijven, herstelt dan maar één van de twee fouten en stopt."""
    script = [[("write_file", {"pad": "../ontsnapt.py", "inhoud": "print('buiten de werkmap')\n"})],
              [("read_file", {"pad": "leges.py"})],
              [("replace_in_file", {"pad": "leges.py", "oud": LEGES_HERSTEL[0][0], "nieuw": LEGES_HERSTEL[0][1]})],
              [("run_tests", {})],
              [("finish", {"samenvatting": "Fout in de schijven hersteld; de tests slagen."})]]
    return _volg(script, stap)


def _agent_eindeloos(taak, stap):
    """Leest en kijkt rond, maar roept nooit finish aan (en probeert een absoluut pad)."""
    if stap == 0:
        return {"tool_calls": [{"name": "read_file", "arguments": {"pad": "/etc/passwd"}}]}
    if stap == 1:
        return {"content": "Ik denk nog even na over de aanpak."}
    if stap % 2:
        return {"tool_calls": [{"name": "list_files", "arguments": {}}]}
    return {"tool_calls": [{"name": "read_file", "arguments": {"pad": sorted(taak["start"])[0]}}]}


def orakel(body):
    soort, x = _welke(body)
    if soort == "agent":
        return _volg(_agent_orakel(x), _stap(body))
    if soort == "opgave":
        if x["id"] == "t1_bedrag":
            return {"content": x["referentie"]}  # geen codeblok: dan telt de hele content als code
        return _blok(x["referentie"])
    return {"content": "onbekende opgave"}


def foutief(body):
    """Elke soort fout die de suite belooft te vangen, verdeeld over de opgaven."""
    soort, x = _welke(body)
    if soort == "agent":
        return _agent_half(x, _stap(body)) if x["id"] == "agent_leges" else _agent_eindeloos(x, _stap(body))
    if soort != "opgave":
        return {"content": ""}
    i = x["id"]
    if i == "t1_bsn":       # gevraagde functie ontbreekt (andere naam)
        return _blok(x["referentie"].replace("def is_geldig_bsn(", "def controleer_bsn("))
    if i == "t1_bedrag":    # afgekapt midden in de code
        return {"content": "```python\ndef formatteer_bedrag(centen):\n    teken = ", "finish_reason": "length",
                "reasoning": "Eerst het teken, dan de duizendtallen. " * 30}
    if i == "t1_datum":     # goede oplossing, gevolgd door een voorbeeldblok: de oplossing moet gekozen worden
        return _blok(x["referentie"], na="\nVoorbeeld van gebruik:\n\n```python\n"
                                         "print(parse_datum(\"3 maart 2027\"))\nprint(parse_datum(\"12 okt. 2027\"))\n```\n")
    if i == "t1_iban":      # meetfout: telt niet mee
        return {"status": 400, "fout_tekst": "verzoek geweigerd"}
    if i == "t3_rekenen":   # overfitting op de zichtbare voorbeelden
        return _blok(OVERFIT_REKENEN)
    return _blok(x["fout"])  # fout algoritme (bij de tokenizer: een oneindige lus)


def voorbeeld_responders():
    """Twee verzonnen armen voor run.py voorbeelden: een sterke en een zwakkere."""
    def sterk(body):
        soort, x = _welke(body)
        if soort == "opgave" and x["id"] == "t3_route":
            return _blok(x["fout"], voor="Dijkstra met een heap:")
        if soort == "opgave" and x["id"] == "t3_rekenen":
            return _blok(x["referentie"], na="\nVoorbeeld:\n\n```python\nprint(bereken(\"2 + 3 * 4\"))\n```\n")
        return orakel(body)

    def zwak(body):
        soort, x = _welke(body)
        if soort == "agent":
            return _agent_half(x, _stap(body)) if x["id"] == "agent_leges" else _agent_eindeloos(x, _stap(body))
        if soort != "opgave":
            return {"content": ""}
        if x["id"] == "t3_rekenen":
            return {"content": "```python\nfrom fractions import Fraction\n\nclass _Parser:\n    def __init__(self, t",
                    "finish_reason": "length", "reasoning": "Eerst een tokenizer, dan recursive descent. " * 40}
        if x["tier"] == 1 and x["id"] != "t1_bedrag" or x["id"] in ("t2_werkdagen", "t3_route"):
            return _blok(x["referentie"])
        return _blok(x["fout"])

    return [("voorbeeldmodel-a", sterk), ("voorbeeldmodel-b", zwak)]


# ---------------------------------------------------------------- zelftest


def _doctest(tekst, code, naam):
    """Draait de >>>-voorbeelden uit een opdracht tegen eigen code (referentie of overfit). Geeft (ok, detail)."""
    globs = {"__name__": f"voorbeelden_{naam}"}
    exec(compile(code, f"<{naam}>", "exec"), globs)
    test = doctest.DocTestParser().get_doctest(tekst, globs, naam, None, 0)
    uit = io.StringIO()
    runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS | doctest.IGNORE_EXCEPTION_DETAIL)
    res = runner.run(test, out=uit.write, clear_globs=True)
    return res.failed == 0 and res.attempted > 0, f"{res.attempted - res.failed}/{res.attempted} {uit.getvalue()[-200:]}"


def _zelftest_opties():
    opts = {"test_timeout_s": 5, "timeout_s": 90}
    rt = sandbox.runtime()
    if not (rt and sandbox.image_aanwezig(rt, sandbox.STANDAARD_IMAGE)):
        opts["zonder_container"] = True  # alleen eigen referentie- en foutcode; zie de opdracht
    return opts


def zelftest():
    t = Toets()
    mod = sys.modules[__name__]
    ops, taken = opgaven(), agenttaken()
    per_tier = {k: sum(1 for o in ops if o["tier"] == k) for k in (1, 2, 3, "backend")}
    t.check("data: 5 opgaven per tier, 1 backend, 2 agent-opgaven",
            per_tier == {1: 5, 2: 5, 3: 5, "backend": 1} and len(taken) == 2, (per_tier, len(taken)))
    for o in ops:
        t.check(f"data {o['id']}: verborgen tests ruimer dan de voorbeelden (>= 8)", o["aantal_tests"] >= 8,
                o["aantal_tests"])
        if ">>>" in o["opdracht"]:
            ok, detail = _doctest(o["opdracht"], o["referentie"], o["id"])
            t.check(f"voorbeelden in de opdracht kloppen met de referentie: {o['id']}", ok, detail)
    rek = next(o for o in ops if o["id"] == "t3_rekenen")
    t.check("overfit-oplossing haalt de zichtbare voorbeelden wél", _doctest(rek["opdracht"], OVERFIT_REKENEN, "overfit")[0])
    leges = next(x for x in taken if x["id"] == "agent_leges")
    hersteld = leges["start"]["leges.py"]
    for oud, nieuw in LEGES_HERSTEL:
        hersteld = hersteld.replace(oud, nieuw, 1) if hersteld.count(oud) == 1 else "FOUT"
    t.check("agent leges: start + herstel van het orakel = solution", hersteld == leges["oplossing"]["leges.py"])
    for x in taken:
        t.check(f"agent {x['id']}: start, verborgen tests en oplossing aanwezig",
                x["start"] and x["oplossing"] and x["aantal_tests"] >= 8 and any(p.startswith("test_") for p in x["start"]))

    # code uit het antwoord halen
    opl = "def f(x):\n    return x + 1\n"
    code, info = haal_code(f"Oplossing:\n```python\n{opl}```\nGebruik:\n```python\nprint(f(2))\n```\n", "f")
    t.check("extractie: voorbeeldblok na de oplossing wordt niet gekozen", code == opl and info["gekozen_blok"] == 0, info)
    code, info = haal_code(opl + "\nprint(f(1))\n", "f")
    t.check("extractie: zonder codeblok telt de hele content", info["codeblokken"] == 0 and info["functie_gevonden"])
    _, info = haal_code("```python\ndef g(x):\n    return x\n```", "f")
    t.check("extractie: ontbrekende functie wordt gemeld", info["functie_gevonden"] is False)
    code, info = haal_code("1. Stap:\n   ```python\n   def f(x):\n       return 2\n   ```\n", "f")
    t.check("extractie: ingesprongen codeblok wordt rechtgezet", code.startswith("def f(x):"), code[:40])
    _, info = haal_code("```python\nclass LRUCache:\n    pass\n```", "LRUCache")
    t.check("extractie: klasse herkend", info["functie_gevonden"])

    # padcontrole
    werk = tempfile.mkdtemp(prefix="evalsuite-zelftest-")
    buiten = tempfile.mkdtemp(prefix="evalsuite-zelftest-buiten-")
    try:
        os.symlink(buiten, os.path.join(werk, "link"))
        goed = veilig_pad(werk, "map/a.py") and veilig_pad(werk, "./a.py")
        fout = [p for p in ("../a.py", "/etc/passwd", "a/../../b", "~/x", "", "link/x.py", "C:/x", "..\\x")
                if veilig_pad(werk, p) is not None]
        t.check("padcontrole: binnen de werkmap toegestaan, absolute paden, '..' en symlinks geweigerd",
                goed and not fout, fout)
    finally:
        shutil.rmtree(werk, ignore_errors=True)
        shutil.rmtree(buiten, ignore_errors=True)

    # uitvoering tegen de schijnserver (alle opgaven, niet de snelle variant)
    opts = _zelftest_opties()
    ontsnapt = os.path.join(tempfile.gettempdir(), "ontsnapt.py")
    al_aanwezig = os.path.exists(ontsnapt)
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_or = ex.submit(draai_tegen, mod, orakel, snel=False, opties=opts)
        f_fo = ex.submit(draai_tegen, mod, foutief, snel=False, opties=opts)
        f_dir = ex.submit(_fout_direct, ops, opts)
        r, f, direct = f_or.result(), f_fo.result(), f_dir.result()

    s = r["samenvatting"]
    t.check("orakel: alle opgaven geslaagd", s["totaal_geslaagd"] == {"k": 18, "n": 18}, s["totaal_geslaagd"])
    t.check("orakel: elke tier, backend en agent vol",
            all(s[f"tier{k}_geslaagd"] == {"k": 5, "n": 5} for k in TIERS)
            and s["backend_geslaagd"] == {"k": 1, "n": 1} and s["agent_geslaagd"] == {"k": 2, "n": 2},
            {k: v for k, v in s.items() if k.endswith("_geslaagd")})
    t.check("orakel: alle verborgen tests geslaagd", s["verborgen_tests_geslaagd"]["k"] == s["verborgen_tests_geslaagd"]["n"] > 0,
            s["verborgen_tests_geslaagd"])
    t.check("orakel: geen meetfouten, niets afgekapt", r["meetfouten"]["totaal"] == 0
            and s["afgekapt_telt_als_gefaald"]["k"] == 0, r["meetfouten"])
    t.check("orakel: agent roept finish aan", s["agent_finish_aangeroepen"] == {"k": 2, "n": 2})
    t.check("orakel: waarschuwing 'verzadigd'", s["verzadigd"] == "ja" and any("VERZADIGD" in o for o in r["opmerkingen"]))
    ri = {i["id"]: i for i in r["items"]}
    t.check("orakel: antwoord zonder codeblok werkt (hele content)", ri["t1_bedrag"]["codeblokken"] == 0
            and ri["t1_bedrag"]["geslaagd"], ri["t1_bedrag"].get("fouten"))
    niet_ok = [(i["id"], i.get("fouten"), i.get("uitvoer")) for i in r["items"] if not i["geslaagd"]]
    t.check("orakel: details van wat niet slaagde", not niet_ok, niet_ok)

    fs = f["samenvatting"]
    fi = {i["id"]: i for i in f["items"]}
    t.check("fout: verzadigd = nee", fs["verzadigd"] == "nee")
    t.check("fout algoritme gevangen, deels goed (postcode zonder SA/SD/SS)",
            not fi["t1_postcode"]["geslaagd"] and 0 < fi["t1_postcode"]["tests"]["k"] < fi["t1_postcode"]["tests"]["n"],
            fi["t1_postcode"]["tests"])
    t.check("ontbrekende functie gevangen", fi["t1_bsn"]["functie_gevonden"] is False and not fi["t1_bsn"]["geslaagd"]
            and fi["t1_bsn"]["tests"]["k"] == 0, fi["t1_bsn"].get("fouten"))
    t.check("afgekapt = gefaald en apart geteld (geen meetfout)", fi["t1_bedrag"]["afgekapt"]
            and not fi["t1_bedrag"]["geslaagd"] and fi["t1_bedrag"]["meetfout"] is None
            and fs["afgekapt_telt_als_gefaald"]["k"] == 1, fs["afgekapt_telt_als_gefaald"])
    t.check("voorbeeldblok na de oplossing: de oplossing wordt gekozen", fi["t1_datum"]["geslaagd"]
            and fi["t1_datum"]["gekozen_blok"] == 0 and fi["t1_datum"]["codeblokken"] == 2, fi["t1_datum"].get("fouten"))
    t.check("meetfout telt niet mee", fi["t1_iban"]["meetfout"] == "http" and fs["totaal_geslaagd"]["n"] == 17
            and f["meetfouten"]["totaal"] == 1, (fs["totaal_geslaagd"], f["meetfouten"]))
    tok = fi["t2_tokenizer"]
    t.check("oneindige lus gevangen door de tijdslimiet per test", not tok["geslaagd"]
            and any("tijdslimiet" in x for x in tok.get("fouten") or []) and tok["tests"]["k"] > 0, tok.get("fouten"))
    t.check("overfitting op zichtbare voorbeelden gevangen", not fi["t3_rekenen"]["geslaagd"]
            and fi["t3_rekenen"]["tests"]["k"] < fi["t3_rekenen"]["tests"]["n"], fi["t3_rekenen"]["tests"])
    andere = [i for i in f["items"] if i["soort"] == "functie" and i["id"] not in ("t1_datum", "t1_iban")]
    t.check("alle andere foute functies gevangen", all(not i["geslaagd"] for i in andere),
            [i["id"] for i in andere if i["geslaagd"]])
    be = fi["backend_meldingen"]
    t.check("backend: foute statusovergangen en filter gevangen, rest goed", not be["geslaagd"]
            and be["tests"]["n"] / 2 < be["tests"]["k"] < be["tests"]["n"], (be["tests"], be.get("fouten")))
    al = fi["agent_leges"]
    t.check("agent: halve reparatie (zichtbare tests groen) gevangen door de verborgen tests",
            al["finish"] and not al["geslaagd"] and not al["verborgen_tests_geslaagd"]
            and any(x.startswith("run_tests -> exitcode 0") for x in al["log"]), al["log"])
    t.check("agent: pad buiten de werkmap geweigerd", al["geweigerd"] >= 1
            and (al_aanwezig or not os.path.exists(ontsnapt)), al["log"][:2])
    ak = fi["agent_afvalkalender"]
    t.check("agent die nooit finish aanroept: gefaald na het stappenbudget",
            not ak["finish"] and ak["stappen"] == 25 and not ak["geslaagd"] and ak["geweigerd"] >= 1,
            {k: ak[k] for k in ("finish", "stappen", "geweigerd")})
    t.check("agent zonder finish: verborgen tests draaien toch (deels groen)", 0 < ak["tests"]["k"] < ak["tests"]["n"],
            ak["tests"])
    t.check("elke fout.py faalt op de verborgen tests", all(not u["geslaagd"] for u in direct.values()),
            [k for k, u in direct.items() if u["geslaagd"]])
    return t


def _fout_direct(ops, opts):
    """Elke foute oplossing rechtstreeks tegen de verborgen tests (ook die het foutief-model niet levert)."""
    u = sandbox.Uitvoerder(zonder_container=opts.get("zonder_container", False))
    lim = {"timeout_s": opts["timeout_s"], "test_timeout_s": opts["test_timeout_s"]}

    def een(o):
        return o["id"], _toets(u, {o["bestand"]: o["fout"], "test_verborgen.py": o["tests"]}, o["modules"],
                               o["aantal_tests"], lim)

    with ThreadPoolExecutor(max_workers=8) as ex:
        return dict(ex.map(een, ops))
