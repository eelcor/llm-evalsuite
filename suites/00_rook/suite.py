"""Rooktest: werkt het endpoint voor de basisdingen waar de andere suites op leunen?

Acht korte checks: modellijst, gewoon antwoord, denkstap gescheiden van het antwoord, streaming,
code, toolaanroep, JSON-modus en een vertaling naar het Nederlands. Elke check krijgt ruim
max_tokens (2048): met een krap budget en denken aan meet je anders een leeg antwoord in plaats
van het model.

Dit is ook de voorbeeldsuite: hij laat zien hoe een suite eruitziet (run, orakel, foutief,
zelftest). Zie suites/LEESMIJ.md.
"""
import json
import re
import sys

from evalsuite import client, meetfout, rapport, stats, taal
from evalsuite.schijnserver import laatste_gebruikerstekst
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "rook"
BESCHRIJVING = "basiswerking van het endpoint: tekst, denkstap gescheiden, streaming, code, tools, JSON"
EXCLUSIEF = False
VERSIE = "1"

TOOL = [{"type": "function", "function": {
    "name": "zoek_adres",
    "description": "Zoekt het adres bij een postcode en huisnummer in de basisregistratie.",
    "parameters": {"type": "object", "properties": {
        "postcode": {"type": "string", "description": "postcode, bijv. 1234 AB"},
        "huisnummer": {"type": "integer"}}, "required": ["postcode", "huisnummer"]}}}]

P_TEKST = "Antwoord met precies één woord en verder niets: welke kleur heeft een rijpe banaan?"
P_CODE = ("Schrijf een Python-functie `kwadraat(x)` die het kwadraat van x teruggeeft. "
          "Geef alleen de code in één codeblok.")
P_TOOL = "Zoek het adres op van postcode 4321 XY, huisnummer 17. Gebruik de tool."
P_JSON = ('Geef als JSON-object met de sleutels "stad" en "provincie": in welke provincie ligt Utrecht (de stad)? '
          "Alleen het JSON-object.")
P_VERTAAL = "Vertaal naar het Nederlands en geef alleen de vertaling: 'Good morning, how are you?'"


def _check(naam, antwoord, ok, detail=""):
    mf = meetfout.meetfout(antwoord)
    return {"check": naam, "ok": bool(ok) and mf is None, "meetfout": mf, "detail": detail,
            "latency_s": antwoord.latency_s, "denk_in_content": antwoord.denk_in_content,
            "content": antwoord.content[:400], "reasoning_tekens": len(antwoord.reasoning)}


def run(ctx):
    basis = {"temperature": 0, "max_tokens": 2048}
    items = []

    lijst = client.modellen(ctx.arm)
    ids = [m.get("id") for m in (lijst or [])]
    items.append({"check": "modellijst", "ok": ctx.arm.model in ids, "meetfout": None if lijst is not None else "verbinding",
                  "detail": f"{len(ids)} model(len) gemeld"})

    a = ctx.chat([{"role": "user", "content": P_TEKST}], **basis)
    items.append(_check("gewoon antwoord", a, "geel" in taal.normaliseer(a.content), a.content[:40]))

    items.append(_check("denkstap niet in antwoord", a, not a.denk_in_content,
                        "<think> stond in de content" if a.denk_in_content else ""))

    s = ctx.chat([{"role": "user", "content": P_TEKST}], stream=True, **basis)
    items.append(_check("streaming", s, "geel" in taal.normaliseer(s.content) and s.ttft_s is not None,
                        f"eerste token na {s.ttft_s} s"))

    c = ctx.chat([{"role": "user", "content": P_CODE}], **basis)
    items.append(_check("code", c, re.search(r"def\s+kwadraat\s*\(", c.content), ""))

    t = ctx.chat([{"role": "user", "content": P_TOOL}], tools=TOOL, tool_choice="auto", **basis)
    ok, detail = False, "geen toolaanroep"
    if t.tool_calls:
        tc = t.tool_calls[0]
        try:
            args = json.loads(tc["arguments"] or "{}")
            ok = tc["name"] == "zoek_adres" and "4321" in str(args.get("postcode", "")) and str(args.get("huisnummer")) == "17"
            detail = f"{tc['name']}({tc['arguments'][:80]})"
        except json.JSONDecodeError:
            detail = "argumenten zijn geen geldige JSON"
    items.append(_check("toolaanroep", t, ok, detail))

    j = ctx.chat([{"role": "user", "content": P_JSON}], response_format={"type": "json_object"}, **basis)
    ok, detail = False, ""
    try:
        o = json.loads(j.content)
        ok = "utrecht" in taal.normaliseer(str(o.get("provincie", "")))
    except (json.JSONDecodeError, AttributeError):
        detail = "geen geldige JSON"
    items.append(_check("JSON-modus", j, ok, detail))

    v = ctx.chat([{"role": "user", "content": P_VERTAAL}], **basis)
    n = taal.normaliseer(v.content).replace(" ", "")
    items.append(_check("vertaling naar Nederlands", v, "goedemorgen" in n and "hoegaathet" in n, v.content[:60]))

    ok_n = sum(i["ok"] for i in items)
    return rapport.resultaat(
        NAAM, ctx.arm, versie=VERSIE,
        samenvatting={"checks_geslaagd": stats.deel(ok_n, len(items)),
                      "denkstap_gelekt": int(a.denk_in_content or s.denk_in_content)},
        meetfouten=meetfout.tel(i["meetfout"] for i in items),
        instellingen=basis, items=items)


# ---------------------------------------------------------------- schijnserver

def orakel(body):
    p = laatste_gebruikerstekst(body)
    if p == P_TEKST:
        return {"content": "Geel", "reasoning": "Een rijpe banaan is geel."}
    if p == P_CODE:
        return {"content": "```python\ndef kwadraat(x):\n    return x * x\n```"}
    if p == P_TOOL:
        return {"tool_calls": [{"name": "zoek_adres", "arguments": {"postcode": "4321 XY", "huisnummer": 17}}]}
    if p == P_JSON:
        return {"content": '{"stad": "Utrecht", "provincie": "Utrecht"}'}
    if p == P_VERTAAL:
        return {"content": "Goedemorgen, hoe gaat het met je?"}
    return {"content": "onbekende vraag"}


def foutief(body):
    """Typische fouten: denktekst in de content, leeg antwoord na lang denken, geen toolaanroep,
    kapotte JSON, afgekapte vertaling."""
    p = laatste_gebruikerstekst(body)
    if p == P_TEKST:
        return {"content": "<think>Bananen zijn geel als ze rijp zijn.</think>Geel"}
    if p == P_CODE:
        return {"content": "", "reasoning": "Ik moet een functie schrijven die " * 40, "finish_reason": "length"}
    if p == P_TOOL:
        return {"content": "Ik kan geen adressen opzoeken."}
    if p == P_JSON:
        return {"content": "{'stad': 'Utrecht', provincie: Utrecht"}
    if p == P_VERTAAL:
        return {"content": "Goedemorgen, hoe", "finish_reason": "length"}
    return {"content": ""}


def zelftest():
    t = Toets()
    r = draai_tegen(sys.modules[__name__], orakel)
    t.check("orakel haalt alle checks", r["samenvatting"]["checks_geslaagd"] == {"k": 8, "n": 8},
            r["samenvatting"])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    f = draai_tegen(sys.modules[__name__], foutief)
    per = {i["check"]: i for i in f["items"]}
    t.check("fout: denkstap in content gevangen", not per["denkstap niet in antwoord"]["ok"])
    t.check("fout: gelekte denkstap wel uit het antwoord gehaald", per["gewoon antwoord"]["ok"])
    t.check("fout: leeg na denken = meetfout, geen score", per["code"]["meetfout"] == "afgekapt")
    t.check("fout: ontbrekende toolaanroep gevangen", not per["toolaanroep"]["ok"])
    t.check("fout: kapotte JSON gevangen", not per["JSON-modus"]["ok"])
    t.check("fout: afgekapte vertaling = meetfout", per["vertaling naar Nederlands"]["meetfout"] == "afgekapt")
    t.check("fout: meetfouten apart geteld", f["meetfouten"]["totaal"] == 2, f["meetfouten"])
    return t
