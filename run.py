#!/usr/bin/env python3
"""llm-evalsuite: werklasttests voor lokale taalmodellen achter een OpenAI-compatibel endpoint.

  python3 run.py lijst                                    welke suites er zijn
  python3 run.py zelftest [suite ...]                     bewijst zonder netwerk dat de suites meten wat ze zeggen
  python3 run.py run <suite ...|alle> --arm NAAM          een of meer suites tegen een arm uit de config
        [--config config.lokaal.json] [--runs N] [--snel] [--max-parallel N]
        [--optie sleutel=waarde ...] [--zonder-container] [--uit resultaten]
  python3 run.py vergelijk resultaten/a.json resultaten/b.json
  python3 run.py blind maak resultaten/a.json resultaten/b.json [--map blind/naam]
  python3 run.py blind beoordeel blind/naam [--config ...]  beoordelaarsmodel uit de config (MODELOORDEEL)
  python3 run.py blind tel blind/naam
  python3 run.py voorbeelden [suite ...]                  voorbeelduitslagen opnieuw maken met de schijnserver

Zonder config kan het ook met env-variabelen: EVAL_BASE_URL, EVAL_MODEL, EVAL_API_KEY (arm 'standaard').
"""
import argparse
import json
import os
import sys
import time

from evalsuite import blind, client, rapport, slot, suites, zelftest
from evalsuite.schijnserver import SchijnServer

WORTEL = os.path.dirname(os.path.abspath(__file__))


def cmd_lijst(a):
    for mapnaam, _ in suites.vind():
        m = suites.laad(mapnaam)
        ex = "  [draait alleen]" if getattr(m, "EXCLUSIEF", False) else ""
        print(f"{mapnaam:34s} {m.BESCHRIJVING}{ex}")


def cmd_zelftest(a):
    namen = a.suites or [m for m, _ in suites.vind()]
    totaal_fout = 0
    for n in namen:
        m = suites.laad(n)
        t0 = time.time()
        try:
            uitkomsten = list(m.zelftest())
        except Exception as e:  # een crashende zelftest is een gefaalde zelftest
            uitkomsten = [("zelftest crasht", False, f"{type(e).__name__}: {e}")]
        fout = [u for u in uitkomsten if not u[1]]
        totaal_fout += len(fout)
        status = "OK  " if not fout else "FOUT"
        print(f"[{status}] {m.MAPNAAM:34s} {len(uitkomsten) - len(fout)}/{len(uitkomsten)} checks ({time.time() - t0:.1f} s)")
        for naam, ok, detail in uitkomsten:
            if not ok or a.uitgebreid:
                print(f"         {'ok ' if ok else 'XX '} {naam}  {detail}")
    print("ZELFTEST: " + ("ALLES GROEN" if not totaal_fout else f"{totaal_fout} check(s) rood"))
    return 1 if totaal_fout else 0


def _opties(lijst):
    uit = {}
    for o in lijst or []:
        k, _, v = o.partition("=")
        try:
            uit[k] = json.loads(v)
        except json.JSONDecodeError:
            uit[k] = v
    return uit


def cmd_run(a):
    armen, _, instellingen = client.laad_armen(a.config)
    if a.arm not in armen:
        raise SystemExit(f"arm '{a.arm}' niet gevonden. Beschikbaar: {', '.join(armen) or '(geen; maak config.lokaal.json of zet EVAL_BASE_URL)'}")
    arm = armen[a.arm]
    namen = a.suites
    if namen == ["alle"]:
        namen = [m for m, _ in suites.vind() if not getattr(suites.laad(m), "EXCLUSIEF", False)]
        print("alle niet-exclusieve suites; lange context en doorvoer draai je apart.")
    opties = dict(instellingen.get("opties") or {})
    opties.update(_opties(a.optie))
    if a.zonder_container:
        opties["zonder_container"] = True
    paden, mislukt = [], []
    for n in namen:
        m = suites.laad(n)
        ctx = suites.Context(arm=arm, runs=a.runs, snel=a.snel, max_parallel=a.max_parallel,
                             log=lambda *x, **k: print("  ", *x, **k, flush=True), opties=opties)
        print(f"== {m.MAPNAAM} tegen {arm.naam} ({arm.model})", flush=True)
        try:
            with slot.Slot(os.path.join(WORTEL, a.uit), getattr(m, "EXCLUSIEF", False)):
                r = m.run(ctx)
        except Exception as e:  # één suite die niet kan draaien (bv. geen Docker) stopt de rest niet
            print(f"[overgeslagen] {m.MAPNAAM}: {type(e).__name__}: {e}\n", flush=True)
            mislukt.append(m.MAPNAAM)
            continue
        extra = _extra_md(m, r)
        p = rapport.schrijf(r, a.uit, extra_md=extra)
        paden.append(p)
        print(rapport.markdown(r, extra))
        print(f"-> {p}\n")
    if mislukt:
        print("Niet gedraaid: " + ", ".join(mislukt))
    return 1 if mislukt else 0


def _extra_md(m, r):
    """Optionele suite-functie markdown_extra(resultaat) -> markdown met extra tabellen."""
    f = getattr(m, "markdown_extra", None)
    if not f:
        return ""
    try:
        return f(r) or ""
    except Exception as e:  # een fout in de opmaak mag een uitslag niet kosten
        return f"(extra tabellen niet gelukt: {type(e).__name__}: {e})"


def cmd_vergelijk(a):
    rs = [json.load(open(p, encoding="utf-8")) for p in a.bestanden]
    md = rapport.vergelijk(rs)
    print(md)
    if a.uit:
        open(a.uit, "w", encoding="utf-8").write(md + "\n")


def cmd_blind(a):
    if a.actie == "maak":
        ra, rb = (json.load(open(p, encoding="utf-8")) for p in a.bestanden[:2])
        m = suites.laad(ra["suite"])
        if not hasattr(m, "blind_items"):
            raise SystemExit(f"suite {ra['suite']} heeft geen blinde paarvergelijking")
        map_ = a.map or os.path.join("blind", f"{ra['suite']}-{time.strftime('%Y%m%d-%H%M%S')}")
        n = blind.maak(m, ra, rb, map_)
        print(f"{n} pakketten in {map_}. Geef de beoordelaar alleen pakket-*.md, NIET het SLEUTEL-bestand.")
    elif a.actie == "beoordeel":
        _, beoordelaar, _ = client.laad_armen(a.config)
        if not beoordelaar:
            raise SystemExit("geen 'beoordelaar' in de config")
        for k, v in blind.beoordeel(a.bestanden[0], beoordelaar).items():
            print(f"  {k}: {v}")
        print(rapport.OORDEEL_LABEL)
    elif a.actie == "tel":
        print(blind.tel(a.bestanden[0]))


def cmd_voorbeelden(a):
    namen = a.suites or [m for m, _ in suites.vind()]
    for n in namen:
        m = suites.laad(n)
        maker = getattr(m, "voorbeeld_responders", None)
        paren = maker() if maker else [("voorbeeldmodel-a", m.orakel), ("voorbeeldmodel-b", m.foutief)]
        uitmap = os.path.join(WORTEL, "voorbeelden", m.MAPNAAM)
        rs = []
        try:
            for armnaam, responder in paren:
                r = zelftest.draai_tegen(m, responder, snel=True, model=armnaam, armnaam=armnaam,
                                         runs=getattr(m, "VOORBEELD_RUNS", 1),
                                         opties=getattr(m, "VOORBEELD_OPTIES", {}),
                                         **getattr(m, "VOORBEELD_SERVER", {}))
                r["voorbeeld"] = True
                r["datum"] = "voorbeeld (niet gedateerd)"
                rapport.schrijf(r, uitmap, basisnaam=armnaam, extra_md=_extra_md(m, r))
                rs.append(r)
        except RuntimeError as e:
            print(f"[overgeslagen] {m.MAPNAAM}: {e}")
            continue
        with open(os.path.join(uitmap, "vergelijking.md"), "w", encoding="utf-8") as fh:
            fh.write(rapport.vergelijk(rs) + "\n")
        print(f"[ok] {m.MAPNAAM} -> voorbeelden/{m.MAPNAAM}/")


def main():
    ap = argparse.ArgumentParser(description="llm-evalsuite", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lijst").set_defaults(f=cmd_lijst)
    p = sub.add_parser("zelftest")
    p.add_argument("suites", nargs="*")
    p.add_argument("--uitgebreid", action="store_true")
    p.set_defaults(f=cmd_zelftest)
    p = sub.add_parser("run")
    p.add_argument("suites", nargs="+")
    p.add_argument("--arm", default="standaard")
    p.add_argument("--config", default=client.STANDAARD_CONFIG)
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--snel", action="store_true", help="kleinere variant (minder items, kortere context)")
    p.add_argument("--max-parallel", type=int, default=8)
    p.add_argument("--optie", action="append")
    p.add_argument("--zonder-container", action="store_true")
    p.add_argument("--uit", default="resultaten")
    p.set_defaults(f=cmd_run)
    p = sub.add_parser("vergelijk")
    p.add_argument("bestanden", nargs="+")
    p.add_argument("--uit")
    p.set_defaults(f=cmd_vergelijk)
    p = sub.add_parser("blind")
    p.add_argument("actie", choices=["maak", "beoordeel", "tel"])
    p.add_argument("bestanden", nargs="+")
    p.add_argument("--map")
    p.add_argument("--config", default=client.STANDAARD_CONFIG)
    p.set_defaults(f=cmd_blind)
    p = sub.add_parser("voorbeelden")
    p.add_argument("suites", nargs="*")
    p.set_defaults(f=cmd_voorbeelden)
    a = ap.parse_args()
    sys.exit(a.f(a) or 0)


if __name__ == "__main__":
    main()
