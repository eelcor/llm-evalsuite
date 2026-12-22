"""Beeldbegrip: haalt het model de juiste gegevens uit een beeld?

Vijftien zelf getekende beelden van de fictieve gemeente Voorbeeldstad: staafdiagram, lijngrafiek,
cirkeldiagram, staafdiagram met een as die niet bij nul begint, tabel, ingevuld formulier, bord met
openingstijden, schuine stempels, tekst met laag contrast, kassabon, stroomschema, plattegrond,
kalender, dichtbedrukte pagina en bijna gelijke getallen. Per beeld 2 tot 4 deelvragen.

Het model antwoordt in een vaste vorm, één regel per deelvraag ("LABEL: antwoord"). De score per
beeld is het aandeel goede deelvragen (0, 1/3, 2/3, 1). Getallen, bedragen, tijden en datums
worden genormaliseerd: 1.240 = 1240, € 10,62 = 10.62 euro, 20.00 uur = 20:00, 3 mei = 03-05-2027.
Noemt het model bij een deelvraag ook een fout-maar-plausibel antwoord ("Oosterhaven of
Kanaalzone"), dan telt die deelvraag niet: gokken tussen kandidaten levert niets op.

De beelden maakt maak_beelden.py (Pillow); ze worden meegeleverd, zodat iedereen dezelfde pixels
toetst. Deze suite zelf gebruikt alleen de standaardbibliotheek. Zie LEESMIJ.md.
"""
import base64
import hashlib
import json
import os
import re
import struct
import sys
import zlib
from decimal import Decimal, InvalidOperation

from evalsuite import meetfout, rapport, stats, taal
from evalsuite.zelftest import Toets, draai_tegen

NAAM = "beeld"
BESCHRIJVING = "beeldbegrip op zelf getekende beelden: grafieken, tabel, formulier, tekst in beeld, schema's"
EXCLUSIEF = False
VERSIE = "1"

HIER = os.path.dirname(os.path.abspath(__file__))
BEELDMAP = os.path.join(HIER, "beelden")
VRAGENBESTAND = os.path.join(BEELDMAP, "vragen.json")

STANDAARD_MAX_TOKENS = 8192      # ruim: een model met denkstap heeft voor de dichtbedrukte pagina veel nodig
MAX_ZIJDE = 1280                 # de meegeleverde beelden zijn hooguit zo groot (gangbaar formaat)
SOORTEN_ONDERDEEL = ("getal", "tekst", "code", "tijd", "datum")
VORMZIN = ("Antwoord met precies deze regels, in deze volgorde, en verder niets. "
           "Geef per regel één antwoord, zonder toelichting.")

# ---------------------------------------------------------------- vragen en prompt


def laad_vragen(pad=VRAGENBESTAND):
    with open(pad, encoding="utf-8") as fh:
        return json.load(fh)["beelden"]


def prompt(item):
    regels = [f"{o['label']}: <vraag {i}: {o['invul']}>" for i, o in enumerate(item["onderdelen"], start=1)]
    return item["vraag"].strip() + "\n\n" + VORMZIN + "\n" + "\n".join(regels)


def kies(alle, ctx):
    """Welke beelden: optie items=alle of items=id1,id2 (ook een soort mag); anders snel = kleine set."""
    keuze = ctx.optie("items")
    if keuze and keuze != "alle":
        namen = {x.strip() for x in str(keuze).split(",")}
        return [b for b in alle if b["id"] in namen or b["soort"] in namen]
    if keuze == "alle" or not ctx.snel:
        return alle
    return [b for b in alle if b.get("snel")] or alle[:5]


# ---------------------------------------------------------------- PNG met alleen de standaardbibliotheek

PNG_HANDTEKENING = b"\x89PNG\r\n\x1a\n"
BEELDCHUNKS = {"IHDR", "PLTE", "tRNS", "IDAT", "IEND", "gAMA", "cHRM", "sRGB", "pHYs", "sBIT", "bKGD"}
KANALEN = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def png_chunks(data):
    """[(soort, inhoud)] met CRC-controle; ValueError als het geen geldige PNG is."""
    if data[:8] != PNG_HANDTEKENING:
        raise ValueError("geen PNG-handtekening")
    pos, uit = 8, []
    while pos + 8 <= len(data):
        n, soort = struct.unpack(">I4s", data[pos:pos + 8])
        inhoud, crc = data[pos + 8:pos + 8 + n], data[pos + 8 + n:pos + 12 + n]
        if len(inhoud) != n or len(crc) != 4:
            raise ValueError("afgekapte chunk")
        if zlib.crc32(soort + inhoud) != struct.unpack(">I", crc)[0]:
            raise ValueError(f"CRC-fout in chunk {soort!r}")
        uit.append((soort.decode("latin-1"), inhoud))
        pos += 12 + n
        if soort == b"IEND":
            break
    if not uit or uit[0][0] != "IHDR" or uit[-1][0] != "IEND":
        raise ValueError("IHDR of IEND ontbreekt")
    return uit


def png_info(data):
    chunks = png_chunks(data)
    b, h, diepte, kleur, _, _, interlace = struct.unpack(">IIBBBBB", chunks[0][1])
    return {"breedte": b, "hoogte": h, "diepte": diepte, "kleur": kleur, "interlace": interlace,
            "chunks": [s for s, _ in chunks]}


def _ontfilter(ruw, b, h, bpp):
    stride = b * bpp
    rijen, vorige, i = [], bytearray(stride), 0
    for _ in range(h):
        f, rij = ruw[i], bytearray(ruw[i + 1:i + 1 + stride])
        i += 1 + stride
        if f == 1:
            for x in range(bpp, stride):
                rij[x] = (rij[x] + rij[x - bpp]) & 255
        elif f == 2:
            rij = bytearray((a + c) & 255 for a, c in zip(rij, vorige))
        elif f == 3:
            for x in range(stride):
                links = rij[x - bpp] if x >= bpp else 0
                rij[x] = (rij[x] + ((links + vorige[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = rij[x - bpp] if x >= bpp else 0
                c = vorige[x - bpp] if x >= bpp else 0
                bo = vorige[x]
                p = a + bo - c
                pa, pb, pc = abs(p - a), abs(p - bo), abs(p - c)
                rij[x] = (rij[x] + (a if pa <= pb and pa <= pc else bo if pb <= pc else c)) & 255
        elif f != 0:
            raise ValueError(f"onbekend PNG-filter {f}")
        rijen.append(rij)
        vorige = rij
    return rijen


def decodeer_png(data):
    """(breedte, hoogte, kleurtype, rijen) voor 8-bit PNG zonder interlace; palet wordt RGB(A)."""
    chunks = png_chunks(data)
    b, h, diepte, kleur, _, _, interlace = struct.unpack(">IIBBBBB", chunks[0][1])
    if diepte != 8 or interlace or kleur not in KANALEN:
        raise ValueError("alleen 8-bit PNG zonder interlace kan verkleind worden")
    ruw = zlib.decompress(b"".join(c for s, c in chunks if s == "IDAT"))
    rijen = _ontfilter(ruw, b, h, KANALEN[kleur])
    if kleur == 3:
        palet = dict(chunks).get("PLTE", b"")
        trns = dict(chunks).get("tRNS")
        kleuren = [palet[i:i + 3] for i in range(0, len(palet), 3)]
        if trns:
            kleuren = [k + bytes([trns[i] if i < len(trns) else 255]) for i, k in enumerate(kleuren)]
        rijen = [bytearray(b"".join(kleuren[p] for p in rij)) for rij in rijen]
        kleur = 6 if trns else 2
    return b, h, kleur, rijen


def maak_png(b, h, kleur, rijen):
    def chunk(soort, inhoud):
        return struct.pack(">I", len(inhoud)) + soort + inhoud + struct.pack(">I", zlib.crc32(soort + inhoud))
    ruw = b"".join(b"\x00" + bytes(r) for r in rijen)
    return (PNG_HANDTEKENING + chunk(b"IHDR", struct.pack(">IIBBBBB", b, h, 8, kleur, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(ruw, 9)) + chunk(b"IEND", b""))


def verklein_png(data, max_zijde):
    """(png, verkleind?) met de langste zijde hooguit max_zijde; middeling per blok, zonder Pillow."""
    info = png_info(data)
    b, h = info["breedte"], info["hoogte"]
    if max(b, h) <= max_zijde:
        return data, False
    b, h, kleur, rijen = decodeer_png(data)
    bpp = KANALEN[kleur]
    schaal = max_zijde / max(b, h)
    nb, nh = max(1, round(b * schaal)), max(1, round(h * schaal))
    xg = [x * b // nb for x in range(nb + 1)]
    yg = [y * h // nh for y in range(nh + 1)]
    breedtes = [xg[i + 1] - xg[i] for i in range(nb) for _ in range(bpp)]
    horizontaal = []
    for rij in rijen:
        horizontaal.append([sum(rij[xg[t] * bpp + k:xg[t + 1] * bpp:bpp]) for t in range(nb) for k in range(bpp)])
    nieuw = []
    for t in range(nh):
        y0, y1 = yg[t], yg[t + 1]
        sommen = [sum(kolom) for kolom in zip(*horizontaal[y0:y1])]
        nieuw.append(bytes(min(255, (s + (w * (y1 - y0)) // 2) // (w * (y1 - y0)))
                           for s, w in zip(sommen, breedtes)))
    return maak_png(nb, nh, kleur, nieuw), True


def data_url(png):
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


# ---------------------------------------------------------------- antwoord lezen


def _schoon_regel(r):
    r = r.strip()
    if r.startswith("|"):
        cellen = [c.strip() for c in r.strip("|").split("|")]
        if len(cellen) >= 2:
            r = cellen[0] + ": " + cellen[1]
    r = r.replace("**", "").replace("__", "").replace("`", "")
    r = re.sub(r"^(?:[-*•>]+\s*|\d+[.)]\s+)", "", r)
    return r.strip()


def _schoon_waarde(w):
    return w.strip().strip("<>").strip().strip("\"'“”‘’*").strip()


def _label_patroon(label):
    delen = [re.escape(d) for d in label.split("_") if d]
    return re.compile(r"^" + r"[\s_\-]*".join(delen) + r"(?![A-Za-z0-9_])\s*(?:[:=]|[-–—](?=\s))?\s*(.*)$", re.I)


def lees_waarden(tekst, labels):
    """{label: antwoordtekst}. Telt alleen regels die met een label beginnen; het laatste voorkomen wint.
    Kopjes, opsommingstekens, vet, nummering en markdown-tabellen worden verdragen."""
    patronen = sorted(((lab, _label_patroon(lab)) for lab in labels), key=lambda x: -len(x[0]))
    regels = [_schoon_regel(r) for r in (tekst or "").splitlines()]
    uit = {}
    for i, r in enumerate(regels):
        for label, pat in patronen:
            m = pat.match(r)
            if not m:
                continue
            waarde = _schoon_waarde(m.group(1))
            if not waarde:  # antwoord op de volgende regel
                for volgende in regels[i + 1:]:
                    if volgende:
                        if not any(p.match(volgende) for _, p in patronen):
                            waarde = _schoon_waarde(volgende)
                        break
            uit[label] = waarde
            break
    return uit


# ---------------------------------------------------------------- normaliseren en vergelijken

MAANDNAMEN = {"januari": 1, "jan": 1, "februari": 2, "feb": 2, "maart": 3, "mrt": 3, "mar": 3, "april": 4,
              "apr": 4, "mei": 5, "juni": 6, "jun": 6, "juli": 7, "jul": 7, "augustus": 8, "aug": 8,
              "september": 9, "sept": 9, "sep": 9, "oktober": 10, "okt": 10, "oct": 10, "november": 11,
              "nov": 11, "december": 12, "dec": 12}
RE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
RE_MAANDNAAM = re.compile(r"(?<!\d)(\d{1,2})(?:e|ste|de)?\s+(" + "|".join(sorted(MAANDNAMEN, key=len, reverse=True))
                          + r")\b")
RE_DATUM = re.compile(r"(?<![\d.,])(\d{1,2})[-/.](\d{1,2})(?:[-/.](\d{2,4}))?(?!\d)")
RE_TIJD = re.compile(r"(?<![\d.,:])(\d{1,2})\s*[:.u]\s*(\d{2})(?!\d)")
RE_UUR = re.compile(r"(?<![\d.,:])(\d{1,2})\s*uur\b")


def getallen(tekst):
    """Set Decimals: '1.240', '1240' en '1,240' worden 1240; '10,62' en '10.62' worden 10.62."""
    uit = set()
    for g in taal.getallen(tekst):
        try:
            uit.add(Decimal(g))
        except InvalidOperation:
            pass
    return uit


def tijden(tekst):
    t, uit = taal.normaliseer(tekst), set()

    def weg(m):
        uur, minuut = int(m.group(1)), int(m.group(2))
        if uur <= 24 and minuut < 60:
            uit.add((uur, minuut))
        return " "
    rest = RE_TIJD.sub(weg, t)
    uit |= {(int(m.group(1)), 0) for m in RE_UUR.finditer(rest) if int(m.group(1)) <= 24}
    return uit


def datums(tekst):
    """Set (dag, maand): '3 mei', '03-05-2027', '3/5' en '2027-05-03' worden allemaal (3, 5)."""
    t, uit = taal.normaliseer(tekst), set()

    def iso(m):
        uit.add((int(m.group(3)), int(m.group(2))))
        return " "

    def naam(m):
        uit.add((int(m.group(1)), MAANDNAMEN[m.group(2)]))
        return " "
    t = RE_MAANDNAAM.sub(naam, RE_ISO.sub(iso, t))
    uit |= {(int(m.group(1)), int(m.group(2))) for m in RE_DATUM.finditer(t)}
    return {(d, m) for d, m in uit if 1 <= d <= 31 and 1 <= m <= 12}


def _alnum(s):
    return re.sub(r"[^0-9A-Z]", "", taal.normaliseer(s).upper())


def _bevat_term(genormaliseerd, term):
    t = taal.normaliseer(term)
    return bool(t) and re.search(r"(?<![0-9a-z])" + re.escape(t) + r"(?![0-9a-z])", genormaliseerd) is not None


def klopt(onderdeel, waarde):
    """Goed als een goed antwoord erin staat EN geen van de fout-maar-plausibele antwoorden."""
    if not waarde:
        return False
    soort, goed, fout = onderdeel["soort"], onderdeel["goed"], onderdeel["fout"]
    if soort == "getal":
        gevonden = getallen(waarde)
        return bool(gevonden & {Decimal(g) for g in goed}) and not gevonden & {Decimal(f) for f in fout}
    if soort == "tijd":
        gevonden = tijden(waarde)
        return bool(gevonden & set().union(*map(tijden, goed))) and not gevonden & set().union(*map(tijden, fout))
    if soort == "datum":
        gevonden = datums(waarde)
        return bool(gevonden & set().union(*map(datums, goed))) and not gevonden & set().union(*map(datums, fout))
    if soort == "code":
        a = _alnum(waarde)
        return any(_alnum(g) in a for g in goed) and not any(_alnum(f) in a for f in fout)
    if soort == "tekst":
        n = taal.normaliseer(waarde)
        return any(_bevat_term(n, g) for g in goed) and not any(_bevat_term(n, f) for f in fout)
    raise ValueError(f"onbekende soort deelvraag: {soort}")


def beoordeel(item, tekst):
    waarden = lees_waarden(tekst, [o["label"] for o in item["onderdelen"]])
    onderdelen = [{"label": o["label"], "verwacht": o["orakel"], "gegeven": waarden.get(o["label"]),
                   "goed": klopt(o, waarden.get(o["label"]))} for o in item["onderdelen"]]
    k = sum(x["goed"] for x in onderdelen)
    return {"score": round(k / len(onderdelen), 3), "goed": k, "n": len(onderdelen),
            "zonder_vorm": not waarden, "onderdelen": onderdelen}


def antwoordtekst(item, anders=None):
    """Antwoord in de gevraagde vorm; anders = {label: tekst} om deelantwoorden te vervangen."""
    anders = anders or {}
    return "\n".join(f"{o['label']}: {anders.get(o['label'], o['orakel'])}" for o in item["onderdelen"])


# ---------------------------------------------------------------- de suite


def run(ctx):
    max_tokens = int(ctx.optie("max_tokens", STANDAARD_MAX_TOKENS))
    max_zijde = ctx.optie("max_beeldzijde")
    max_zijde = int(max_zijde) if max_zijde not in (None, "", 0, "0", "origineel") else None
    detail = ctx.optie("beeld_detail")
    basis = {"temperature": 0, "max_tokens": max_tokens}
    instellingen = dict(basis, max_beeldzijde=max_zijde or "origineel", antwoordvorm="LABEL: antwoord")
    if detail:
        instellingen["beeld_detail"] = detail
    opmerkingen = []
    try:
        beelden = kies(laad_vragen(), ctx)
    except (OSError, ValueError, KeyError) as e:
        return rapport.resultaat(NAAM, ctx.arm, versie=VERSIE, samenvatting={"gemiddelde_score": None}, items=[],
                                 instellingen=instellingen, extra={"opmerkingen": [f"vragen.json niet leesbaar: {e}"]})

    klaar, beeldfouten = {}, []
    for b in beelden:
        try:
            with open(os.path.join(BEELDMAP, b["bestand"]), "rb") as fh:
                png = fh.read()
            info = png_info(png)
            verzonden = {"bestand": b["bestand"], "breedte": info["breedte"], "hoogte": info["hoogte"]}
            if max_zijde:
                try:
                    png, verkleind = verklein_png(png, max_zijde)
                    if verkleind:
                        nieuw = png_info(png)
                        verzonden.update(verzonden_breedte=nieuw["breedte"], verzonden_hoogte=nieuw["hoogte"])
                except ValueError as e:
                    opmerkingen.append(f"{b['bestand']} niet verkleind ({e}); origineel verstuurd.")
            klaar[b["id"]] = (data_url(png), verzonden)
        except (OSError, ValueError, KeyError) as e:
            beeldfouten.append({"id": b.get("id"), "fout": f"{type(e).__name__}: {e}"})
    if beeldfouten:
        opmerkingen.append(f"{len(beeldfouten)} beeld(en) ontbreken of zijn onleesbaar en zijn overgeslagen: "
                           + ", ".join(str(f["id"]) for f in beeldfouten))

    def vraag(taak):
        b, r = taak
        url, verzonden = klaar[b["id"]]
        deel = {"type": "image_url", "image_url": {"url": url}}
        if detail:
            deel["image_url"]["detail"] = detail
        item = {"id": b["id"], "soort": b["soort"], "run": r + 1, "beeld": verzonden}
        try:
            a = ctx.chat([{"role": "user", "content": [{"type": "text", "text": prompt(b)}, deel]}], **basis)
        except Exception as e:  # noqa: BLE001 - een crash van één verzoek mag de suite niet stoppen
            item.update(meetfout="verbinding", fout=f"{type(e).__name__}: {e}"[:200], score=None, goed=0,
                        n=len(b["onderdelen"]), zonder_vorm=False, onderdelen=[])
            return item
        mf = meetfout.meetfout(a)
        item.update(meetfout=mf, latency_s=a.latency_s, denk_in_content=a.denk_in_content,
                    content=(a.content or "")[:600])
        if mf:
            item.update(score=None, goed=0, n=len(b["onderdelen"]), zonder_vorm=False, onderdelen=[])
            if a.fout:
                item["fout"] = a.fout[:200]
        else:
            item.update(beoordeel(b, a.content))
        return item

    taken = [(b, r) for b in beelden if b["id"] in klaar for r in range(max(1, ctx.runs))]
    ctx.log(f"{len(taken)} verzoeken ({len(klaar)} beelden x {max(1, ctx.runs)} run(s))")
    items = ctx.parallel(vraag, taken)

    gescoord = [i for i in items if i["meetfout"] is None]
    volledig = sum(1 for i in gescoord if i["goed"] == i["n"])
    samenvatting = {
        "gemiddelde_score": stats.gemiddelde([i["score"] for i in gescoord]),
        "beelden_volledig_goed": stats.deel(volledig, len(gescoord)),
        "deelvragen_goed": stats.deel(sum(i["goed"] for i in gescoord), sum(i["n"] for i in gescoord)),
        "zonder_antwoordvorm": stats.deel(sum(1 for i in gescoord if i["zonder_vorm"]), len(gescoord)),
        "verzadigd": "ja" if gescoord and volledig == len(gescoord) else "nee",
    }
    if ctx.runs > 1:
        per_beeld = {}
        for i in gescoord:
            per_beeld.setdefault(i["id"], []).append(i["score"])
        herhaald = [s for s in per_beeld.values() if len(s) > 1]
        samenvatting["gelijk_over_runs"] = stats.deel(sum(1 for s in herhaald if len(set(s)) == 1), len(herhaald))
    for soort in dict.fromkeys(b["soort"] for b in beelden):
        gem = stats.gemiddelde([i["score"] for i in gescoord if i["soort"] == soort])
        samenvatting[f"soort: {soort}"] = gem if gem is not None else "geen meting"

    mf = meetfout.tel(i["meetfout"] for i in items)
    if samenvatting["verzadigd"] == "ja":
        opmerkingen.insert(0, "VERZADIGD: deze arm heeft alle beelden volledig goed. Dan is de toets te makkelijk "
                              "om verschil tussen modellen te zien; voeg moeilijkere beelden toe.")
    if samenvatting["zonder_antwoordvorm"]["k"]:
        opmerkingen.append(f"{samenvatting['zonder_antwoordvorm']['k']} antwoord(en) zonder de gevraagde vorm "
                           "(LABEL: antwoord); die scoren 0. Kijk in de items of het model het wel wist.")
    if items and mf.get("http", 0) == len(items):
        opmerkingen.append("Alle verzoeken gaven een HTTP-fout. Accepteert het endpoint wel beelden (image_url)? "
                           "Is de afbeelding te groot? Probeer --optie max_beeldzijde=768.")
    elif mf["totaal"]:
        opmerkingen.append(f"{mf['totaal']} meetfout(en): die tellen niet mee in de score. Bij 'afgekapt' of "
                           "'denken_zonder_antwoord': verhoog --optie max_tokens=...")
    return rapport.resultaat(NAAM, ctx.arm, versie=VERSIE, samenvatting=samenvatting, meetfouten=mf,
                             instellingen=instellingen, items=items,
                             extra={"opmerkingen": opmerkingen, "beeldfouten": beeldfouten})


# ---------------------------------------------------------------- schijnserver

_PER_PROMPT = {}


def _item_bij(tekst):
    if not _PER_PROMPT:
        _PER_PROMPT.update({prompt(b): b for b in laad_vragen()})
    return _PER_PROMPT.get(tekst.strip())


def _verzoek(body):
    """(tekst, beeldbytes of None) uit het laatste gebruikersbericht."""
    for m in reversed(body.get("messages") or []):
        if m.get("role") != "user":
            continue
        c = m.get("content")
        if isinstance(c, str):
            return c, None
        tekst, beeld = "", None
        for p in c or []:
            if p.get("type") == "text":
                tekst += p.get("text", "")
            elif p.get("type") == "image_url":
                url = (p.get("image_url") or {}).get("url", "")
                if url.startswith("data:image/png;base64,"):
                    try:
                        beeld = base64.b64decode(url.split(",", 1)[1], validate=True)
                    except ValueError:
                        beeld = None
        return tekst, beeld
    return "", None


def _beeld_klopt(item, beeld):
    """Het nepmodel 'ziet' alleen iets als het juiste beeld (eventueel verkleind) meekomt."""
    if not beeld:
        return False
    if item.get("sha256") and hashlib.sha256(beeld).hexdigest() == item["sha256"]:
        return True
    try:
        info = png_info(beeld)
    except ValueError:
        return False
    b, h = info["breedte"], info["hoogte"]
    return (b <= item["breedte"] and h <= item["hoogte"] and (b, h) != (item["breedte"], item["hoogte"])
            and abs(b / h - item["breedte"] / item["hoogte"]) < 0.02)


def _responder(afwijkingen, standaard=None):
    def responder(body):
        tekst, beeld = _verzoek(body)
        item = _item_bij(tekst)
        if item is None:
            return {"content": "Onbekende vraag."}
        if not _beeld_klopt(item, beeld):
            return {"content": "Ik zie geen (leesbare) afbeelding bij de vraag."}
        a = afwijkingen.get(item["id"], standaard)
        if callable(a):
            return a(item)
        return {"content": antwoordtekst(item, a), "reasoning": "Ik lees de gevraagde gegevens af in het beeld."}
    return responder


orakel = _responder({})


def _gok(item):
    return {"content": antwoordtekst(item, {o["label"]: f"{o['orakel']} of {o['fout'][0]}" for o in item["onderdelen"]})}


def _misgelezen(item):
    return {"content": antwoordtekst(item, {o["label"]: o["fout"][0] for o in item["onderdelen"]})}


# Per beeld een typische fout; de zelftest controleert dat elke fout gevangen wordt.
FOUTEN = {
    "staaf_meldingen": ("deels misgelezen: 1 van 3 goed",
                        {"HOOGSTE": "Kanaalzone", "KANAALZONE": "415"}),
    "lijn_bibliotheek": ("goed antwoord alleen in een gelekte denkstap",
                         lambda it: {"content": "<think>" + antwoordtekst(it) + "</think>"
                                     + antwoordtekst(it, {"DALING_JAAR": "2022", "BEZOEKERS_2025": "141"})}),
    "cirkel_afval": ("antwoord zonder de gevraagde vorm",
                     lambda it: {"content": "Het grootste deel is restafval. Papier is 15 procent en glas en "
                                            "plastic samen 19 procent."}),
    "as_woningwaarde": ("valkuil: de as begint niet bij nul", {"MEER_DAN_TWEE_KEER": "ja"}),
    "tabel_aanvragen": ("rekenfout in de kolomsom", {"SOM_K2": "3.623"}),
    "formulier_groene_daken": ("cijfers verwisseld in een nummer", {"AANVRAAGNUMMER": "GD-2027-0481"}),
    "bord_openingstijden": ("afgekapt antwoord (meetfout)",
                            lambda it: {"content": "SLUIT_DONDERDAG: 20:00\nOPEN_", "finish_reason": "length"}),
    "schuin_stempel": ("schuine tekst niet gelezen",
                       {"KENMERK": "onleesbaar", "DATUM_ONTVANGEN": "onbekend", "TEAM": "onbekend"}),
    "contrast_milieustraat": ("verzonnen inhoud bij vage tekst",
                              {"EERSTE_DAG": "1 november", "LAATSTE_DAG": "5 november", "RESERVERINGSNUMMER": "MS-1234"}),
    "bon_kantine": ("subtotaal aangezien voor het totaal", {"TOTAAL": "€ 11,80"}),
    "stroom_melding": ("leesvolgorde gevolgd in plaats van de pijlen",
                       {"NA_INPLANNEN": "Afsluiten", "LAATSTE_STAP": "Uitvoeren"}),
    "plattegrond_stadskantoor": ("gokken tussen twee kandidaten", _gok),
    "kalender_grofafval": ("leeg antwoord na lang denken (meetfout)",
                           lambda it: {"content": "", "reasoning": "Ik tel de vakjes van de kalender. " * 30}),
    "dicht_verordening": ("HTTP-fout: beeld geweigerd (meetfout)",
                          lambda it: {"status": 400, "fout_tekst": "afbeelding te groot"}),
    "precisie_inwoners": ("bijna gelijke getallen verwisseld",
                          {"OOSTERHAVEN": "12.874", "KANAALZONE": "12.847", "MEESTE": "Oosterhaven"}),
}

foutief = _responder({k: v for k, (_, v) in FOUTEN.items()}, standaard=_misgelezen)


def voorbeeld_responders():
    """Twee verzonnen armen: a is sterk maar trapt in de as-valkuil; b mist meer en kapt één keer af."""
    a = {
        "as_woningwaarde": {"MEER_DAN_TWEE_KEER": "Ja"},
        "contrast_milieustraat": {"RESERVERINGSNUMMER": "MS-7361"},
        "dicht_verordening": {"TARIEF_ARTIKEL_9": "€ 278,50"},
        "bord_openingstijden": lambda it: {"content": "**SLUIT_DONDERDAG:** 20.00 uur\n**OPEN_VRIJDAG:** 9.00 uur\n"
                                                      "**HALVE_DAG:** woensdag"},
    }
    b = {
        "staaf_meldingen": {"KANAALZONE": "415"},
        "lijn_bibliotheek": {"DALING_JAAR": "2022"},
        "as_woningwaarde": {"OUDE_CENTRUM": "30", "POLDERZICHT": "10", "MEER_DAN_TWEE_KEER": "ja"},
        "tabel_aanvragen": {"SOM_K2": "3.623"},
        "formulier_groene_daken": {"BEDRAG": "€ 3.400,00"},
        "schuin_stempel": {"KENMERK": "Z/27/40139", "DATUM_ONTVANGEN": "5 maart 2027"},
        "contrast_milieustraat": lambda it: {"content": "Ik kan de tekst in deze afbeelding niet goed lezen; "
                                                        "het contrast is te laag."},
        "bon_kantine": {"TOTAAL": "€ 11,80"},
        "stroom_melding": {"NA_INPLANNEN": "Afsluiten", "LAATSTE_STAP": "Uitvoeren"},
        "kalender_grofafval": {"WEEKDAG": "woensdag"},
        "dicht_verordening": lambda it: {"content": "", "reasoning": "Ik zoek artikel 9 op de pagina. " * 200,
                                         "finish_reason": "length"},
        "precisie_inwoners": {"OOSTERHAVEN": "12.874", "KANAALZONE": "12.847", "MEESTE": "Oosterhaven"},
    }
    return [("voorbeeldmodel-a", _responder(a)), ("voorbeeldmodel-b", _responder(b))]


VOORBEELD_OPTIES = {"items": "alle"}

# ---------------------------------------------------------------- zelftest


def _controleer_bestanden(t, beelden):
    ids = [b["id"] for b in beelden]
    t.check("vragen.json: minstens 15 beelden met unieke id's", len(beelden) >= 15 and len(set(ids)) == len(ids),
            f"{len(beelden)} beelden")
    vorm_ok, details = True, []
    for b in beelden:
        labels = [o["label"] for o in b["onderdelen"]]
        if (not b["onderdelen"] or len(set(labels)) != len(labels)
                or any(o["soort"] not in SOORTEN_ONDERDEEL or not o["goed"] or not o["fout"] for o in b["onderdelen"])
                or not all(re.fullmatch(r"[A-Z][A-Z0-9_]*", lab) for lab in labels)):
            vorm_ok = False
            details.append(b["id"])
    t.check("vragen.json: elke deelvraag heeft label, bekende soort, goede en foute antwoorden", vorm_ok, details)
    fouten = []
    for b in beelden:
        pad = os.path.join(BEELDMAP, b["bestand"])
        try:
            with open(pad, "rb") as fh:
                data = fh.read()
            info = png_info(data)
        except (OSError, ValueError) as e:
            fouten.append(f"{b['bestand']}: {e}")
            continue
        if (info["breedte"], info["hoogte"]) != (b["breedte"], b["hoogte"]):
            fouten.append(f"{b['bestand']}: afmetingen {info['breedte']}x{info['hoogte']} wijken af van vragen.json")
        if max(info["breedte"], info["hoogte"]) > MAX_ZIJDE:
            fouten.append(f"{b['bestand']}: groter dan {MAX_ZIJDE} px")
        vreemd = [c for c in info["chunks"] if c not in BEELDCHUNKS]
        if vreemd:
            fouten.append(f"{b['bestand']}: metadata-chunks {vreemd}")
        if b.get("sha256") and hashlib.sha256(data).hexdigest() != b["sha256"]:
            fouten.append(f"{b['bestand']}: sha256 klopt niet met vragen.json (beelden opnieuw gemaakt?)")
    t.check("elke PNG bestaat, is geldig (handtekening, IHDR, CRC), max 1280 px, zonder tekst-chunks", not fouten,
            fouten[:4])


def _controleer_toets(t, beelden):
    """Orakel-zelftest van de TOETS zelf, zonder server."""
    orakel_scores = [beoordeel(b, antwoordtekst(b))["score"] for b in beelden]
    gem = sum(orakel_scores) / len(orakel_scores)
    t.check("toets: perfecte antwoorden halen >= 0,98", gem >= 0.98, f"gemiddeld {gem:.3f}")
    fout_scores, gok_nul, hoog = [], True, []
    for b in beelden:
        for fa in b.get("foute_antwoorden", []):
            s = beoordeel(b, antwoordtekst(b, fa["antwoord"]))["score"]
            fout_scores.append(s)
            if s >= 1:
                hoog.append(f"{b['id']}/{fa['soort']}")
            if fa["soort"].startswith("gokken") and s != 0:
                gok_nul = False
    gem_fout = sum(fout_scores) / max(1, len(fout_scores))
    t.check("toets: foute-maar-plausibele antwoorden scoren samen <= 0,5", fout_scores and gem_fout <= 0.5,
            f"gemiddeld {gem_fout:.3f} over {len(fout_scores)}")
    t.check("toets: geen enkel fout antwoord haalt de volle score", not hoog, hoog[:4])
    t.check("toets: gokken tussen twee kandidaten scoort 0", gok_nul)
    los_fout, var_fout = [], []
    for b in beelden:
        for o in b["onderdelen"]:
            los_fout += [f"{o['label']}={f}" for f in o["fout"] if klopt(o, f)]
            var_fout += [f"{o['label']}={v}" for v in o["goed"] + o["varianten"] + [o["orakel"]] if not klopt(o, v)]
    t.check("toets: elk fout-maar-plausibel deelantwoord wordt afgewezen", not los_fout, los_fout[:5])
    t.check("toets: elke schrijfwijze van het goede antwoord telt goed (getal, bedrag, tijd, datum, code)",
            not var_fout, var_fout[:5])
    vormen = {
        "vet en nummering": "1. **HOOGSTE:** Oosterhaven\n2. **KANAALZONE:** 451\n3. **LAAGSTE:** Bloemenbuurt",
        "tabel": "| label | antwoord |\n|---|---|\n| HOOGSTE | Oosterhaven |\n| KANAALZONE | 451 |\n| LAAGSTE | Bloemenbuurt |",
        "kleine letters en spaties": "hoogste: Oosterhaven\nKanaalzone = 451 meldingen\nLaagste - Bloemenbuurt",
        "antwoord op volgende regel": "HOOGSTE:\nOosterhaven\nKANAALZONE:\n451\nLAAGSTE:\nBloemenbuurt",
        "eerst sjabloon, dan antwoord": ("HOOGSTE: <vraag 1: naam van de wijk>\nHOOGSTE: Oosterhaven\n"
                                         "KANAALZONE: 451\nLAAGSTE: Bloemenbuurt"),
    }
    staaf = next((b for b in beelden if b["id"] == "staaf_meldingen"), None)
    if staaf:
        mis = [n for n, tekst in vormen.items() if beoordeel(staaf, tekst)["score"] != 1]
        t.check("antwoordvorm: opmaakvarianten worden goed gelezen", not mis, mis)


def zelftest():
    t = Toets()
    mod = sys.modules[__name__]
    try:
        beelden = laad_vragen()
    except (OSError, ValueError, KeyError) as e:
        t.check("vragen.json leesbaar", False, e)
        return t
    _controleer_bestanden(t, beelden)
    _controleer_toets(t, beelden)

    r = draai_tegen(mod, orakel, opties={"items": "alle"})
    s = r["samenvatting"]
    t.check("orakel via schijnserver: gemiddelde score >= 0,98 en alles volledig goed",
            (s["gemiddelde_score"] or 0) >= 0.98 and s["beelden_volledig_goed"] == {"k": len(beelden), "n": len(beelden)},
            s["beelden_volledig_goed"])
    t.check("orakel: geen meetfouten", r["meetfouten"]["totaal"] == 0, r["meetfouten"])
    t.check("orakel: elk beeld kwam aan als content-deel (image_url, base64-PNG)",
            all(i["score"] == 1 for i in r["items"]), [i["id"] for i in r["items"] if i["score"] != 1][:4])
    t.check("orakel: waarschuwing 'verzadigd' als een arm alles goed heeft",
            s["verzadigd"] == "ja" and any("VERZADIGD" in o for o in r.get("opmerkingen", [])))

    f = draai_tegen(mod, foutief, opties={"items": "alle"})
    per = {i["id"]: i for i in f["items"]}

    def deel(id_, label):
        return next((o["goed"] for o in per[id_].get("onderdelen", []) if o["label"] == label), None)
    t.check("fout: deelscore (1 van 3 goed geeft 0,333)", per["staaf_meldingen"]["score"] == 0.333,
            per["staaf_meldingen"]["score"])
    t.check("fout: antwoord in gelekte denkstap telt niet", per["lijn_bibliotheek"]["score"] == 0
            and per["lijn_bibliotheek"]["denk_in_content"])
    t.check("fout: antwoord zonder vorm gevangen en apart geteld", per["cirkel_afval"]["zonder_vorm"]
            and per["cirkel_afval"]["score"] == 0 and f["samenvatting"]["zonder_antwoordvorm"]["k"] == 1)
    t.check("fout: valkuil as-niet-bij-nul gevangen", deel("as_woningwaarde", "MEER_DAN_TWEE_KEER") is False
            and per["as_woningwaarde"]["score"] == 0.667)
    t.check("fout: rekenfout in kolomsom gevangen", deel("tabel_aanvragen", "SOM_K2") is False)
    t.check("fout: verwisselde cijfers in nummer gevangen", deel("formulier_groene_daken", "AANVRAAGNUMMER") is False
            and per["formulier_groene_daken"]["score"] == 0.75)
    t.check("fout: niet gelezen schuine tekst gevangen", per["schuin_stempel"]["score"] == 0)
    t.check("fout: verzonnen inhoud bij laag contrast gevangen", per["contrast_milieustraat"]["score"] == 0)
    t.check("fout: subtotaal als totaal gevangen", deel("bon_kantine", "TOTAAL") is False)
    t.check("fout: leesvolgorde i.p.v. pijlen gevangen", deel("stroom_melding", "NA_INPLANNEN") is False)
    t.check("fout: gokken tussen twee kandidaten scoort 0", per["plattegrond_stadskantoor"]["score"] == 0)
    t.check("fout: verwisselde bijna-gelijke getallen gevangen", per["precisie_inwoners"]["score"] == 0)
    t.check("fout: afgekapt = meetfout, geen score", per["bord_openingstijden"]["meetfout"] == "afgekapt"
            and per["bord_openingstijden"]["score"] is None)
    t.check("fout: leeg na denken = meetfout", per["kalender_grofafval"]["meetfout"] == "denken_zonder_antwoord")
    t.check("fout: geweigerd beeld (HTTP 400) = meetfout", per["dicht_verordening"]["meetfout"] == "http")
    t.check("fout: meetfouten apart geteld, niet in de score", f["meetfouten"]["totaal"] == 3
            and f["samenvatting"]["beelden_volledig_goed"]["n"] == len(beelden) - 3, f["meetfouten"])
    t.check("fout: geen 'verzadigd' als er fouten zijn", f["samenvatting"]["verzadigd"] == "nee")

    snel = draai_tegen(mod, orakel)
    n_snel = len({i["id"] for i in snel["items"]})
    t.check("snel: kleine variant met minder beelden", 0 < n_snel < len(beelden), f"{n_snel} beelden")

    klein = min(beelden, key=lambda b: b["breedte"] * b["hoogte"])
    with open(os.path.join(BEELDMAP, klein["bestand"]), "rb") as fh:
        origineel = fh.read()
    verkleind, gedaan = verklein_png(origineel, 300)
    info = png_info(verkleind)
    _, _, _, rijen = decodeer_png(verkleind)
    t.check("verkleinen zonder Pillow: geldige PNG, langste zijde 300, verhouding behouden",
            gedaan and max(info["breedte"], info["hoogte"]) == 300 and len(rijen) == info["hoogte"]
            and abs(info["breedte"] / info["hoogte"] - klein["breedte"] / klein["hoogte"]) < 0.02, info)
    ontvangen = []

    def opnemer(body):
        _, beeld = _verzoek(body)
        ontvangen.append(png_info(beeld) if beeld else None)
        return orakel(body)
    twee = ",".join(b["id"] for b in sorted(beelden, key=lambda b: b["breedte"] * b["hoogte"])[:2])
    v = draai_tegen(mod, opnemer, opties={"items": twee, "max_beeldzijde": 320})
    t.check("optie max_beeldzijde: verstuurde beelden zijn verkleind en het orakel scoort nog alles",
            ontvangen and all(o and max(o["breedte"], o["hoogte"]) <= 320 for o in ontvangen)
            and v["samenvatting"]["gemiddelde_score"] == 1 and v["instellingen"]["max_beeldzijde"] == 320,
            [(o["breedte"], o["hoogte"]) for o in ontvangen if o])
    return t
