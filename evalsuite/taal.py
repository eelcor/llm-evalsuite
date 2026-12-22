"""Deterministische taalhulpmiddelen voor Nederlandse tekst (geen LLM, geen externe pakketten).

Alles hier is heuristiek: goed genoeg om verschillen tussen modellen zichtbaar te maken,
niet om een tekst taalkundig te keuren. Twijfelgevallen horen bij het blinde oordeel.
"""
import re
import unicodedata

# ---------------------------------------------------------------- basis

def normaliseer(s):
    """Kleine letters, zonder accenten, witruimte samengevoegd. Voor vergelijken, niet voor tonen."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


RE_WOORD = re.compile(r"[0-9A-Za-zÀ-ÖØ-öø-ÿĀ-žƀ-ɏ]+(?:[-'’][0-9A-Za-zÀ-ÖØ-öø-ÿĀ-žƀ-ɏ]+)*")


def woorden(s):
    return RE_WOORD.findall(s or "")


def zonder_markdown(s):
    """Haalt codeblokken, koppen en tabellen weg. Elk opsommingspunt wordt een eigen zin;
    alinea's blijven gescheiden door een lege regel."""
    s = re.sub(r"```.*?```", " ", s or "", flags=re.S)
    blokken, huidig = [], []
    regels = s.splitlines()
    for i, r in enumerate(regels):
        t = r.strip()
        volgende = regels[i + 1].strip() if i + 1 < len(regels) else ""
        if not t or t.startswith("#") or t.startswith("|") or re.fullmatch(r"[-=*_]{3,}", t):
            if huidig:
                blokken.append(" ".join(huidig))
                huidig = []
            continue
        if re.fullmatch(r"(\*\*|__)[^*_]+(\*\*|__):?", t):  # vetgedrukte regel = kopje
            if huidig:
                blokken.append(" ".join(huidig))
                huidig = []
            continue
        punt = re.match(r"^([-*•]|\d+[.)])\s+", t)
        t = re.sub(r"^([-*•]|\d+[.)])\s+", "", t)
        t = re.sub(r"\*\*|__", "", t)
        # korte regel zonder leesteken, gevolgd door een regel met een hoofdletter of niets: een los kopje
        kort_zonder_punt = (not re.search(r"[.!?:;,]$", t) and len(woorden(t)) <= 8
                            and not re.match(r"[a-zà-ÿ]", volgende))
        if punt or kort_zonder_punt:  # opsommingspunt of los kopje: eigen zin
            if huidig:
                blokken.append(" ".join(huidig))
                huidig = []
            if t and not re.search(r"[.!?:]$", t):
                t += "."
            blokken.append(t)
        else:
            huidig.append(t)
    if huidig:
        blokken.append(" ".join(huidig))
    return "\n\n".join(b for b in blokken if b)


def zinnen(s):
    """Zinnen van minstens één woord, na het weghalen van markdown."""
    uit = []
    for blok in zonder_markdown(s).split("\n\n"):
        t = re.sub(r"\b(bijv|bv|o\.a|d\.w\.z|m\.u\.v|incl|excl|ca|nr|art|mr|mw|dhr|drs|ir|dr|prof)\.", r"\1§", blok,
                   flags=re.I)
        delen = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý0-9\"'“‘„(]|[\U0001F300-\U0001FAFF\u2600-\u27BF])", t)
        uit += [d.replace("§", ".").strip() for d in delen if woorden(d)]
    return uit


# ---------------------------------------------------------------- leesbaarheid

WORDEN = r"\b(word|wordt|worden|werd|werden|geworden)\b"
DEELWOORD = r"\b(ge\w{2,}(d|t|en)|\w+(ge)\w{2,}(d|t|en)|be\w{2,}(d|t)|ver\w{2,}(d|t|en)|ont\w{2,}(d|t|en)|her\w{2,}(d|t))\b"
ZIJN_DOOR = r"\b(is|zijn|was|waren)\b.*\bdoor\b"


def is_lijdend(zin):
    z = zin.lower()
    if re.search(WORDEN, z) and re.search(DEELWOORD, z):
        return True
    return bool(re.search(ZIJN_DOOR, z) and re.search(DEELWOORD, z))


def leesbaarheid(tekst, ambtelijk=()):
    """Maten die bij B1-schrijven horen. ambtelijk = lijst termen die als 'moeilijk' gelden."""
    zs = zinnen(tekst)
    lengtes = [len(woorden(z)) for z in zs]
    low = normaliseer(tekst)
    gevonden = sorted({t for t in ambtelijk if re.search(r"(?<!\w)" + re.escape(normaliseer(t)) + r"(?!\w)", low)})
    return {
        "zinnen": len(zs),
        "woorden": len(woorden(tekst)),
        "gem_zinslengte": round(sum(lengtes) / len(lengtes), 1) if lengtes else 0.0,
        "langste_zin": max(lengtes) if lengtes else 0,
        "lijdend_aandeel": round(sum(is_lijdend(z) for z in zs) / len(zs), 3) if zs else 0.0,
        "ambtelijke_termen": gevonden,
    }


# ---------------------------------------------------------------- getallen

def _norm_getal(g):
    g = g.rstrip(".,")
    g = re.sub(r",-$", "", g)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", g):
        g = g.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", g):
        g = g.replace(",", "")
    elif re.fullmatch(r"\d+,\d+", g):
        g = g.replace(",", ".")
    if re.fullmatch(r"\d+\.0+", g):
        g = g.split(".")[0]
    return g


def getallen(tekst):
    """Set genormaliseerde getallen: '1.500', '1500' en '1.500,00' worden allemaal '1500'."""
    tekst = re.sub(r"\b(\d{1,2}):(\d{2})\b", r"\1.\2", tekst or "")  # 21:00 telt als 21.00, niet als 21 en 00
    return {_norm_getal(m.group(0)) for m in re.finditer(r"\d[\d.,]*\d|\d", tekst)}


def bevat_getal(tekst, getal):
    return _norm_getal(str(getal)) in getallen(tekst)


# ---------------------------------------------------------------- taalzuiverheid

NIET_LATIJN = [
    ("han", 0x4E00, 0x9FFF), ("han_ext", 0x3400, 0x4DBF), ("kana", 0x3040, 0x30FF),
    ("hangul", 0xAC00, 0xD7AF), ("hangul_jamo", 0x1100, 0x11FF), ("cyrillisch", 0x0400, 0x04FF),
    ("arabisch", 0x0600, 0x06FF), ("hebreeuws", 0x0590, 0x05FF), ("devanagari", 0x0900, 0x097F),
    ("thai", 0x0E00, 0x0E7F), ("cjk_leesteken", 0x3000, 0x303F), ("volle_breedte", 0xFF00, 0xFFEF),
]

# Engelse functiewoorden die GEEN Nederlands woord zijn. Kort gehouden: woorden die in beide
# talen bestaan (is, was, in, over, men, die) staan er bewust niet in.
ENGELS = {
    "the", "and", "with", "because", "however", "therefore", "which", "would", "could", "should",
    "their", "there", "about", "through", "while", "these", "those", "being", "between", "during",
    "without", "another", "something", "really", "always", "never", "people", "world", "little",
    "together", "although", "whether", "whose", "within", "towards",
}


def _blok(cp):
    for naam, lo, hi in NIET_LATIJN:
        if lo <= cp <= hi:
            return naam
    return None


def is_emoji(cp):
    return 0x1F300 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or cp == 0xFE0F


def taalzuiverheid(tekst):
    """Vreemd schrift per Unicode-blok, Engelse functiewoorden en emoji (aparte categorie).

    Nederlandse diakrieten, het euroteken, typografische aanhalingstekens en emoji gelden
    NOOIT als vreemd schrift: anders tel je stijl of correct Nederlands als fout.
    """
    tekst = tekst or ""
    blokken, voorbeelden, emoji = {}, [], 0
    for i, ch in enumerate(tekst):
        cp = ord(ch)
        if is_emoji(cp):
            emoji += 1
            continue
        b = _blok(cp)
        if b:
            blokken[b] = blokken.get(b, 0) + 1
            if len(voorbeelden) < 5:
                voorbeelden.append(tekst[max(0, i - 25):i + 15].replace("\n", " "))
    eng = [w for w in woorden(tekst) if w.lower() in ENGELS]
    return {"vreemd_schrift": sum(blokken.values()), "blokken": blokken, "voorbeelden": voorbeelden,
            "engels": len(eng), "engelse_woorden": sorted(set(w.lower() for w in eng)), "emoji": emoji}


# ---------------------------------------------------------------- procestekst en vorm

PROCESTEKST = re.compile(
    r"(ik heb (nu )?(genoeg|voldoende) (informatie|gelezen|gevonden|context)"
    r"|laat me (\w+ ){0,3}(zoeken|kijken|nadenken|controleren|bekijken|nagaan|opzoeken)"
    r"|ik ga (nu |eerst )?(zoeken|kijken|de tool|het document)"
    r"|(mijn|het) (afronding|eindantwoord|definitieve antwoord) (is|luidt|volgt|komt)"
    r"|op basis van mijn (zoek|onderzoek|lees)"
    r"|hieronder (volgt|vind je|staat) mijn"
    r"|als (ai|taalmodel|assistent) (kan|ben|heb)"
    r"|ik zal (nu|eerst) "
    r"|tool[_ ]?call|function[_ ]?call|<\|?\w+\|>)",
    re.I)


def procestekst(tekst):
    """Zinsdelen die over het eigen werkproces gaan in plaats van over de inhoud."""
    return [m.group(0) for m in PROCESTEKST.finditer(tekst or "")]


def markdown_links(tekst):
    return len(re.findall(r"\[[^\]\n]+\]\([^)\s]+\)", tekst or ""))


def opsommingen(tekst):
    return len(re.findall(r"^\s*([-*•]|\d+[.)])\s+", tekst or "", flags=re.M))


def ngrammen(tekst, n=5):
    w = [x.lower() for x in woorden(tekst)]
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def overname(tekst, bronnen, n=5):
    """Aandeel woord-n-grammen van tekst dat letterlijk in een van de bronnen staat (0..1)."""
    eigen = ngrammen(tekst, n)
    if not eigen:
        return 0.0
    bron = set()
    for b in bronnen:
        bron |= ngrammen(b, n)
    return round(len(eigen & bron) / len(eigen), 3)


def jaccard(a, b):
    a, b = set(a), set(b)
    if not a and not b:
        return 1.0
    return round(len(a & b) / len(a | b), 3)


def inhoudswoorden(tekst):
    """Woorden van 4+ letters, genormaliseerd: grove maat voor inhoudelijke overlap."""
    return {normaliseer(w) for w in woorden(tekst) if len(w) >= 4}


def zinsopeningen(tekst, n=4):
    """De eerste n woorden van elke zin, genormaliseerd."""
    return [" ".join(normaliseer(w) for w in woorden(z)[:n]) for z in zinnen(tekst) if len(woorden(z)) >= n]


def vraagzinnen(tekst):
    zs = zinnen(tekst)
    return sum(1 for z in zs if z.rstrip().endswith("?")), len(zs)
