import heapq
import itertools


def kortste_route(graaf, start, doel):
    """Dijkstra met een heap. Geeft (afstand, route), None als doel onbereikbaar is."""
    knopen = set(graaf)
    for buren in graaf.values():
        for buur, lengte in buren.items():
            knopen.add(buur)
            if lengte < 0:
                raise ValueError("negatieve lengte")
    for k in (start, doel):
        if k not in knopen:
            raise KeyError(k)
    if start == doel:
        return (0, [start])
    afstand = {start: 0}
    vorige = {}
    volgnummer = itertools.count()  # voorkomt dat de heap knooppunten zelf moet vergelijken
    heap = [(0, next(volgnummer), start)]
    klaar = set()
    while heap:
        d, _, knoop = heapq.heappop(heap)
        if knoop in klaar:
            continue
        if knoop == doel:
            break
        klaar.add(knoop)
        for buur, lengte in graaf.get(knoop, {}).items():
            nieuw = d + lengte
            if buur not in afstand or nieuw < afstand[buur]:
                afstand[buur] = nieuw
                vorige[buur] = knoop
                heapq.heappush(heap, (nieuw, next(volgnummer), buur))
    if doel not in afstand:
        return None
    route = [doel]
    while route[-1] != start:
        route.append(vorige[route[-1]])
    return (afstand[doel], route[::-1])
