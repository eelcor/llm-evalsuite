"""Resultaatbestanden (JSON + korte markdown) en vergelijken van armen.

Afspraken voor elk resultaat:
- 'samenvatting' bevat de kerncijfers. Een aandeel staat als {"k": .., "n": ..}, zodat een
  vergelijking er een betrouwbaarheidsinterval en een exacte toets op kan zetten.
- 'meetfouten' telt lege, afgekapte en mislukte antwoorden apart; die tellen niet als score.
- 'instellingen' legt sampling en andere knoppen vast: vergelijk alleen armen met gelijke
  instellingen, anders meet je de instelling in plaats van het model.
- Geen endpoint-adressen en geen sleutels in resultaten.
"""
import datetime as dt
import json
import os
import re

from . import stats

OORDEEL_LABEL = ("MODELOORDEEL: deze cijfers komen van een taalmodel als beoordelaar. Ze zijn niet "
                 "deterministisch en geen meting. Is de beoordelaar hetzelfde model als een van de "
                 "beoordeelde armen, dan is het oordeel circulair: dan meet je zelfbeeld.")
VOORBEELD_LABEL = ("VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste "
                   "antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien "
                   "hoe een uitslag eruitziet.")


def resultaat(suite, arm, samenvatting, items, meetfouten=None, instellingen=None, extra=None, versie="1"):
    r = {
        "suite": suite,
        "suite_versie": versie,
        "arm": arm.publiek() if hasattr(arm, "publiek") else arm,
        "datum": dt.datetime.now().isoformat(timespec="seconds"),
        "instellingen": instellingen or {},
        "samenvatting": samenvatting,
        "meetfouten": meetfouten or {},
        "items": items,
    }
    if extra:
        r.update(extra)
    return r


def _fmt(v):
    if v is None:
        return "—"
    if isinstance(v, dict) and set(v) == {"k", "n"}:
        k, n = v["k"], v["n"]
        if n == 0:
            return "0/0"
        lo, hi = stats.wilson(k, n)
        return f"{k}/{n} ({100 * k / n:.0f}%, 95%-bi {100 * lo:.0f}–{100 * hi:.0f}%)"
    if isinstance(v, float):
        return f"{v:.3g}" if abs(v) < 1000 else f"{v:,.0f}".replace(",", ".")
    if isinstance(v, (list, dict)):
        s = json.dumps(v, ensure_ascii=False)
        return s if len(s) < 60 else s[:57] + "…"
    return str(v)


def tabel(koppen, rijen):
    uit = ["| " + " | ".join(koppen) + " |", "|" + "|".join("---" for _ in koppen) + "|"]
    for r in rijen:
        uit.append("| " + " | ".join(str(x).replace("|", "\\|") for x in r) + " |")
    return "\n".join(uit)


def markdown(r, extra_md=""):
    regels = [f"# {r['suite']} — {r['arm'].get('naam')} ({r['arm'].get('model')})", ""]
    if r.get("voorbeeld"):
        regels += [f"> {VOORBEELD_LABEL}", ""]
    regels += [f"Datum: {r['datum']}  ", f"Instellingen: `{json.dumps(r['instellingen'], ensure_ascii=False)}`", ""]
    regels += ["## Samenvatting", "", tabel(["maat", "waarde"], [(k, _fmt(v)) for k, v in r["samenvatting"].items()]), ""]
    mf = r.get("meetfouten") or {}
    if mf:
        regels += ["## Meetfouten (tellen niet als score)", "",
                   tabel(["soort", "aantal"], [(k, v) for k, v in mf.items() if v or k == "totaal"]), ""]
    if r.get("opmerkingen"):
        regels += ["## Opmerkingen", ""] + [f"- {o}" for o in r["opmerkingen"]] + [""]
    if extra_md:
        regels += [extra_md.rstrip(), ""]
    return "\n".join(regels)


def schrijf(r, uitmap, basisnaam=None, extra_md=""):
    """Schrijft <basisnaam>.json en .md. extra_md: suite-specifieke tabellen (suite.markdown_extra)."""
    os.makedirs(uitmap, exist_ok=True)
    if not basisnaam:
        stempel = r["datum"].replace(":", "").replace("-", "")
        basisnaam = f"{r['suite']}-{_veilig(r['arm'].get('naam'))}-{stempel}"
    pj = os.path.join(uitmap, basisnaam + ".json")
    with open(pj, "w", encoding="utf-8") as fh:
        json.dump(r, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(uitmap, basisnaam + ".md"), "w", encoding="utf-8") as fh:
        fh.write(markdown(r, extra_md) + "\n")
    return pj


def _veilig(s):
    return re.sub(r"[^\w.-]+", "_", str(s or "arm"))


def vergelijk(resultaten):
    """Markdown-tabel van de samenvattingen naast elkaar; bij twee armen ook Δ en Fisher-p."""
    if not resultaten:
        return ""
    suites = {r["suite"] for r in resultaten}
    koppen = ["maat"] + [f"{r['arm'].get('naam')}" for r in resultaten]
    twee = len(resultaten) == 2
    if twee:
        koppen += ["Δ (B−A)", "p (Fisher)"]
    sleutels = []
    for r in resultaten:
        for k in r["samenvatting"]:
            if k not in sleutels:
                sleutels.append(k)
    rijen = []
    for k in sleutels:
        vals = [r["samenvatting"].get(k) for r in resultaten]
        rij = [k] + [_fmt(v) if v is not None else "—" for v in vals]
        if twee:
            a, b = vals
            if isinstance(a, dict) and isinstance(b, dict) and {"k", "n"} <= set(a) and {"k", "n"} <= set(b) and a["n"] and b["n"]:
                rij.append(f"{100 * (b['k'] / b['n'] - a['k'] / a['n']):+.0f} pp")
                rij.append(str(stats.fisher(a["k"], a["n"] - a["k"], b["k"], b["n"] - b["k"])))
            elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
                rij += [f"{b - a:+.3g}", ""]
            else:
                rij += ["", ""]
        rijen.append(rij)
    uit = [f"# Vergelijking: {', '.join(sorted(suites))}", ""]
    if len(suites) > 1:
        uit += ["> Let op: verschillende suites in één vergelijking.", ""]
    inst = {json.dumps(r.get("instellingen"), sort_keys=True) for r in resultaten}
    if len(inst) > 1:
        uit += ["> Let op: de armen hebben verschillende instellingen. Dan meet je (ook) de instelling.", ""]
    if any(r.get("voorbeeld") for r in resultaten):
        uit += [f"> {VOORBEELD_LABEL}", ""]
    uit += [tabel(koppen, rijen), ""]
    mf = [r.get("meetfouten", {}).get("totaal", 0) for r in resultaten]
    uit += ["Meetfouten (totaal): " + ", ".join(f"{r['arm'].get('naam')} {m}" for r, m in zip(resultaten, mf)), ""]
    return "\n".join(uit)
