import heapq


def sorteer_taken(afhankelijkheden):
    # Plausibele fout: alleen de sleutels van de dict worden als taak gezien. Een taak die alleen
    # als afhankelijkheid voorkomt, geeft een KeyError.
    open_ = {t: len(set(a)) for t, a in afhankelijkheden.items()}
    opvolgers = {t: [] for t in afhankelijkheden}
    for t, afh in afhankelijkheden.items():
        for a in set(afh):
            opvolgers[a].append(t)
    klaar = [t for t, n in open_.items() if n == 0]
    heapq.heapify(klaar)
    uit = []
    while klaar:
        t = heapq.heappop(klaar)
        uit.append(t)
        for o in opvolgers[t]:
            open_[o] -= 1
            if open_[o] == 0:
                heapq.heappush(klaar, o)
    if len(uit) != len(open_):
        raise ValueError("cyclus")
    return uit
