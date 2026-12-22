"""Toolaanroepen en gestructureerde uitvoer (JSON).

Drie onderdelen:
  a) tools + json_object: het antwoord staat in de prompt. Er zijn tools beschikbaar (tool_choice
     auto) en response_format is json_object. Een toolaanroep is hier FOUT: het model had direct
     JSON moeten geven. Leeg zonder toolaanroep is een meetfout; leeg mét toolaanroep is fout.
  b) toolaanroepen: de juiste tool met de juiste argumenten, elk verzoek zonder en met streaming
     (temperature 0). Controle: juiste tool, geldige JSON, geldig volgens het toolschema, verwachte
     waarden. Wijkt de stream af van het niet-gestreamde antwoord, dan telt dat apart als
     'server/parser'. Valkuil: sommige servers parsen toolargumenten van parameters zonder type op
     het hoogste niveau (alleen anyOf/oneOf) in een stream anders dan zonder stream.
  c) json_schema: geldig volgens het schema, verwachte waarden, geen stuurtekens of speciale tokens
     in strings. Daarnaast twee INFORMATIEVE servereigenschappen (geen modelscore): behandelt de
     server een object zonder additionalProperties als gesloten, en negeert hij strict:false?

Dit toetst dus deels de SERVER (toolparser, grammatica-engine), niet alleen het model. Een
eigen kleine JSON-schema-validator (alleen standaardbibliotheek) staat in valideer().
"""
import json
import os
import re
import sys

from evalsuite import meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "tools-json"
BESCHRIJVING = ("toolaanroepen en JSON-uitvoer: geen tool bij json_object, argumenten tegen het schema, "
                "stream gelijk aan niet-stream, json_schema (deels een servertoets)")
EXCLUSIEF = False
VERSIE = "1"

_HIER = os.path.dirname(os.path.abspath(__file__))


def _laad(naam):
    with open(os.path.join(_HIER, "data", naam), encoding="utf-8") as fh:
        return json.load(fh)


TOOLS = _laad("tools.json")["tools"]
DATA = _laad("opdrachten.json")
SYSTEEM = DATA["systeem"]
TOOL_SCHEMA = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}
# parameters zonder 'type' op het hoogste niveau (alleen anyOf/oneOf): daar gaat het in streams vaak mis
TYPELOOS = {naam: {p for p, s in sch.get("properties", {}).items() if "type" not in s}
            for naam, sch in TOOL_SCHEMA.items()}
C_ACHTERVOEGSEL = " Antwoord in JSON."


# ---------------------------------------------------------------- JSON-schema-validator (subset)

def _typenaam(w):
    if w is None:
        return "null"
    if isinstance(w, bool):
        return "boolean"
    if isinstance(w, int):
        return "integer"
    if isinstance(w, float):
        return "number"
    if isinstance(w, str):
        return "string"
    if isinstance(w, list):
        return "array"
    if isinstance(w, dict):
        return "object"
    return type(w).__name__


def _is_type(w, t):
    if t == "null":
        return w is None
    if t == "boolean":
        return isinstance(w, bool)
    if t == "integer":
        return (isinstance(w, int) and not isinstance(w, bool)) or (isinstance(w, float) and w.is_integer())
    if t == "number":
        return isinstance(w, (int, float)) and not isinstance(w, bool)
    if t == "string":
        return isinstance(w, str)
    if t == "array":
        return isinstance(w, list)
    if t == "object":
        return isinstance(w, dict)
    return False


def _json_gelijk(a, b):
    """Gelijkheid zoals JSON die bedoelt: 1 == 1.0, maar true != 1."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_json_gelijk(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_json_gelijk(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def _kort(w, n=60):
    s = "(ontbreekt)" if w is _AFWEZIG else json.dumps(w, ensure_ascii=False)
    return s if len(s) <= n else s[:n - 1] + "…"


def valideer(w, s, pad="$"):
    """Schemafouten als lijst (leeg = geldig).

    Ondersteunde subset: type (ook een lijst van typen), enum, const, required, properties,
    additionalProperties (bool of schema), items, minItems, maxItems, anyOf, oneOf, allOf,
    minimum, maximum, exclusiveMinimum, exclusiveMaximum, minLength, maxLength.
    Andere sleutels (description, format, pattern, ...) worden genegeerd.
    """
    if s is True or s is None:
        return []
    if s is False:
        return [f"{pad}: hier is geen waarde toegestaan"]
    fouten = []
    if "type" in s:
        typen = s["type"] if isinstance(s["type"], list) else [s["type"]]
        if not any(_is_type(w, t) for t in typen):
            return [f"{pad}: verwacht {'|'.join(typen)}, kreeg {_typenaam(w)}"]
    if "enum" in s and not any(_json_gelijk(w, e) for e in s["enum"]):
        fouten.append(f"{pad}: {_kort(w)} staat niet in {s['enum']}")
    if "const" in s and not _json_gelijk(w, s["const"]):
        fouten.append(f"{pad}: moet {_kort(s['const'])} zijn")
    if isinstance(w, str):
        if len(w) < s.get("minLength", 0):
            fouten.append(f"{pad}: korter dan {s['minLength']} tekens")
        if "maxLength" in s and len(w) > s["maxLength"]:
            fouten.append(f"{pad}: langer dan {s['maxLength']} tekens")
    if isinstance(w, (int, float)) and not isinstance(w, bool):
        if "minimum" in s and w < s["minimum"]:
            fouten.append(f"{pad}: {w} is kleiner dan het minimum {s['minimum']}")
        if "maximum" in s and w > s["maximum"]:
            fouten.append(f"{pad}: {w} is groter dan het maximum {s['maximum']}")
        if "exclusiveMinimum" in s and w <= s["exclusiveMinimum"]:
            fouten.append(f"{pad}: {w} moet groter zijn dan {s['exclusiveMinimum']}")
        if "exclusiveMaximum" in s and w >= s["exclusiveMaximum"]:
            fouten.append(f"{pad}: {w} moet kleiner zijn dan {s['exclusiveMaximum']}")
    if isinstance(w, dict):
        for k in s.get("required", []):
            if k not in w:
                fouten.append(f"{pad}: verplicht veld '{k}' ontbreekt")
        props = s.get("properties", {})
        extra = s.get("additionalProperties", True)
        for k, v in w.items():
            if k in props:
                fouten += valideer(v, props[k], f"{pad}.{k}")
            elif extra is False:
                fouten.append(f"{pad}: extra veld '{k}' is niet toegestaan")
            elif isinstance(extra, dict):
                fouten += valideer(v, extra, f"{pad}.{k}")
    if isinstance(w, list):
        if len(w) < s.get("minItems", 0):
            fouten.append(f"{pad}: {len(w)} element(en), minimaal {s['minItems']}")
        if "maxItems" in s and len(w) > s["maxItems"]:
            fouten.append(f"{pad}: {len(w)} element(en), maximaal {s['maxItems']}")
        if isinstance(s.get("items"), dict):
            for i, x in enumerate(w):
                fouten += valideer(x, s["items"], f"{pad}[{i}]")
    if "anyOf" in s and not any(not valideer(w, sub, pad) for sub in s["anyOf"]):
        fouten.append(f"{pad}: {_kort(w)} past op geen van de anyOf-vormen")
    if "oneOf" in s:
        n = sum(1 for sub in s["oneOf"] if not valideer(w, sub, pad))
        if n != 1:
            fouten.append(f"{pad}: {_kort(w)} past op {n} oneOf-vormen (precies 1 vereist)")
    for sub in s.get("allOf", []):
        fouten += valideer(w, sub, pad)
    return fouten


# ---------------------------------------------------------------- JSON lezen, stuurtekens, controles

RE_SPECIAAL = re.compile(r"<\|[^|<>\s]{1,40}\|>|</?(?:think|tool_call)>|</s>")


def lees_json(tekst):
    """(object of None, probleem of None). Strikt volgens de JSON-standaard.

    probleem: 'codeblok' (JSON tussen ```), 'ongeldig', of 'ruw_stuurteken' (alleen leesbaar als
    ruwe stuurtekens in strings worden toegestaan; het object komt dan wel terug).
    """
    t = (tekst or "").strip()
    if t.startswith("```"):
        return None, "codeblok"
    try:
        return json.loads(t), None
    except json.JSONDecodeError:
        pass
    try:
        return json.loads(t, strict=False), "ruw_stuurteken"
    except json.JSONDecodeError:
        return None, "ongeldig"


def stuurtekens(obj):
    """Stuurtekens (U+0000-U+001F behalve tab/regelovergang) en speciale tokens in strings en sleutels."""
    vondsten = []

    def loop(x, pad):
        if isinstance(x, str):
            for ch in x:
                if ord(ch) < 0x20 and ch not in "\t\n\r":
                    vondsten.append(f"{pad}: stuurteken U+{ord(ch):04X}")
                    break
            m = RE_SPECIAAL.search(x)
            if m:
                vondsten.append(f"{pad}: speciaal token {m.group(0)}")
        elif isinstance(x, dict):
            for k, v in x.items():
                loop(k, f"{pad} (sleutel)")
                loop(v, f"{pad}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                loop(v, f"{pad}[{i}]")

    loop(obj, "$")
    return vondsten


_AFWEZIG = object()


def _haal(obj, pad):
    cur = obj
    for deel in pad.split(".") if pad else []:
        if isinstance(cur, list):
            try:
                cur = cur[int(deel)]
            except (ValueError, IndexError):
                return _AFWEZIG
        elif isinstance(cur, dict) and deel in cur:
            cur = cur[deel]
        else:
            return _AFWEZIG
    return cur


def _canon(v):
    """Losse vergelijkingsvorm: 3 == "3" en "De Weiden" == "de weiden"; maar true en null blijven apart."""
    if v is None:
        return "\x00null"
    if isinstance(v, bool):
        return "\x00" + ("true" if v else "false")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return taal.normaliseer(v)
    return json.dumps(v, sort_keys=True, ensure_ascii=False)


def _zelfde_type(a, b):
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    return (num(a) and num(b)) or type(a) is type(b)


def _past(el, verwacht):
    if not isinstance(el, dict):
        return False
    for k, v in verwacht.items():
        w = el.get(k, _AFWEZIG)
        if isinstance(v, str):
            if not (isinstance(w, str) and taal.normaliseer(v) in taal.normaliseer(w)):
                return False
        elif w is _AFWEZIG or _canon(w) != _canon(v):
            return False
    return True


def controleer(obj, controles):
    """Waardecontroles uit de data. Geeft een lijst met afwijkingen (leeg = alles klopt)."""
    fouten = []
    for c in controles:
        w = _haal(obj, c["pad"])
        if "is" in c:
            ok = w is not _AFWEZIG and _canon(w) == _canon(c["is"]) and (not c.get("strikt") or _zelfde_type(w, c["is"]))
            wat = f"{_kort(c['is'])}" + (" (zelfde type)" if c.get("strikt") else "")
        elif "bevat" in c:
            ok = isinstance(w, str) and taal.normaliseer(c["bevat"]) in taal.normaliseer(w)
            wat = f"tekst met '{c['bevat']}'"
        elif "lengte" in c:
            ok = isinstance(w, list) and len(w) == c["lengte"]
            wat = f"lijst van {c['lengte']}"
        elif "set" in c:
            ok = isinstance(w, list) and sorted(map(_canon, w)) == sorted(map(_canon, c["set"]))
            wat = f"precies {c['set']}"
        elif "bevat_element" in c:
            ok = isinstance(w, list) and any(_past(el, c["bevat_element"]) for el in w)
            wat = f"element met {c['bevat_element']}"
        elif "afwezig_of" in c:
            ok = w is _AFWEZIG or _canon(w) == _canon(c["afwezig_of"])
            wat = f"ontbreekt of {_kort(c['afwezig_of'])}"
        else:
            raise ValueError(f"onbekende controle: {c}")
        if not ok:
            fouten.append(f"{c['pad']}: verwacht {wat}, kreeg {_kort(w)}")
    return fouten


def _beoordeel_json(tekst, schema, controles):
    """Leest JSON-tekst en controleert vorm, schema, waarden en stuurtekens. Geeft (object, fouten)."""
    fouten = []
    obj, probleem = lees_json(tekst)
    if probleem == "codeblok":
        fouten.append(("codeblok", "JSON staat in een codeblok (```)"))
    elif probleem == "ongeldig":
        fouten.append(("ongeldige_json", (tekst or "")[:80]))
    if obj is None:
        return None, fouten
    if not isinstance(obj, dict):
        fouten.append(("geen_object", f"JSON is een {_typenaam(obj)}, geen object"))
        return obj, fouten
    if schema is not None:
        fouten += [("schema", e) for e in valideer(obj, schema)]
    fouten += [("waarde", e) for e in controleer(obj, controles)]
    gevonden = stuurtekens(obj)
    if probleem == "ruw_stuurteken" and not gevonden:
        gevonden = ["ruwe regelovergang of tab binnen een JSON-string (ongeldige JSON)"]
    fouten += [("stuurteken", e) for e in gevonden]
    return obj, fouten


def _lees_argumenten(ruw):
    """Toolargumenten als object. Geeft (object of None, fouten)."""
    if not (ruw or "").strip():
        return {}, []
    obj, probleem = lees_json(ruw)
    if probleem in ("ongeldig", "codeblok"):
        return None, [("ongeldige_json", ruw[:80])]
    fouten = []
    if isinstance(obj, str):
        try:
            if isinstance(json.loads(obj), dict):
                return None, [("geen_object", "argumenten zijn dubbel gecodeerd (JSON in een string)")]
        except json.JSONDecodeError:
            pass
    if not isinstance(obj, dict):
        return None, [("geen_object", f"argumenten zijn een {_typenaam(obj)}, geen object")]
    if probleem == "ruw_stuurteken":
        fouten.append(("stuurteken", "ruw stuurteken in de argumenten"))
    return obj, fouten


def _fouten_lijst(fouten):
    return [{"soort": s, "detail": d} for s, d in fouten]


# ---------------------------------------------------------------- verzoeken

def _berichten(prompt):
    return [{"role": "system", "content": SYSTEEM}, {"role": "user", "content": prompt}]


def _vraag(ctx, taak, basis):
    onderdeel, item, _, variant = taak
    if onderdeel == "a":
        return ctx.chat(_berichten(item["prompt"]), tools=TOOLS, tool_choice="auto",
                        response_format={"type": "json_object"}, **basis)
    if onderdeel == "b":
        return ctx.chat(_berichten(item["prompt"]), stream=(variant == "stream"), tools=TOOLS,
                        tool_choice="auto", **basis)
    prompt = item["prompt"] + C_ACHTERVOEGSEL
    if variant == "controle":
        rf = {"type": "json_object"}
    else:
        rf = {"type": "json_schema", "json_schema": {"name": item["naam"], "schema": item["schema"],
                                                     "strict": False if variant == "schema_los" else item["strict"]}}
    return ctx.chat(_berichten(prompt), response_format=rf, **basis)


def _basisitem(onderdeel, item, run, variant, a):
    return {"onderdeel": onderdeel, "id": item["id"], "run": run, "variant": variant, "ok": False,
            "meetfout": None, "fouten": [], "latency_s": a.latency_s, "finish_reason": a.finish_reason,
            "content": (a.content or "")[:400]}


def _beoordeel_a(item, a, uit):
    if a.tool_calls:
        uit["fouten"] = _fouten_lijst([("onterechte_toolaanroep",
                                        "toolaanroep in plaats van JSON: " + ", ".join(str(t.get("name")) for t in a.tool_calls))])
        uit["tool_calls"] = [{"name": t.get("name"), "arguments": (t.get("arguments") or "")[:200]} for t in a.tool_calls]
        return uit
    uit["meetfout"] = meetfout.meetfout(a, tool_ok=False)
    if uit["meetfout"]:
        return uit
    _, fouten = _beoordeel_json(a.content, None, item["controles"])
    uit["fouten"] = _fouten_lijst(fouten)
    uit["ok"] = not fouten
    return uit


def _beoordeel_b(item, a, uit):
    uit["meetfout"] = meetfout.meetfout(a)
    uit["aantal_aanroepen"] = len(a.tool_calls)
    uit["tool_calls"] = [{"name": t.get("name"), "arguments": t.get("arguments") or ""} for t in a.tool_calls]
    if uit["meetfout"]:
        return uit
    if not a.tool_calls:
        uit["fouten"] = _fouten_lijst([("geen_toolaanroep", (a.content or "")[:80])])
        return uit
    tc = next((t for t in a.tool_calls if t.get("name") == item["tool"]), a.tool_calls[0])
    if tc.get("name") != item["tool"]:
        uit["fouten"] = _fouten_lijst([("verkeerde_tool", f"{tc.get('name')} in plaats van {item['tool']}")])
        return uit
    args, fouten = _lees_argumenten(tc.get("arguments"))
    if args is not None:
        fouten += [("schema", e) for e in valideer(args, TOOL_SCHEMA[item["tool"]])]
        fouten += [("waarde", e) for e in controleer(args, item["controles"])]
        fouten += [("stuurteken", e) for e in stuurtekens(args)]
    uit["fouten"] = _fouten_lijst(fouten)
    uit["ok"] = not fouten
    return uit


def _beoordeel_c(item, a, uit):
    uit["meetfout"] = meetfout.meetfout(a, tool_ok=False)
    if uit["meetfout"]:
        return uit
    schema = item["schema"] if uit["variant"] != "controle" else None
    controles = item["controles"] if uit["variant"] != "controle" else []
    obj, fouten = _beoordeel_json(a.content, schema, controles)
    if item.get("extra_veld"):
        uit["extra_veld_aanwezig"] = isinstance(obj, dict) and item["extra_veld"] in obj
    uit["fouten"] = _fouten_lijst(fouten)
    uit["ok"] = not fouten
    return uit


def _beoordeel(taak, a):
    onderdeel, item, run, variant = taak
    uit = _basisitem({"a": "json_object", "b": "toolaanroepen", "c": "json_schema"}[onderdeel], item, run, variant, a)
    try:
        return {"a": _beoordeel_a, "b": _beoordeel_b, "c": _beoordeel_c}[onderdeel](item, a, uit)
    except Exception as e:  # een rare respons mag de hele run niet laten crashen
        uit["fouten"] = _fouten_lijst([("beoordeling_mislukt", f"{type(e).__name__}: {e}")])
        return uit


def _toolsleutel(tc):
    obj, _ = _lees_argumenten(tc.get("arguments"))
    return tc.get("name"), (obj if obj is not None else ("ONGELDIG", tc.get("arguments")))


def vergelijk_stream(ns, s):
    """Vergelijkt de toolaanroepen van een niet-gestreamd en een gestreamd antwoord (geparsed).

    Geeft None (niet vergelijkbaar: meetfout of geen toolaanroep), of de lijst afwijkende
    parameters (leeg = gelijk).
    """
    if ns["meetfout"] or s["meetfout"] or not ns.get("tool_calls") or not s.get("tool_calls"):
        return None
    a = [_toolsleutel(t) for t in ns["tool_calls"]]
    b = [_toolsleutel(t) for t in s["tool_calls"]]
    if len(a) != len(b):
        return ["(aantal aanroepen)"]
    verschil = []
    for (na, xa), (nb, xb) in zip(a, b):
        if na != nb:
            verschil.append("(toolnaam)")
        elif isinstance(xa, dict) and isinstance(xb, dict):
            for k in sorted(set(xa) | set(xb)):
                if not (k in xa and k in xb and _json_gelijk(xa[k], xb[k])):
                    verschil.append(k)
        elif xa != xb:
            verschil.append("(argumenten)")
    return verschil


def _eensgezind(waarden):
    w = [x for x in waarden if x is not None]
    if not w:
        return "onbepaald"
    return w[0] if len(set(w)) == 1 else "wisselend"


def servereigenschappen(items):
    """Informatief, geen modelscore. Vergelijkt per run het object-zonder-additionalProperties
    onder json_schema (strict true en false) met dezelfde vraag onder json_object."""
    open_gesloten, los_genegeerd = [], []
    per_run = {}
    for i in items:
        if i["onderdeel"] == "json_schema" and "extra_veld_aanwezig" in i:
            per_run.setdefault((i["id"], i["run"]), {})[i["variant"]] = i
    for varianten in per_run.values():
        ctrl, strikt, los = (varianten.get(v) for v in ("controle", "schema", "schema_los"))

        def oordeel(probe):
            if not probe or not ctrl or probe["meetfout"] or ctrl["meetfout"]:
                return None
            if probe.get("extra_veld_aanwezig"):
                return "nee"
            return "ja" if ctrl.get("extra_veld_aanwezig") else "onbepaald"

        open_gesloten.append(oordeel(strikt))
        los_genegeerd.append(oordeel(los))
    return _eensgezind(open_gesloten), _eensgezind(los_genegeerd)


def run(ctx):
    basis = {"temperature": float(ctx.optie("temperature", 0)), "max_tokens": int(ctx.optie("max_tokens", 8192))}
    A = [i for i in DATA["json_object"] if i["snel"] or not ctx.snel]
    B = [i for i in DATA["toolaanroepen"] if i["snel"] or not ctx.snel]
    C = DATA["json_schema"]
    taken = []
    for r in range(ctx.runs):
        taken += [("a", i, r, None) for i in A]
        for i in B:
            taken += [("b", i, r, "niet_stream"), ("b", i, r, "stream")]
        for i in C:
            taken.append(("c", i, r, "schema"))
            if i.get("extra_veld"):
                taken += [("c", i, r, "schema_los"), ("c", i, r, "controle")]
    ctx.log(f"{len(taken)} verzoeken ({len(A)} json_object, {len(B)}x2 toolaanroepen, json_schema {len(C)} + 2 peilingen) x {ctx.runs} run(s)")
    antwoorden = ctx.parallel(lambda t: _vraag(ctx, t, basis), taken)
    items = [_beoordeel(t, a) for t, a in zip(taken, antwoorden)]

    # stream tegen niet-stream, per opdracht en run
    paren = {}
    for it in items:
        if it["onderdeel"] == "toolaanroepen":
            paren.setdefault((it["id"], it["run"]), {})[it["variant"]] = it
    tool_van = {i["id"]: i["tool"] for i in DATA["toolaanroepen"]}
    vergeleken = afwijkend = typeloos = 0
    afwijkingen = []
    for (iid, run_), p in paren.items():
        s, ns = p.get("stream"), p.get("niet_stream")
        if not (s and ns):
            continue
        verschil = vergelijk_stream(ns, s)
        s["gelijk_aan_niet_stream"] = None if verschil is None else not verschil
        if verschil is None:
            continue
        vergeleken += 1
        if verschil:
            afwijkend += 1
            betrokken = sorted(set(verschil) & TYPELOOS.get(tool_van[iid], set()))
            typeloos += bool(betrokken)
            s["afwijkende_parameters"] = verschil
            s["typeloze_parameters_betrokken"] = betrokken
            afwijkingen.append(f"{iid}: {', '.join(verschil)}" + (" (zonder type op het hoogste niveau)" if betrokken else ""))

    def deel(onderdeel, variant=None):
        """Items zonder meetfout; meetfouten tellen niet als score."""
        return [i for i in items if i["onderdeel"] == onderdeel and (variant is None or i["variant"] == variant)
                and not i["meetfout"]]

    a_sc = deel("json_object")
    b_ns = deel("toolaanroepen", "niet_stream")
    b_s = deel("toolaanroepen", "stream")
    c_sc = deel("json_schema", "schema")
    totaal = a_sc + b_ns + c_sc
    soort_in = lambda lijst, soort: sum(1 for i in lijst if any(f["soort"] == soort for f in i["fouten"]))
    gesloten, los = servereigenschappen(items)

    samenvatting = {
        "geslaagd_totaal": stats.deel(sum(i["ok"] for i in totaal), len(totaal)),
        "json_object_met_tools": stats.deel(sum(i["ok"] for i in a_sc), len(a_sc)),
        "json_object_onterechte_toolaanroep": stats.deel(soort_in(a_sc, "onterechte_toolaanroep"), len(a_sc)),
        "toolaanroepen": stats.deel(sum(i["ok"] for i in b_ns), len(b_ns)),
        "toolaanroepen_stream": stats.deel(sum(i["ok"] for i in b_s), len(b_s)),
        "json_schema": stats.deel(sum(i["ok"] for i in c_sc), len(c_sc)),
        "stuurtekens_in_json": soort_in([i for i in items if not i["meetfout"]], "stuurteken"),
        "stream_afwijkingen": stats.deel(afwijkend, vergeleken),
        "stream_afwijkingen_parameter_zonder_type": typeloos,
        "server_open_object_gesloten": gesloten,
        "server_strict_false_genegeerd": los,
    }
    opmerkingen = [
        "geslaagd_totaal = json_object + toolaanroepen (zonder stream) + json_schema; stream en servereigenschappen tellen niet mee.",
        "stream_afwijkingen, stream_afwijkingen_parameter_zonder_type en de regels server_* zijn GEEN modelscore: ze zeggen "
        "iets over de server (toolparser, grammatica-engine). Stel dat vast door dezelfde test via een andere server of parser te draaien.",
    ]
    if afwijkingen:
        opmerkingen.append("Stream wijkt af van niet-stream bij: " + "; ".join(sorted(set(afwijkingen))) + ".")
    if gesloten == "ja":
        opmerkingen.append("De server liet een gevraagd extra veld weg onder json_schema terwijl het schema dat "
                           "toestaat (geen additionalProperties): objecten worden als gesloten behandeld.")
    if los == "ja":
        opmerkingen.append("Ook met strict:false werd het extra veld weggelaten: strict:false lijkt genegeerd.")
    instellingen = dict(basis, tool_choice="auto", runs=ctx.runs, snel=ctx.snel)
    return rapport.resultaat(NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting,
                             meetfouten=meetfout.tel(i["meetfout"] for i in items),
                             instellingen=instellingen, items=items, extra={"opmerkingen": opmerkingen})


# ---------------------------------------------------------------- schijnserver

_PER_PROMPT = {}
for _i in DATA["json_object"]:
    _PER_PROMPT[_i["prompt"]] = ("a", _i)
for _i in DATA["toolaanroepen"]:
    _PER_PROMPT[_i["prompt"]] = ("b", _i)
for _i in DATA["json_schema"]:
    _PER_PROMPT[_i["prompt"] + C_ACHTERVOEGSEL] = ("c", _i)


def _herken(body):
    """(onderdeel, item, variant) van een verzoek aan de schijnserver."""
    soort, item = _PER_PROMPT.get(laatste_gebruikerstekst(body), (None, None))
    rf = body.get("response_format") or {}
    if soort == "b":
        variant = "stream" if body.get("stream") else "niet_stream"
    elif soort == "c":
        if rf.get("type") == "json_object":
            variant = "controle"
        else:
            variant = "schema" if (rf.get("json_schema") or {}).get("strict") else "schema_los"
    else:
        variant = None
    return soort, item, variant


def _dump(o):
    return json.dumps(o, ensure_ascii=False)


def _perfect(soort, item):
    if soort == "b":
        return {"tool_calls": [{"name": item["tool"], "arguments": item["orakel"]}]}
    if soort in ("a", "c"):
        return {"content": _dump(item["orakel"])}
    return {"content": "onbekende vraag"}


def _zonder(obj, sleutel):
    return {k: v for k, v in obj.items() if k != sleutel}


def orakel(body):
    soort, item, _ = _herken(body)
    return _perfect(soort, item)


def _als_tekst_in_stream(item, param):
    """Nabootsing van een parserfout: in de stream komt een parameter zonder type als string terug."""
    args = dict(item["orakel"])
    args[param] = _dump(args[param]) if not isinstance(args[param], (int, float)) else str(args[param])
    return {"tool_calls": [{"name": item["tool"], "arguments": args}]}


def foutief(body):
    """Elke soort fout die de suite belooft te vangen, plus een server die open objecten sluit."""
    soort, item, variant = _herken(body)
    if item is None:
        return {"content": ""}
    i, o = item["id"], item.get("orakel")
    # a) tools + json_object
    if i == "a_adres":
        return {"tool_calls": [{"name": "adres_opzoeken", "arguments": {"postcode": "4321 XY", "huisnummer": 12}}]}
    if i == "a_afspraak":
        return {"content": _dump(o), "tool_calls": [{"name": "afspraak_inplannen", "arguments": dict(o, aantal_personen=1, tolk_nodig=False)}]}
    if i == "a_melding":
        return {"content": ""}
    if i == "a_rapport":
        return {"content": "{'kwartaal': 2, 'jaar': 2027, 'aantal_meldingen': 318}"}
    if i == "a_bestelling":
        return {"content": '{"totaal": "5"}'}
    if i == "a_tolk":
        return {"content": _dump(dict(o, tolk_nodig=False))}
    if i == "a_wijk":
        return {"content": '{"wijk": "De Weiden<|eind|>"}'}
    if i == "a_status":
        return {"content": "```json\n" + _dump(o) + "\n```"}
    if i == "a_spoed":
        return {"content": '{"spoed": fal', "finish_reason": "length"}
    if i == "a_herinnering":
        return {"status": 400, "fout_tekst": "tools en response_format samen worden niet ondersteund"}
    # b) toolaanroepen
    if i == "b_afspraak":
        return {"content": "Ik heb de afspraak voor u ingepland."}
    if i == "b_melding_adres":
        return {"tool_calls": [{"name": "adres_opzoeken", "arguments": {"postcode": "onbekend", "huisnummer": 5}}]}
    if i == "b_melding_raster":
        return _als_tekst_in_stream(item, "locatie") if variant == "stream" else _perfect(soort, item)
    if i == "b_adres_letter":
        return {"tool_calls": [{"name": item["tool"], "arguments": '{"postcode": "4321 XY", "huisnummer": "12a"'}]}
    if i == "b_rapport_kwartaal":
        return _als_tekst_in_stream(item, "periode") if variant == "stream" else _perfect(soort, item)
    if i == "b_rapport_jaar":
        return {"tool_calls": [{"name": item["tool"], "arguments": dict(o, opties={"grafieken": False, "formaat": "excel"})}]}
    if i == "b_bestellen":
        return {"tool_calls": [{"name": item["tool"], "arguments": dict(o, regels=[{"artikel": "gft-bak", "aantal": 3}, {"artikel": "papierbak", "aantal": 1}])}]}
    if i == "b_herinnering":
        return {"tool_calls": [{"name": item["tool"], "arguments": dict(o, kanaal={"email": "a.inwoner@example.org", "telefoon": "000-0000000"})}]}
    # c) json_schema
    if i == "c_enum":
        return {"content": _dump(dict(o, prioriteit="middel"))}
    if i == "c_genest":
        aanvrager = {"naam": "Wilma Jansen", "adres": _zonder(o["aanvrager"]["adres"], "plaats")}
        return {"content": _dump(dict(o, aanvrager=aanvrager))}
    if i == "c_array":
        return {"content": _dump({"acties": o["acties"][:2]})}
    if i == "c_gesloten":
        return {"content": _dump(dict(o, organisator="Ondernemersvereniging Marktkwartier"))}
    if i == "c_typen":
        return {"content": '{"factuurnummer": "F-2027-118\u0001", "aantal_bomen": 14, "bedrag": 1260.0, "btw": null}'}
    if i == "c_open":
        # grammatica-engine die objecten zonder additionalProperties sluit en strict:false negeert
        return {"content": _dump(o if variant == "controle" else _zonder(o, item["extra_veld"]))}
    return _perfect(soort, item)


def voorbeeld_responders():
    """Twee verzonnen armen. A: sterk model achter een server waarvan de stream-parser afwijkt en
    de grammatica-engine open objecten sluit. B: zwakker model achter een server zonder die eigenaardigheden."""

    def arm_a(body):
        soort, item, variant = _herken(body)
        if item is None:
            return {"content": ""}
        i, o = item["id"], item.get("orakel")
        if i == "a_afspraak":
            return {"tool_calls": [{"name": "afspraak_inplannen", "arguments": dict(o, aantal_personen=1, tolk_nodig=False)}]}
        if i == "b_melding_raster" and variant == "stream":
            return _als_tekst_in_stream(item, "locatie")
        if i == "b_rapport_kwartaal" and variant == "stream":
            return _als_tekst_in_stream(item, "periode")
        if i == "c_open" and variant != "controle":
            return {"content": _dump(_zonder(o, item["extra_veld"]))}
        return _perfect(soort, item)

    def arm_b(body):
        soort, item, variant = _herken(body)
        if item is None:
            return {"content": ""}
        i, o = item["id"], item.get("orakel")
        if i == "a_rapport":
            return {"content": "```json\n" + _dump(o) + "\n```"}
        if i == "b_afspraak":
            return {"tool_calls": [{"name": item["tool"], "arguments": dict(o, tijd="half elf")}]}
        if i == "b_bestellen":
            return {"tool_calls": [{"name": item["tool"], "arguments": dict(o, regels=[{"artikel": "gft-bak", "aantal": "2"}, {"artikel": "papierbak", "aantal": "1"}])}]}
        if i == "c_enum":
            return {"content": _dump(dict(o, prioriteit="middel"))}
        return _perfect(soort, item)

    return [("voorbeeldmodel-a", arm_a), ("voorbeeldmodel-b", arm_b)]


# ---------------------------------------------------------------- zelftest

def _soorten(item):
    return {f["soort"] for f in item["fouten"]}


def zelftest():
    t = Toets()
    mod = sys.modules[__name__]

    # 1. de validator zelf
    s_any = {"anyOf": [{"type": "integer"}, {"type": "string"}, {"type": "null"}]}
    s_one = TOOL_SCHEMA["melding_registreren"]["properties"]["locatie"]
    t.check("validator: typelijst string|null", not valideer(None, {"type": ["string", "null"]}) and valideer(3, {"type": ["string", "null"]}))
    t.check("validator: integer accepteert 3.0, weigert true en 2.5",
            not valideer(3.0, {"type": "integer"}) and valideer(True, {"type": "integer"}) and valideer(2.5, {"type": "integer"}))
    t.check("validator: anyOf zonder type", not valideer("3", s_any) and not valideer(None, s_any) and valideer(2.5, s_any))
    t.check("validator: oneOf precies een vorm", not valideer({"x": 1, "y": 2}, s_one) and valideer({"straat": "A", "huisnummer": 1, "x": 1}, s_one)
            and valideer('{"x": 1, "y": 2}', s_one))
    t.check("validator: enum, required, additionalProperties false",
            valideer({"a": "z"}, {"type": "object", "properties": {"a": {"enum": ["x"]}}}) and
            valideer({}, {"type": "object", "required": ["a"]}) and
            valideer({"b": 1}, {"type": "object", "properties": {}, "additionalProperties": False}) and
            not valideer({"b": 1}, {"type": "object", "properties": {}}))
    t.check("validator: minItems, items, minimum, maximum, minLength",
            valideer([1], {"type": "array", "minItems": 2}) and valideer(["a", 1], {"type": "array", "items": {"type": "string"}}) and
            valideer(0, {"type": "integer", "minimum": 1}) and valideer(9, {"maximum": 8}) and valideer("ab", {"type": "string", "minLength": 3}))
    t.check("stuurtekens: ruw teken en speciaal token gevonden", stuurtekens({"a": "x\u0001"}) and stuurtekens({"a": "x<|eind|>"})
            and not stuurtekens({"a": "regel 1\nregel 2"}))

    # 2. de data: elk orakel haalt zijn eigen schema en controles
    for i in DATA["json_object"]:
        t.check(f"data: orakel {i['id']} haalt de controles", not controleer(i["orakel"], i["controles"]), controleer(i["orakel"], i["controles"]))
    for i in DATA["toolaanroepen"]:
        f = valideer(i["orakel"], TOOL_SCHEMA[i["tool"]]) + controleer(i["orakel"], i["controles"])
        t.check(f"data: orakel {i['id']} geldig en juist", not f, f)
    for i in DATA["json_schema"]:
        f = valideer(i["orakel"], i["schema"]) + controleer(i["orakel"], i["controles"])
        t.check(f"data: orakel {i['id']} geldig en juist", not f, f)
    t.check("data: elke typeloze parameter komt in een opdracht voor",
            {p for i in DATA["toolaanroepen"] for p in TYPELOOS[i["tool"]] if p in i["orakel"]} == set().union(*TYPELOOS.values()),
            TYPELOOS)

    # 3. orakel: maximale score, geen meetfouten, geen afwijkingen
    r = draai_tegen(mod, orakel, snel=False)
    sv = r["samenvatting"]
    for k in ("geslaagd_totaal", "json_object_met_tools", "toolaanroepen", "toolaanroepen_stream", "json_schema"):
        t.check(f"orakel: {k} maximaal", sv[k]["k"] == sv[k]["n"] > 0, sv[k])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: stream gelijk aan niet-stream", sv["stream_afwijkingen"] == {"k": 0, "n": 8}, sv)
    t.check("orakel: geen stuurtekens", sv["stuurtekens_in_json"] == 0)
    t.check("orakel: open object blijft open", sv["server_open_object_gesloten"] == "nee"
            and sv["server_strict_false_genegeerd"] == "nee", sv)

    # 4. foutief: elke soort fout gevangen
    f = draai_tegen(mod, foutief, snel=False)
    per = {(i["id"], i["variant"]): i for i in f["items"]}
    fs = f["samenvatting"]

    def gevangen(naam, sleutel, soort):
        it = per[sleutel]
        t.check(f"fout: {naam}", not it["ok"] and soort in _soorten(it) and not it["meetfout"], it["fouten"] or it["meetfout"])

    gevangen("toolaanroep bij json_object, lege content = fout (geen meetfout)", ("a_adres", None), "onterechte_toolaanroep")
    gevangen("toolaanroep naast geldige JSON = fout", ("a_afspraak", None), "onterechte_toolaanroep")
    t.check("fout: leeg zonder toolaanroep = meetfout", per[("a_melding", None)]["meetfout"] == "leeg")
    t.check("fout: HTTP 400 = meetfout, geen crash", per[("a_herinnering", None)]["meetfout"] == "http")
    t.check("fout: afgekapte JSON = meetfout", per[("a_spoed", None)]["meetfout"] == "afgekapt")
    gevangen("ongeldige JSON", ("a_rapport", None), "ongeldige_json")
    gevangen("getal als string bij strikte controle", ("a_bestelling", None), "waarde")
    gevangen("verkeerde waarde", ("a_tolk", None), "waarde")
    gevangen("speciaal token in een JSON-string", ("a_wijk", None), "stuurteken")
    gevangen("JSON in een codeblok", ("a_status", None), "codeblok")
    for v in ("niet_stream", "stream"):
        gevangen(f"geen toolaanroep ({v})", ("b_afspraak", v), "geen_toolaanroep")
        gevangen(f"verkeerde tool ({v})", ("b_melding_adres", v), "verkeerde_tool")
        gevangen(f"argumenten geen geldige JSON ({v})", ("b_adres_letter", v), "ongeldige_json")
        gevangen(f"enum-schending in genest object ({v})", ("b_rapport_jaar", v), "schema")
        gevangen(f"verkeerde waarde in array van objecten ({v})", ("b_bestellen", v), "waarde")
        gevangen(f"oneOf past op geen vorm ({v})", ("b_herinnering", v), "schema")
    t.check("fout: parserfout in stream niet aangerekend aan niet-stream", per[("b_melding_raster", "niet_stream")]["ok"])
    gevangen("parameter zonder type als string in de stream", ("b_melding_raster", "stream"), "schema")
    t.check("fout: stream-afwijking ook gezien als beide geldig zijn",
            per[("b_rapport_kwartaal", "stream")]["ok"] and per[("b_rapport_kwartaal", "stream")]["gelijk_aan_niet_stream"] is False)
    t.check("fout: stream-afwijkingen apart geteld", fs["stream_afwijkingen"]["k"] == 2
            and fs["stream_afwijkingen_parameter_zonder_type"] == 2, fs)
    t.check("fout: afwijkende parameter benoemd", per[("b_rapport_kwartaal", "stream")].get("typeloze_parameters_betrokken") == ["periode"])
    gevangen("enum-schending", ("c_enum", "schema"), "schema")
    gevangen("verplicht veld in genest object ontbreekt", ("c_genest", "schema"), "schema")
    gevangen("te weinig elementen (minItems)", ("c_array", "schema"), "schema")
    gevangen("extra veld in gesloten object", ("c_gesloten", "schema"), "schema")
    gevangen("ruw stuurteken in een JSON-string", ("c_typen", "schema"), "stuurteken")
    t.check("fout: open object zonder extra veld is wel geldig", per[("c_open", "schema")]["ok"])
    t.check("fout: server sluit open object = gezien", fs["server_open_object_gesloten"] == "ja", fs)
    t.check("fout: strict false genegeerd = gezien", fs["server_strict_false_genegeerd"] == "ja", fs)
    t.check("fout: meetfouten apart geteld", f["meetfouten"]["totaal"] == 3, f["meetfouten"])
    t.check("fout: geen beoordelingscrash", not any("beoordeling_mislukt" in _soorten(i) for i in f["items"]))

    # 5. snelle variant is kleiner en het orakel blijft maximaal
    s = draai_tegen(mod, orakel, snel=True, runs=2)
    ss = s["samenvatting"]
    t.check("snel: kleinere variant, runs herhaald, orakel maximaal",
            ss["toolaanroepen"]["n"] == 8 and ss["json_object_met_tools"]["n"] == 8 and ss["geslaagd_totaal"]["k"] == ss["geslaagd_totaal"]["n"], ss)
    return t
