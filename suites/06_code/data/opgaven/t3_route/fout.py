import heapq


def kortste_route(graaf, start, doel):
    # Plausibele fout: een knooppunt wordt 'bezocht' zodra het voor het eerst ontdekt wordt,
    # niet pas als het van de heap komt. Een later gevonden, kortere weg wordt dan genegeerd.
    knopen = set(graaf) | {b for buren in graaf.values() for b in buren}
    if start not in knopen or doel not in knopen:
        raise KeyError(start if start not in knopen else doel)
    if any(l < 0 for buren in graaf.values() for l in buren.values()):
        raise ValueError("negatieve lengte")
    bezocht = {start}
    heap = [(0, start, [start])]
    while heap:
        d, knoop, route = heapq.heappop(heap)
        if knoop == doel:
            return (d, route)
        for buur, lengte in graaf.get(knoop, {}).items():
            if buur not in bezocht:
                bezocht.add(buur)
                heapq.heappush(heap, (d + lengte, buur, route + [buur]))
    return None
