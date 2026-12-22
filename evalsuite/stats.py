"""Kleine statistiek zonder externe pakketten.

Vuistregels die in de README staan:
- Een pass-rate zonder betrouwbaarheidsinterval zegt weinig bij kleine aantallen.
- Tel (k, n) en vergelijk tellingen met een exacte toets, niet percentages op het oog.
- Gepaarde opgaven (zelfde opgave, twee armen) vergelijk je met een tekentoets.
"""
import math


def deel(k, n):
    return {"k": int(k), "n": int(n)}


def wilson(k, n, z=1.96):
    """95%-betrouwbaarheidsinterval (Wilson) voor k successen uit n."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    noemer = 1 + z * z / n
    midden = (p + z * z / (2 * n)) / noemer
    marge = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / noemer
    return (round(max(0.0, midden - marge), 3), round(min(1.0, midden + marge), 3))


def fisher(a, b, c, d):
    """Tweezijdige exacte toets van Fisher op [[a, b], [c, d]].

    Typisch: a = treffers arm A, b = niet-treffers arm A, c/d idem arm B.
    """
    n = a + b + c + d
    rij1, kol1 = a + b, a + c

    def kans(x):
        return math.comb(kol1, x) * math.comb(n - kol1, rij1 - x) / math.comb(n, rij1)

    p_obs = kans(a)
    lo, hi = max(0, rij1 + kol1 - n), min(rij1, kol1)
    p = sum(kans(x) for x in range(lo, hi + 1) if kans(x) <= p_obs * (1 + 1e-9))
    return round(min(1.0, p), 4)


def tekentoets(winst, verlies):
    """Tweezijdige tekentoets voor gepaarde vergelijkingen (gelijkspel weglaten)."""
    n = winst + verlies
    if n == 0:
        return 1.0
    k = min(winst, verlies)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, p), 4)


def gemiddelde(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def sd(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return 0.0
    m = sum(xs) / len(xs)
    return round(math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)), 3)


def cv(xs):
    """Variatiecoëfficiënt (sd / gemiddelde): spreiding tussen runs, los van de schaal."""
    m = gemiddelde(xs)
    return round(sd(xs) / m, 3) if m else None


def mediaan(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    h = len(xs) // 2
    return xs[h] if len(xs) % 2 else round((xs[h - 1] + xs[h]) / 2, 3)


def percentiel(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    i = min(len(xs) - 1, max(0, int(round(p / 100 * (len(xs) - 1)))))
    return xs[i]
