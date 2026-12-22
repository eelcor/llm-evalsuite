import heapq


def sorteer_taken(afhankelijkheden):
    """Topologische volgorde; bij keuze de kleinste taak eerst. ValueError bij een cyclus."""
    voorgangers = {}
    for taak, afh in afhankelijkheden.items():
        voorgangers.setdefault(taak, set()).update(afh)
        for a in afh:
            voorgangers.setdefault(a, set())
    opvolgers = {t: [] for t in voorgangers}
    open_ = {}
    for taak, vs in voorgangers.items():
        open_[taak] = len(vs)
        for v in vs:
            opvolgers[v].append(taak)
    klaar = [t for t, n in open_.items() if n == 0]
    heapq.heapify(klaar)
    volgorde = []
    while klaar:
        taak = heapq.heappop(klaar)
        volgorde.append(taak)
        for o in opvolgers[taak]:
            open_[o] -= 1
            if open_[o] == 0:
                heapq.heappush(klaar, o)
    if len(volgorde) != len(open_):
        raise ValueError("de afhankelijkheden bevatten een cyclus")
    return volgorde
