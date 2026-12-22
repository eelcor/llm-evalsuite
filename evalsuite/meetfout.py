"""Meetfouten zijn geen scores.

Een leeg antwoord, een afgekapt antwoord of een HTTP-fout zegt iets over de MEETOPSTELLING
(te weinig tokens, denkstap die het budget opeet, server die weigert), niet over hoe goed
het model de taak kan. Daarom tellen we ze apart en rekenen we ze niet mee in de pass-rate.
Rapporteer ze wél: veel meetfouten betekent dat de uitslag weinig zegt.
"""

SOORTEN = ("verbinding", "http", "afgekapt", "denken_zonder_antwoord", "leeg")


def meetfout(antwoord, lengte_ok=False, tool_ok=True):
    """Geeft de soort meetfout of None.

    lengte_ok: finish_reason 'length' is verwacht (bijv. doorvoertests met ignore_eos).
    tool_ok:   een antwoord met alleen tool_calls en lege content telt als geldig.
    """
    a = antwoord
    if a.fout:
        return "http" if a.http_status else "verbinding"
    if a.finish_reason == "length" and not lengte_ok:
        return "afgekapt"
    if not (a.content or "").strip() and not (tool_ok and a.tool_calls):
        return "denken_zonder_antwoord" if (a.reasoning or "").strip() else "leeg"
    return None


def tel(soorten):
    """Telt een lijst meetfoutsoorten (None = geen meetfout)."""
    uit = {s: 0 for s in SOORTEN}
    for s in soorten:
        if s:
            uit[s] = uit.get(s, 0) + 1
    uit["totaal"] = sum(v for k, v in uit.items() if k != "totaal")
    return uit
