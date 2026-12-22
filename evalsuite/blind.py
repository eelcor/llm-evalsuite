"""Blinde paarvergelijking van teksten van twee armen.

Werkwijze (lessen uit de praktijk):
  1. Per opdracht een pakket met de twee teksten als X en Y, zonder modelnamen, tijden of denktekst.
  2. Elk paar wordt TWEE keer beoordeeld, met X en Y omgedraaid. Zo zie je positie-voorkeur:
     een beoordelaar die altijd X kiest, valt op.
  3. De sleutel (wie is X?) staat in een apart bestand dat de beoordelaar niet krijgt.
  4. De beoordelaar citeert elke fout letterlijk; een cijfer zonder onderbouwing telt minder.
  5. Een oordeel van een taalmodel heet in elk rapport MODELOORDEEL. Is de beoordelaar hetzelfde
     model als een van de armen, dan is het circulair.

Beoordelen kan door mensen (vul oordeel-<id>-r<k>.json in volgens het sjabloon) of door een
beoordelaarsmodel uit de config (run.py blind beoordeel).
"""
import glob
import json
import os
import random

from . import client, rapport, stats

ALGEMENE_INSTRUCTIE = """Je bent een ervaren, kritische eindredacteur bij een Nederlandse gemeente. Hieronder staan
een opdracht{bron_zin} en twee teksten, **Tekst X** en **Tekst Y**, die twee verschillende systemen met precies
dezelfde opdracht maakten. Beoordeel beide teksten streng en eerlijk.

Citeer elke fout letterlijk. Tel een twijfelgeval liever niet dan dat je iets aanrekent wat klopt. Kijk naar
inhoud en kwaliteit, niet naar welke stijl je persoonlijk prettiger vindt. Lengte is op zich geen fout;
herhaling en breedsprakigheid zonder inhoud wel.

Ernst per fout: "licht" (cosmetisch), "middel" (een lezer krijgt een onjuist detail), "ernstig" (een lezer
krijgt een onjuist beeld van iets wezenlijks).

Criteria voor de cijfers (1-10): {criteria}.
{extra}
Antwoord UITSLUITEND met één JSON-object, zonder tekst eromheen:
{{
  "X": {{"fouten": [{{"citaat": "...", "soort": "inhoud|verzinsel|weglating|taal|opdracht", "toelichting": "...", "ernst": "licht|middel|ernstig"}}],
         "cijfers": {{{cijfervelden}}}}},
  "Y": {{ ...zelfde velden... }},
  "voorkeur": "X" | "Y" | "gelijk",
  "motivatie": "2-4 zinnen"
}}
"""


def _instructie(suite_mod, met_bron):
    criteria = getattr(suite_mod, "BLIND_CRITERIA", ["juistheid", "volledigheid", "taal", "opdracht"])
    return ALGEMENE_INSTRUCTIE.format(
        bron_zin=", de brontekst" if met_bron else "",
        criteria=", ".join(criteria),
        extra=(getattr(suite_mod, "BLIND_INSTRUCTIE", "") + "\n") if getattr(suite_mod, "BLIND_INSTRUCTIE", "") else "",
        cijfervelden=", ".join(f'"{c}": 1-10' for c in criteria))


def maak(suite_mod, res_a, res_b, uitmap, seed=7):
    """Maakt pakketten + sleutel. Geeft het aantal pakketten."""
    ia = {i["id"]: i for i in suite_mod.blind_items(res_a)}
    ib = {i["id"]: i for i in suite_mod.blind_items(res_b)}
    gedeeld = [k for k in ia if k in ib]
    os.makedirs(uitmap, exist_ok=True)
    rnd = random.Random(seed)
    sleutel = {"suite": res_a["suite"], "armen": {"A": res_a["arm"], "B": res_b["arm"]}, "pakketten": {}}
    for k in gedeeld:
        a_is_x = rnd.random() < 0.5
        for ronde, xa in ((1, a_is_x), (2, not a_is_x)):
            x, y = (ia[k], ib[k]) if xa else (ib[k], ia[k])
            bron = ia[k].get("bron")
            tekst = _instructie(suite_mod, bool(bron)) + f"\n## Opdracht\n\n{ia[k]['opdracht']}\n"
            if bron:
                tekst += f"\n## Brontekst\n\n{bron}\n"
            tekst += f"\n## Tekst X\n\n{x['tekst']}\n\n## Tekst Y\n\n{y['tekst']}\n"
            naam = f"pakket-{k}-r{ronde}"
            with open(os.path.join(uitmap, naam + ".md"), "w", encoding="utf-8") as fh:
                fh.write(tekst)
            sleutel["pakketten"][naam] = {"X": "A" if xa else "B", "Y": "B" if xa else "A", "item": k, "ronde": ronde}
    with open(os.path.join(uitmap, "SLEUTEL-niet-aan-beoordelaar.json"), "w", encoding="utf-8") as fh:
        json.dump(sleutel, fh, ensure_ascii=False, indent=1)
    sjabloon = {"beoordelaar": "mens (naam of rol)", "X": {"fouten": [], "cijfers": {}},
                "Y": {"fouten": [], "cijfers": {}}, "voorkeur": "X|Y|gelijk", "motivatie": ""}
    with open(os.path.join(uitmap, "oordeel-SJABLOON.json"), "w", encoding="utf-8") as fh:
        json.dump(sjabloon, fh, ensure_ascii=False, indent=1)
    return len(gedeeld) * 2


def _laad(pad):
    with open(pad, encoding="utf-8") as fh:
        return json.load(fh)


def _json_uit(tekst):
    t = (tekst or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):]
    i, j = t.find("{"), t.rfind("}")
    return json.loads(t[i:j + 1])


def beoordeel(uitmap, beoordelaar, max_parallel=2, max_tokens=8000):
    """Laat een beoordelaarsmodel elk pakket beoordelen. Slaat oordeel-<pakket>.json op."""
    sleutel = _laad(os.path.join(uitmap, "SLEUTEL-niet-aan-beoordelaar.json"))
    modellen = {v.get("model") for v in sleutel["armen"].values()}
    if beoordelaar.model in modellen:
        print("WAARSCHUWING: de beoordelaar is hetzelfde model als een beoordeelde arm. Het oordeel is circulair.")
    pakketten = sorted(glob.glob(os.path.join(uitmap, "pakket-*.md")))

    def een(p):
        doel = p.replace("pakket-", "oordeel-").replace(".md", ".json")
        if os.path.exists(doel):
            return "bestond al"
        with open(p, encoding="utf-8") as fh:
            opdracht = fh.read()
        a = client.chat(beoordelaar, [{"role": "user", "content": opdracht}],
                        temperature=0, max_tokens=max_tokens)
        try:
            o = _json_uit(a.content)
        except Exception:
            return f"onleesbaar oordeel ({a.fout or 'geen JSON'})"
        o["beoordelaar"] = f"model:{beoordelaar.model}"
        with open(doel, "w", encoding="utf-8") as fh:
            json.dump(o, fh, ensure_ascii=False, indent=1)
        return "ok"

    return dict(zip([os.path.basename(p) for p in pakketten], client.parallel(een, pakketten, max_parallel)))


def tel(uitmap):
    """Zet oordelen terug naar arm A/B en vat samen (markdown)."""
    sleutel = _laad(os.path.join(uitmap, "SLEUTEL-niet-aan-beoordelaar.json"))
    naam = {k: f"{v.get('naam')} ({v.get('model')})" for k, v in sleutel["armen"].items()}
    voorkeur = {"A": 0, "B": 0, "gelijk": 0}
    cijfers = {"A": {}, "B": {}}
    fouten = {"A": {}, "B": {}}
    per_item = {}
    soorten_beoordelaar = set()
    for pakket, s in sleutel["pakketten"].items():
        p = os.path.join(uitmap, pakket.replace("pakket-", "oordeel-") + ".json")
        if not os.path.exists(p):
            continue
        o = _laad(p)
        soorten_beoordelaar.add("model" if str(o.get("beoordelaar", "")).startswith("model:") else "mens")
        v = o.get("voorkeur")
        winnaar = s.get(v) if v in ("X", "Y") else "gelijk"
        voorkeur[winnaar] += 1
        per_item.setdefault(s["item"], []).append(winnaar)
        for kant in ("X", "Y"):
            arm = s[kant]
            for c, w in ((o.get(kant) or {}).get("cijfers") or {}).items():
                if isinstance(w, (int, float)):
                    cijfers[arm].setdefault(c, []).append(w)
            for f in (o.get(kant) or {}).get("fouten") or []:
                sleutel_f = f"{f.get('soort', '?')}/{f.get('ernst', '?')}"
                fouten[arm][sleutel_f] = fouten[arm].get(sleutel_f, 0) + 1
    consistent = sum(1 for w in per_item.values() if len(w) == 2 and w[0] == w[1])
    paren = sum(1 for w in per_item.values() if len(w) == 2)
    uit = [f"# Blind oordeel: {sleutel['suite']}", ""]
    if "model" in soorten_beoordelaar:
        uit += [f"> {rapport.OORDEEL_LABEL}", ""]
    uit += [f"A = {naam['A']}, B = {naam['B']}", "",
            rapport.tabel(["", "A", "B", "gelijk"], [["voorkeur", voorkeur["A"], voorkeur["B"], voorkeur["gelijk"]]]), "",
            f"Gelijke uitkomst bij omgedraaide volgorde: {consistent} van {paren} paren. "
            "Laag = de beoordelaar kiest vooral op positie; dan zegt de voorkeur weinig.", "",
            f"Tekentoets op voorkeur (gelijk weggelaten): p = {stats.tekentoets(voorkeur['A'], voorkeur['B'])}", ""]
    alle_c = sorted(set(cijfers["A"]) | set(cijfers["B"]))
    if alle_c:
        uit += [rapport.tabel(["cijfer", "A", "B"], [[c, stats.gemiddelde(cijfers["A"].get(c, [])),
                                                    stats.gemiddelde(cijfers["B"].get(c, []))] for c in alle_c]), ""]
    alle_f = sorted(set(fouten["A"]) | set(fouten["B"]))
    if alle_f:
        uit += ["Fouten (soort/ernst), opgeteld over alle beoordelingen:", "",
                rapport.tabel(["soort/ernst", "A", "B"], [[f, fouten["A"].get(f, 0), fouten["B"].get(f, 0)] for f in alle_f]), ""]
    return "\n".join(uit)
