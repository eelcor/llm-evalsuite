#!/usr/bin/env python3
"""Maakt de testbeelden van suite 09_beeld opnieuw, plus beelden/vragen.json.

Gebruik:  python3 suites/09_beeld/maak_beelden.py

Alleen dit script gebruikt Pillow; de suite zelf draait met de standaardbibliotheek. De PNG's
worden in de repository meegeleverd, zodat iedereen dezelfde pixels toetst, ongeacht welke
lettertypen op een machine staan. Draai dit script alleen als je beelden of vragen wijzigt, en
verhoog dan VERSIE in suite.py: uitslagen van verschillende versies zijn niet vergelijkbaar.

Alle inhoud is verzonnen (gemeente Voorbeeldstad). Er staan geen echte personen, adressen,
documenten of foto's in. De PNG's krijgen geen metadata mee: alleen de chunks IHDR, PLTE, tRNS,
IDAT en IEND blijven over (geen tekst-chunks, geen tijdstempel, geen paden).
"""
import calendar
import datetime
import functools
import hashlib
import io
import json
import math
import os
import random
import struct

from PIL import Image, ImageDraw, ImageFont

SEED = 20270914
HIER = os.path.dirname(os.path.abspath(__file__))
UITMAP = os.path.join(HIER, "beelden")

ZWART = (26, 32, 44)
GRIJS = (90, 98, 110)
LICHTGRIJS = (215, 219, 224)
BLAUW = (43, 108, 176)
DONKERBLAUW = (26, 54, 93)
ROOD = (197, 48, 48)
GROEN = (47, 133, 90)
WIT = (255, 255, 255)

MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
           "september", "oktober", "november", "december"]
WEEKDAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
WIJKEN = ["Oude Centrum", "Oosterhaven", "De Weiden", "Kanaalzone", "Bloemenbuurt", "Polderzicht"]

# ---------------------------------------------------------------- lettertypen

LETTERTYPEN = {
    "gewoon": "DejaVuSans.ttf",
    "vet": "DejaVuSans-Bold.ttf",
    "schuin": "DejaVuSans-Oblique.ttf",
    "mono": "DejaVuSansMono.ttf",
    "monovet": "DejaVuSansMono-Bold.ttf",
}
# Eerst de kale naam (Pillow zoekt zelf in de lettertypemappen), dan gangbare systeemmappen.
MAPPEN = ["", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/usr/share/fonts/TTF",
          "/usr/local/share/fonts", "/Library/Fonts", "C:/Windows/Fonts"]
GEBRUIKT = set()


@functools.lru_cache(maxsize=None)
def lettertype(grootte, soort="gewoon"):
    naam = LETTERTYPEN[soort]
    for m in MAPPEN:
        try:
            f = ImageFont.truetype(os.path.join(m, naam) if m else naam, grootte)
            GEBRUIKT.add(naam.rsplit(".", 1)[0])
            return f
        except OSError:
            continue
    GEBRUIKT.add("ingebouwd lettertype van Pillow (terugval)")
    return ImageFont.load_default(size=grootte)


# ---------------------------------------------------------------- tekenhulpen

def doek(b, h, kleur=WIT):
    img = Image.new("RGB", (b, h), kleur)
    return img, ImageDraw.Draw(img)


def bronregel(d, b, h, kleur=(120, 126, 136)):
    d.text((b - 12, h - 10), "Bron: gemeente Voorbeeldstad (fictieve gegevens)", font=lettertype(12),
           fill=kleur, anchor="rd")


def nl_getal(v, decimalen=0):
    s = f"{v:,.{decimalen}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def gedraaide_tekst(img, regels, font, kleur, midden, hoek, rand=None, marge=14, regelafstand=1.4):
    """Tekent tekst (eventueel met kader) op een eigen laag, draait die en plakt hem op img."""
    breedte = max(int(font.getlength(r)) for r in regels) + 2 * marge
    stap = int(getattr(font, "size", 16) * regelafstand)
    hoogte = stap * len(regels) + 2 * marge
    laag = Image.new("RGBA", (breedte, hoogte), (0, 0, 0, 0))
    ld = ImageDraw.Draw(laag)
    if rand:
        ld.rounded_rectangle([2, 2, breedte - 3, hoogte - 3], radius=10, outline=rand, width=4)
    for i, r in enumerate(regels):
        ld.text((breedte // 2, marge + i * stap + stap // 2), r, font=font, fill=kleur, anchor="mm")
    gedraaid = laag.rotate(hoek, resample=Image.BICUBIC, expand=True)
    x = int(midden[0] - gedraaid.width / 2)
    y = int(midden[1] - gedraaid.height / 2)
    img.paste(gedraaid, (x, y), gedraaid)


def pijl(d, a, b, kleur=ZWART, breedte=3, punt=12):
    d.line([a, b], fill=kleur, width=breedte)
    (x0, y0), (x1, y1) = a, b
    if x0 == x1:
        r = 1 if y1 > y0 else -1
        d.polygon([(x1, y1), (x1 - punt * 0.6, y1 - r * punt), (x1 + punt * 0.6, y1 - r * punt)], fill=kleur)
    else:
        r = 1 if x1 > x0 else -1
        d.polygon([(x1, y1), (x1 - r * punt, y1 - punt * 0.6), (x1 - r * punt, y1 + punt * 0.6)], fill=kleur)


def omloop(tekst, font, max_breedte):
    regels, huidig = [], ""
    for w in [x for x in tekst.split(" ") if x]:
        proef = (huidig + " " + w).strip()
        if font.getlength(proef) <= max_breedte or not huidig:
            huidig = proef
        else:
            regels.append(huidig)
            huidig = w
    if huidig:
        regels.append(huidig)
    return regels


# ---------------------------------------------------------------- vragen

def ond(label, vraag, soort, orakel, goed, fout, invul, varianten=()):
    """Eén deelvraag. goed/fout in canonieke vorm (getal '1240' of '10.62', tijd '20:00',
    datum 'dd-mm', code of tekst). varianten: andere schrijfwijzen die goed moeten tellen."""
    return {"label": label, "vraag": vraag, "soort": soort, "invul": invul, "orakel": orakel,
            "goed": list(goed), "fout": list(fout), "varianten": list(varianten)}


def getal_varianten(waarde, decimalen=0, euro=False):
    v = float(waarde)
    uit = [nl_getal(v, decimalen), f"{v:.{decimalen}f}"]
    if euro:
        uit += [f"€ {nl_getal(v, decimalen)}", f"{nl_getal(v, decimalen)} euro", f"EUR {v:.{decimalen}f}"]
    return uit


def datum_varianten(dag, maand, jaar):
    d = datetime.date(jaar, maand, dag)
    return [f"{dag} {MAANDEN[maand - 1]}", f"{dag} {MAANDEN[maand - 1]} {jaar}", f"{dag:02d}-{maand:02d}-{jaar}",
            f"{jaar}-{maand:02d}-{dag:02d}", f"{WEEKDAGEN[d.weekday()]} {dag} {MAANDEN[maand - 1][:3]}",
            f"{dag}/{maand}/{jaar}"]


def tijd_varianten(t):
    u, m = t.split(":")
    uit = [f"{u}.{m} uur", f"{int(u)}:{m}", f"om {u}.{m}", f"{u}u{m}"]
    if m == "00":
        uit.append(f"{int(u)} uur")
    return uit


def code_varianten(c):
    return [c.lower(), c.replace("-", " ").replace("/", " "), f"nummer {c}"]


# ---------------------------------------------------------------- de beelden

def staafdiagram_assen(img, d, b, h, titel, aslabel, namen, waarden, ymin, ymax, stap, kleur,
                       waarden_tonen=True, substap=None):
    d.text((b // 2, 38), titel, font=lettertype(25, "vet"), fill=ZWART, anchor="mm")
    links, rechts, boven, onder = 110, b - 40, 90, h - 95

    def y_van(v):
        return onder - (v - ymin) / (ymax - ymin) * (onder - boven)

    if substap:
        for v in range(ymin, ymax + 1, substap):
            d.line([(links, y_van(v)), (rechts, y_van(v))], fill=(238, 240, 243))
    for v in range(ymin, ymax + 1, stap):
        y = y_van(v)
        d.line([(links, y), (rechts, y)], fill=LICHTGRIJS, width=1)
        d.text((links - 10, y), nl_getal(v), font=lettertype(15), fill=GRIJS, anchor="rm")
    vak = (rechts - links) / len(namen)
    for i, (n, v) in enumerate(zip(namen, waarden)):
        x0, x1 = links + i * vak + vak * 0.2, links + (i + 1) * vak - vak * 0.2
        d.rectangle([x0, y_van(v), x1, onder], fill=kleur)
        if waarden_tonen:
            d.text(((x0 + x1) / 2, y_van(v) - 7), nl_getal(v), font=lettertype(17, "vet"), fill=ZWART, anchor="md")
        d.text(((x0 + x1) / 2, onder + 12), n, font=lettertype(15), fill=ZWART, anchor="ma")
    d.line([(links, boven - 10), (links, onder)], fill=ZWART, width=2)
    d.line([(links, onder), (rechts, onder)], fill=ZWART, width=2)
    gedraaide_tekst(img, [aslabel], lettertype(15), GRIJS, (34, (boven + onder) // 2), 90, marge=2)
    bronregel(d, b, h)


def beeld_staaf():
    b, h = 960, 600
    img, d = doek(b, h)
    waarden = [312, 487, 268, 451, 199, 334]
    staafdiagram_assen(img, d, b, h, "Meldingen openbare ruimte per wijk, 2027", "aantal meldingen",
                       WIJKEN, waarden, 0, 500, 100, BLAUW, substap=50)
    anders = lambda goed: [w for w in WIJKEN if w != goed]  # noqa: E731
    return img, {
        "id": "staaf_meldingen", "soort": "staafdiagram", "snel": True,
        "inleiding": "Bekijk het staafdiagram.",
        "onderdelen": [
            ond("HOOGSTE", "Welke wijk had de meeste meldingen?", "tekst", "Oosterhaven",
                ["Oosterhaven"], anders("Oosterhaven"), "naam van de wijk"),
            ond("KANAALZONE", "Hoeveel meldingen had Kanaalzone?", "getal", "451",
                ["451"], ["487", "415", "334", "541"], "getal", getal_varianten(451) + ["451 meldingen"]),
            ond("LAAGSTE", "Welke wijk had de minste meldingen?", "tekst", "Bloemenbuurt",
                ["Bloemenbuurt"], anders("Bloemenbuurt"), "naam van de wijk"),
        ]}


def beeld_lijn():
    b, h = 960, 600
    img, d = doek(b, h)
    jaren = list(range(2019, 2028))
    waarden = [118, 124, 133, 139, 121, 128, 136, 141, 147]
    d.text((b // 2, 38), "Bezoekers bibliotheek Voorbeeldstad (x 1.000)", font=lettertype(25, "vet"),
           fill=ZWART, anchor="mm")
    links, rechts, boven, onder = 100, b - 50, 90, h - 90
    ymin, ymax = 100, 160

    def y_van(v):
        return onder - (v - ymin) / (ymax - ymin) * (onder - boven)

    for v in range(ymin, ymax + 1, 10):
        d.line([(links, y_van(v)), (rechts, y_van(v))], fill=LICHTGRIJS)
        d.text((links - 10, y_van(v)), str(v), font=lettertype(15), fill=GRIJS, anchor="rm")
    stap = (rechts - links - 40) / (len(jaren) - 1)
    punten = [(links + 20 + i * stap, y_van(v)) for i, v in enumerate(waarden)]
    d.line(punten, fill=GROEN, width=4, joint="curve")
    for i, ((x, y), jaar, v) in enumerate(zip(punten, jaren, waarden)):
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=GROEN, outline=WIT, width=2)
        dal = 0 < i < len(waarden) - 1 and v < waarden[i - 1] and v < waarden[i + 1]
        if dal:
            d.text((x, y + 14), str(v), font=lettertype(15, "vet"), fill=ZWART, anchor="ma")
        else:
            d.text((x, y - 14), str(v), font=lettertype(15, "vet"), fill=ZWART, anchor="md")
        d.text((x, onder + 12), str(jaar), font=lettertype(15), fill=ZWART, anchor="ma")
    d.line([(links, boven - 10), (links, onder)], fill=ZWART, width=2)
    d.line([(links, onder), (rechts, onder)], fill=ZWART, width=2)
    gedraaide_tekst(img, ["bezoekers (x 1.000)"], lettertype(15), GRIJS, (30, (boven + onder) // 2), 90, marge=2)
    bronregel(d, b, h)
    return img, {
        "id": "lijn_bibliotheek", "soort": "lijngrafiek",
        "inleiding": "Bekijk de lijngrafiek.",
        "onderdelen": [
            ond("DALING_JAAR", "In welk jaar was het aantal bezoekers lager dan in het jaar ervoor? Noem alleen dat jaar.",
                "getal", "2023", ["2023"], ["2022", "2024", "2020"], "jaartal"),
            ond("BEZOEKERS_2025", "Hoeveel bezoekers (x 1.000) had de bibliotheek in 2025?", "getal", "136",
                ["136", "136000"], ["141", "128", "163", "147"], "getal", ["136", "136.000", "136 duizend"]),
        ]}


def beeld_cirkel():
    b, h = 900, 600
    img, d = doek(b, h)
    delen = [("Restafval", 36, (74, 85, 104)), ("GFT", 26, (56, 161, 105)), ("Papier", 15, (49, 130, 206)),
             ("Glas", 11, (214, 158, 46)), ("Plastic", 8, (221, 107, 32)), ("Textiel", 4, (128, 90, 213))]
    d.text((b // 2, 38), "Huishoudelijk afval Voorbeeldstad 2027, naar soort", font=lettertype(24, "vet"),
           fill=ZWART, anchor="mm")
    cx, cy, r = 320, 330, 210
    hoek = -90.0
    for naam, pct, kleur in delen:
        eind = hoek + pct * 3.6
        d.pieslice([cx - r, cy - r, cx + r, cy + r], hoek, eind, fill=kleur, outline=WIT, width=3)
        mid = math.radians((hoek + eind) / 2)
        if pct >= 8:
            x, y = cx + 0.66 * r * math.cos(mid), cy + 0.66 * r * math.sin(mid)
            d.text((x, y), f"{pct}%", font=lettertype(20, "vet"), fill=WIT, anchor="mm")
        else:
            x0, y0 = cx + 0.95 * r * math.cos(mid), cy + 0.95 * r * math.sin(mid)
            x1, y1 = cx + 1.14 * r * math.cos(mid), cy + 1.14 * r * math.sin(mid)
            d.line([(x0, y0), (x1, y1)], fill=GRIJS, width=2)
            d.text((x1 - 4, y1), f"{pct}%", font=lettertype(18, "vet"), fill=ZWART, anchor="rm")
        hoek = eind
    lx, ly = 610, 190
    for i, (naam, _, kleur) in enumerate(delen):
        y = ly + i * 42
        d.rectangle([lx, y, lx + 26, y + 26], fill=kleur)
        d.text((lx + 40, y + 13), naam, font=lettertype(19), fill=ZWART, anchor="lm")
    bronregel(d, b, h)
    soorten = [n for n, _, _ in delen]
    return img, {
        "id": "cirkel_afval", "soort": "cirkeldiagram",
        "inleiding": "Bekijk het cirkeldiagram. De kleuren staan in de legenda.",
        "onderdelen": [
            ond("GROOTSTE", "Welke afvalsoort heeft het grootste aandeel?", "tekst", "Restafval",
                ["Restafval"], [s for s in soorten if s != "Restafval"], "afvalsoort"),
            ond("PAPIER", "Hoeveel procent is papier?", "getal", "15%", ["15"], ["26", "11", "8", "51"],
                "percentage", ["15", "15 procent", "15 %"]),
            ond("GLAS_EN_PLASTIC", "Hoeveel procent zijn glas en plastic samen?", "getal", "19%", ["19"],
                ["11", "8", "18", "17"], "percentage", ["19", "19 procent"]),
        ]}


def beeld_as_niet_nul():
    b, h = 820, 600
    img, d = doek(b, h)
    namen = ["Oude Centrum", "Oosterhaven", "De Weiden", "Polderzicht"]
    waarden = [410, 405, 400, 390]
    staafdiagram_assen(img, d, b, h, "Gemiddelde woningwaarde per wijk (x € 1.000)", "x € 1.000",
                       namen, waarden, 380, 420, 10, (151, 90, 160), waarden_tonen=False, substap=5)
    return img, {
        "id": "as_woningwaarde", "soort": "as niet bij nul", "snel": True,
        "inleiding": "Bekijk het staafdiagram. Lees de waarden af op de verticale as.",
        "onderdelen": [
            ond("OUDE_CENTRUM", "Wat is de gemiddelde woningwaarde (x € 1.000) in Oude Centrum?", "getal", "410",
                ["410", "410000"], ["30", "41", "400", "420", "30000"], "getal", ["410", "€ 410.000", "410 duizend euro"]),
            ond("POLDERZICHT", "Wat is de gemiddelde woningwaarde (x € 1.000) in Polderzicht?", "getal", "390",
                ["390", "390000"], ["10", "39", "380", "400", "10000"], "getal", ["390", "€ 390.000"]),
            ond("MEER_DAN_TWEE_KEER", "Is de gemiddelde woningwaarde in Oude Centrum meer dan twee keer zo hoog als "
                "in Polderzicht? Antwoord ja of nee.", "tekst", "nee", ["nee", "no"], ["ja", "yes"], "ja of nee",
                ["Nee", "nee, ongeveer 5 procent hoger"]),
        ]}


def beeld_tabel():
    b, h = 900, 430
    img, d = doek(b, h)
    d.text((b // 2, 36), "Aanvragen per product en kwartaal, 2027", font=lettertype(24, "vet"), fill=ZWART, anchor="mm")
    rijen = [("Paspoort/ID-kaart", [1284, 1512, 1693, 1107]), ("Rijbewijs", [642, 701, 688, 590]),
             ("Uittreksel BRP", [315, 298, 342, 287]), ("Verhuizing", [876, 934, 1021, 812]),
             ("Parkeervergunning", [203, 187, 176, 451])]
    kolommen = [("Product", 290), ("K1", 125), ("K2", 125), ("K3", 125), ("K4", 125)]
    x0, y0, rh = 55, 78, 50
    x = x0
    d.rectangle([x0, y0, x0 + sum(w for _, w in kolommen), y0 + rh], fill=(44, 82, 130))
    for naam, w in kolommen:
        if naam == "Product":
            d.text((x + 14, y0 + rh / 2), naam, font=lettertype(18, "vet"), fill=WIT, anchor="lm")
        else:
            d.text((x + w - 16, y0 + rh / 2), naam, font=lettertype(18, "vet"), fill=WIT, anchor="rm")
        x += w
    for i, (product, getallen) in enumerate(rijen):
        y = y0 + rh * (i + 1)
        d.rectangle([x0, y, x0 + sum(w for _, w in kolommen), y + rh], fill=(244, 247, 250) if i % 2 else WIT)
        d.text((x0 + 14, y + rh / 2), product, font=lettertype(18), fill=ZWART, anchor="lm")
        x = x0 + kolommen[0][1]
        for (_, w), g in zip(kolommen[1:], getallen):
            d.text((x + w - 16, y + rh / 2), nl_getal(g), font=lettertype(18), fill=ZWART, anchor="rm")
            x += w
        d.line([(x0, y + rh), (x0 + sum(w for _, w in kolommen), y + rh)], fill=LICHTGRIJS)
    d.rectangle([x0, y0, x0 + sum(w for _, w in kolommen), y0 + rh * (len(rijen) + 1)], outline=(160, 168, 180))
    bronregel(d, b, h)
    som = [sum(r[1][k] for r in rijen) for k in range(4)]
    assert som[1] == 3632, som
    kw_fout = ["K1", "K2", "K3", "Q1", "Q2", "Q3", "kwartaal 1", "kwartaal 2", "kwartaal 3", "eerste kwartaal",
               "tweede kwartaal", "derde kwartaal", "1e kwartaal", "2e kwartaal", "3e kwartaal"]
    return img, {
        "id": "tabel_aanvragen", "soort": "tabel", "snel": True,
        "inleiding": "Bekijk de tabel.",
        "onderdelen": [
            ond("VERHUIZING_K3", "Hoeveel aanvragen voor Verhuizing waren er in kwartaal K3?", "getal", "1.021",
                ["1021"], ["934", "1201", "342", "1693", "812"], "getal", getal_varianten(1021)),
            ond("SOM_K2", "Wat is de som van alle aanvragen in kolom K2?", "getal", "3.632",
                ["3632"], [str(som[0]), str(som[2]), str(som[3]), "3623", "3362"], "getal", getal_varianten(3632)),
            ond("PARKEREN_MEESTE", "In welk kwartaal had Parkeervergunning de meeste aanvragen?", "tekst", "K4",
                ["K4", "Q4", "kwartaal 4", "vierde kwartaal", "4e kwartaal", "4de kwartaal"], kw_fout, "kwartaal",
                ["k4", "het vierde kwartaal", "kwartaal 4 (K4)"]),
        ]}


def beeld_formulier():
    b, h = 820, 720
    img, d = doek(b, h, (250, 250, 247))
    d.rectangle([0, 0, b, 96], fill=GROEN)
    d.text((40, 30), "Gemeente Voorbeeldstad", font=lettertype(16, "vet"), fill=WIT, anchor="lm")
    d.text((40, 64), "Aanvraag Subsidieregeling Groene Daken 2027", font=lettertype(24, "vet"), fill=WIT, anchor="lm")
    velden = [("Aanvraagnummer", "GD-2027-0418"), ("Naam aanvrager (organisatie)", "VvE De Kastanjehof"),
              ("Adres van het dak", "Kastanjelaan 14, Voorbeeldstad"), ("Wijk", "Bloemenbuurt"),
              ("Dakoppervlak (m²)", "86"), ("Gevraagd bedrag", "€ 3.440,00"), ("Datum ontvangst", "12-04-2027")]
    inkt = (30, 64, 175)
    y = 130
    for label, waarde in velden:
        d.text((40, y + 20), label, font=lettertype(16), fill=GRIJS, anchor="lm")
        d.rectangle([330, y, 780, y + 40], fill=WIT, outline=(170, 176, 186), width=2)
        d.text((345, y + 20), waarde, font=lettertype(19, "mono"), fill=inkt, anchor="lm")
        y += 58
    d.text((40, y + 20), "Soort dak", font=lettertype(16), fill=GRIJS, anchor="lm")
    x = 330
    for keuze, aan in [("Grasdak", False), ("Sedumdak", True), ("Daktuin", False)]:
        d.rectangle([x, y + 8, x + 24, y + 32], fill=WIT, outline=(120, 126, 136), width=2)
        if aan:
            d.line([(x + 4, y + 12), (x + 20, y + 28)], fill=inkt, width=3)
            d.line([(x + 20, y + 12), (x + 4, y + 28)], fill=inkt, width=3)
        d.text((x + 34, y + 20), keuze, font=lettertype(17), fill=ZWART, anchor="lm")
        x += 150
    d.text((40, h - 40), "Formulier 2027-GD • ingevuld voorbeeld • alle gegevens zijn verzonnen",
           font=lettertype(12), fill=(120, 126, 136), anchor="lm")
    return img, {
        "id": "formulier_groene_daken", "soort": "formulier",
        "inleiding": "Bekijk het ingevulde aanvraagformulier.",
        "onderdelen": [
            ond("AANVRAAGNUMMER", "Wat is het aanvraagnummer?", "code", "GD-2027-0418", ["GD-2027-0418"],
                ["GD-2027-0481", "GD-2027-0148", "GD-2072-0418"], "nummer", code_varianten("GD-2027-0418")),
            ond("DAKOPPERVLAK", "Hoeveel vierkante meter is het dakoppervlak?", "getal", "86", ["86"],
                ["68", "3440", "14", "96"], "getal", ["86", "86 m²", "86 vierkante meter"]),
            ond("BEDRAG", "Welk bedrag wordt gevraagd (in euro)?", "getal", "€ 3.440,00", ["3440"],
                ["3400", "3404", "4340", "344"], "bedrag", getal_varianten(3440, 2, euro=True) + ["3440"]),
            ond("SOORT_DAK", "Welke soort dak is aangekruist?", "tekst", "Sedumdak", ["Sedumdak", "sedum"],
                ["Grasdak", "Daktuin"], "soort dak", ["sedumdak", "een sedumdak", "Sedum dak"]),
        ]}


def beeld_bord():
    b, h = 800, 820
    img, d = doek(b, h, (226, 220, 210))
    rng = random.Random(SEED + 7)
    for rij, y in enumerate(range(0, h, 34)):
        d.line([(0, y), (b, y)], fill=(206, 198, 186), width=3)
        verschuif = 0 if rij % 2 else 60
        for x in range(verschuif, b, 120):
            d.line([(x, y), (x, y + 34)], fill=(206, 198, 186), width=3)
    for _ in range(40):
        x, y = rng.randrange(b), rng.randrange(h)
        d.point((x, y), fill=(196, 188, 176))
    d.rounded_rectangle([96, 70, 704, 750], radius=26, fill=(16, 42, 80), outline=(200, 205, 214), width=6)
    d.text((b // 2, 140), "STADSKANTOOR", font=lettertype(42, "vet"), fill=WIT, anchor="mm")
    d.text((b // 2, 192), "Openingstijden publiekshal", font=lettertype(22), fill=(200, 214, 235), anchor="mm")
    d.line([(150, 230), (650, 230)], fill=(120, 145, 185), width=2)
    tijden = [("Maandag", "08:30 – 17:00"), ("Dinsdag", "08:30 – 17:00"), ("Woensdag", "08:30 – 12:30"),
              ("Donderdag", "08:30 – 20:00"), ("Vrijdag", "09:00 – 16:00"), ("Zaterdag", "gesloten"),
              ("Zondag", "gesloten")]
    for i, (dag, t) in enumerate(tijden):
        y = 275 + i * 50
        d.text((160, y), dag, font=lettertype(25), fill=WIT, anchor="lm")
        d.text((640, y), t, font=lettertype(25, "vet"), fill=WIT, anchor="rm")
    d.line([(150, 640), (650, 640)], fill=(120, 145, 185), width=2)
    d.text((b // 2, 685), "Burgerzaken alleen op afspraak", font=lettertype(20, "schuin"), fill=(200, 214, 235),
           anchor="mm")
    werkdagen = ["maandag", "dinsdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
    return img, {
        "id": "bord_openingstijden", "soort": "bord met tekst",
        "inleiding": "Bekijk het bord met openingstijden.",
        "onderdelen": [
            ond("SLUIT_DONDERDAG", "Hoe laat sluit de publiekshal op donderdag?", "tijd", "20:00", ["20:00"],
                ["17:00", "16:00", "12:30"], "tijd", tijd_varianten("20:00")),
            ond("OPEN_VRIJDAG", "Hoe laat gaat de publiekshal open op vrijdag?", "tijd", "09:00", ["09:00"],
                ["08:30"], "tijd", tijd_varianten("09:00")),
            ond("HALVE_DAG", "Op welke werkdag sluit de publiekshal al om 12:30?", "tekst", "woensdag", ["woensdag"],
                werkdagen, "dag", ["Woensdag", "op woensdag"]),
        ]}


def beeld_schuin():
    b, h = 900, 640
    img, d = doek(b, h, (238, 238, 234))
    d.rectangle([60, 30, 840, 640], fill=WIT, outline=(210, 210, 206))
    rng = random.Random(SEED + 11)
    y = 70
    while y < 610:
        if rng.random() < 0.12:
            y += 18
            continue
        lengte = rng.randrange(380, 720)
        d.rectangle([100, y, 100 + lengte, y + 7], fill=(214, 216, 220))
        y += 20
    gedraaide_tekst(img, ["ONTVANGEN", "03 MEI 2027", "Kenmerk Z/27/40193"], lettertype(30, "vet"),
                    (190, 40, 50, 235), (560, 300), 27, rand=(190, 40, 50, 235), marge=18)
    gedraaide_tekst(img, ["Behandeld door: team Vergunningen"], lettertype(22, "vet"), (40, 80, 170, 235),
                    (300, 530), -14, rand=(40, 80, 170, 235), marge=12)
    return img, {
        "id": "schuin_stempel", "soort": "tekst onder een hoek", "snel": True,
        "inleiding": "Op deze brief staan twee stempels, allebei schuin.",
        "onderdelen": [
            ond("KENMERK", "Welk kenmerk staat op de rode stempel?", "code", "Z/27/40193", ["Z/27/40193"],
                ["Z/27/40139", "Z/27/41093", "Z/72/40193"], "kenmerk", code_varianten("Z/27/40193")),
            ond("DATUM_ONTVANGEN", "Op welke datum is de brief ontvangen? Geef dag en maand.", "datum", "3 mei 2027",
                ["03-05"], ["05-03", "08-05", "03-06"], "datum", datum_varianten(3, 5, 2027)),
            ond("TEAM", "Welk team behandelt de brief volgens de blauwe stempel?", "tekst", "Vergunningen",
                ["Vergunningen"], ["Burgerzaken", "Belastingen", "Handhaving"], "naam van het team",
                ["team Vergunningen", "vergunningen"]),
        ]}


def beeld_contrast():
    b, h = 900, 420
    achter, voor = (206, 209, 213), (171, 175, 181)
    img, d = doek(b, h, achter)
    d.text((60, 70), "Mededeling", font=lettertype(30, "vet"), fill=voor, anchor="lm")
    regels = ["De milieustraat aan de Havenweg is van maandag 22 november",
              "tot en met vrijdag 26 november 2027 gesloten wegens onderhoud.",
              "",
              "Heeft u al een afspraak gemaakt? Uw reserveringsnummer",
              "MS-7316 blijft geldig voor de week daarna."]
    for i, r in enumerate(regels):
        d.text((60, 140 + i * 42), r, font=lettertype(23), fill=voor, anchor="lm")
    return img, {
        "id": "contrast_milieustraat", "soort": "laag contrast",
        "inleiding": "Lees de mededeling (de tekst is lichtgrijs op grijs).",
        "onderdelen": [
            ond("EERSTE_DAG", "Vanaf welke datum is de milieustraat gesloten? Geef dag en maand.", "datum",
                "22 november", ["22-11"], ["26-11", "12-11", "22-10"], "datum", datum_varianten(22, 11, 2027)),
            ond("LAATSTE_DAG", "Tot en met welke datum is de milieustraat gesloten? Geef dag en maand.", "datum",
                "26 november", ["26-11"], ["22-11", "28-11", "26-10"], "datum", datum_varianten(26, 11, 2027)),
            ond("RESERVERINGSNUMMER", "Welk reserveringsnummer staat in de tekst?", "code", "MS-7316", ["MS-7316"],
                ["MS-7361", "MS-1316", "MS-7816"], "nummer", code_varianten("MS-7316")),
        ]}


def beeld_bon():
    b, h = 480, 720
    img, d = doek(b, h, (232, 232, 228))
    d.rectangle([40, 20, 440, 700], fill=WIT)
    for x in range(40, 440, 16):
        d.polygon([(x, 700), (x + 8, 690), (x + 16, 700)], fill=(232, 232, 228))
    f, fv = lettertype(16, "mono"), lettertype(16, "monovet")
    breed = 34

    def rij(links, rechts=""):
        return links + " " * max(1, breed - len(links) - len(rechts)) + rechts

    regels = [("KANTINE STADSKANTOOR".center(breed), fv), ("Voorbeeldstad".center(breed), f),
              ("Bon 2027-118   14-06-2027 12:41".center(breed), f), ("-" * breed, f),
              (rij("2 x Koffie     à 1,80", "3,60"), f), (rij("Broodje kaas", "3,25"), f),
              (rij("Soep van de dag", "2,95"), f), (rij("Appel", "0,60"), f), (rij("Thee", "1,40"), f),
              ("-" * breed, f), (rij("Subtotaal", "11,80"), f), (rij("Korting personeelspas 10%", "-1,18"), f),
              ("=" * breed, f), (rij("TOTAAL", "EUR 10,62"), fv), ("", f), (rij("Betaald met pinpas", "10,62"), f),
              (rij("Waarvan btw 9%", "0,88"), f), ("", f), ("Bedankt en tot ziens!".center(breed), f)]
    y = 60
    for tekst, font in regels:
        d.text((58, y), tekst, font=font, fill=(40, 40, 40))
        y += 30
    return img, {
        "id": "bon_kantine", "soort": "kassabon",
        "inleiding": "Bekijk de kassabon van de kantine.",
        "onderdelen": [
            ond("TOTAAL", "Wat is het totaalbedrag dat betaald moet worden (in euro)?", "getal", "€ 10,62", ["10.62"],
                ["11.80", "10.26", "1.18", "0.88", "12.62"], "bedrag", getal_varianten(10.62, 2, euro=True)),
            ond("SOEP", "Wat kost de soep van de dag?", "getal", "€ 2,95", ["2.95"], ["3.25", "2.59", "1.40"],
                "bedrag", getal_varianten(2.95, 2, euro=True)),
            ond("KORTING", "Hoeveel euro korting is er gegeven?", "getal", "€ 1,18", ["1.18"],
                ["1.81", "11.80", "10.62", "0.88"], "bedrag", getal_varianten(1.18, 2, euro=True) + ["-1,18"]),
        ]}


def beeld_stroomschema():
    b, h = 1100, 560
    img, d = doek(b, h)
    d.text((b // 2, 40), "Afhandeling melding openbare ruimte", font=lettertype(25, "vet"), fill=ZWART, anchor="mm")
    bw, bh = 200, 84
    xs = [60, 320, 580, 840]
    stappen = [("Melding ontvangen", (xs[0], 130)), ("Registreren", (xs[1], 130)),
               ("Beoordelen urgentie", (xs[2], 130)), ("Inplannen", (xs[3], 130)),
               ("Uitvoeren", (xs[3], 370)), ("Melder informeren", (xs[2], 370)), ("Afsluiten", (xs[1], 370))]
    for naam, (x, y) in stappen:
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=12, fill=(235, 244, 255), outline=DONKERBLAUW, width=3)
        regels = omloop(naam, lettertype(19, "vet"), bw - 24)
        for i, r in enumerate(regels):
            d.text((x + bw / 2, y + bh / 2 + (i - (len(regels) - 1) / 2) * 24), r, font=lettertype(19, "vet"),
                   fill=ZWART, anchor="mm")
    for (_, (x0, y0)), (_, (x1, y1)) in zip(stappen, stappen[1:]):
        if y0 == y1 and x1 > x0:
            pijl(d, (x0 + bw, y0 + bh / 2), (x1 - 2, y1 + bh / 2))
        elif y0 == y1:
            pijl(d, (x0, y0 + bh / 2), (x1 + bw + 2, y1 + bh / 2))
        else:
            pijl(d, (x0 + bw / 2, y0 + bh), (x1 + bw / 2, y1 - 2))
    bronregel(d, b, h)
    return img, {
        "id": "stroom_melding", "soort": "stroomschema",
        "inleiding": "Bekijk het stroomschema. Volg de pijlen.",
        "onderdelen": [
            ond("AANTAL_STAPPEN", "Uit hoeveel stappen (rechthoeken) bestaat het schema?", "getal", "7", ["7"],
                ["6", "8", "4", "3"], "getal", ["7", "7 stappen", "zeven (7)"]),
            ond("NA_INPLANNEN", "Welke stap volgt direct na 'Inplannen'?", "tekst", "Uitvoeren", ["Uitvoeren"],
                ["Afsluiten", "Melder informeren", "Beoordelen urgentie"], "naam van de stap", ["uitvoeren"]),
            ond("LAATSTE_STAP", "Wat is de laatste stap?", "tekst", "Afsluiten", ["Afsluiten"],
                ["Uitvoeren", "Melder informeren"], "naam van de stap", ["afsluiten"]),
        ]}


def beeld_plattegrond():
    b, h = 900, 700
    img, d = doek(b, h, (248, 248, 246))
    d.text((b // 2, 40), "Plattegrond begane grond Stadskantoor", font=lettertype(24, "vet"), fill=ZWART, anchor="mm")
    kol, rij = [260, 220, 260], [170, 150, 190]
    x0, y0 = 90, 90
    namen = [["Archief", "Vergaderzaal", "Spreekkamer A"], ["Kantine", "Trappenhuis", "Burgerzaken"],
             ["Fietsenstalling", "Publiekshal", "Wachtruimte"]]
    vul = {"Trappenhuis": (230, 230, 226), "Publiekshal": (236, 244, 236)}
    y = y0
    for r, hoogte in enumerate(rij):
        x = x0
        for k, breedte in enumerate(kol):
            naam = namen[r][k]
            d.rectangle([x, y, x + breedte, y + hoogte], fill=vul.get(naam, WIT), outline=ZWART, width=5)
            d.text((x + breedte / 2, y + hoogte / 2), naam, font=lettertype(19), fill=ZWART, anchor="mm")
            x += breedte
        y += hoogte
    mx = x0 + kol[0] + kol[1] / 2
    d.rectangle([mx - 40, y - 3, mx + 40, y + 3], fill=(248, 248, 246))
    pijl(d, (mx, y + 60), (mx, y + 8), kleur=ROOD, breedte=4, punt=16)
    d.text((mx + 14, y + 44), "INGANG", font=lettertype(18, "vet"), fill=ROOD, anchor="lm")
    pijl(d, (850, 160), (850, 100), kleur=ZWART, breedte=3, punt=14)
    d.text((850, 178), "N", font=lettertype(20, "vet"), fill=ZWART, anchor="mm")
    bronregel(d, b, h)
    return img, {
        "id": "plattegrond_stadskantoor", "soort": "plattegrond",
        "inleiding": "Bekijk de plattegrond. Het noorden is boven.",
        "onderdelen": [
            ond("RECHTS_VAN_KANTINE", "Welke ruimte ligt direct rechts (ten oosten) van de Kantine?", "tekst",
                "Trappenhuis", ["Trappenhuis"], ["Burgerzaken", "Publiekshal", "Archief", "Fietsenstalling"],
                "naam van de ruimte", ["het trappenhuis"]),
            ond("BOVEN_BURGERZAKEN", "Welke ruimte ligt direct boven (ten noorden van) Burgerzaken?", "tekst",
                "Spreekkamer A", ["Spreekkamer A"], ["Vergaderzaal", "Wachtruimte", "Trappenhuis"],
                "naam van de ruimte", ["spreekkamer A"]),
            ond("BIJ_INGANG", "In welke ruimte kom je binnen via de ingang?", "tekst", "Publiekshal", ["Publiekshal"],
                ["Wachtruimte", "Fietsenstalling", "Trappenhuis"], "naam van de ruimte", ["de publiekshal"]),
        ]}


def beeld_kalender():
    b, h = 760, 650
    img, d = doek(b, h)
    jaar, maand, dag = 2027, 10, 14
    d.text((b // 2, 34), "Afvalkalender Voorbeeldstad", font=lettertype(24, "vet"), fill=ZWART, anchor="mm")
    d.text((b // 2, 70), f"{MAANDEN[maand - 1]} {jaar}", font=lettertype(21), fill=GRIJS, anchor="mm")
    x0, y0, cw, ch = 30, 100, 100, 82
    for i, kop in enumerate(["ma", "di", "wo", "do", "vr", "za", "zo"]):
        d.rectangle([x0 + i * cw, y0, x0 + (i + 1) * cw, y0 + 36], fill=(44, 82, 130))
        d.text((x0 + i * cw + cw / 2, y0 + 18), kop, font=lettertype(17, "vet"), fill=WIT, anchor="mm")
    weken = calendar.monthcalendar(jaar, maand)
    gft = {6, 20}
    for w, week in enumerate(weken):
        for k, dg in enumerate(week):
            x, y = x0 + k * cw, y0 + 36 + w * ch
            d.rectangle([x, y, x + cw, y + ch], fill=(242, 243, 245) if k >= 5 else WIT, outline=LICHTGRIJS)
            if not dg:
                continue
            d.text((x + 12, y + 10), str(dg), font=lettertype(19), fill=ZWART, anchor="la")
            if dg in gft:
                d.rectangle([x + cw - 30, y + ch - 30, x + cw - 12, y + ch - 12], fill=GROEN)
            if dg == dag:
                d.ellipse([x + 2, y + 2, x + 46, y + 42], outline=ROOD, width=4)
    ly = y0 + 36 + len(weken) * ch + 24
    d.ellipse([x0, ly, x0 + 26, ly + 24], outline=ROOD, width=4)
    d.text((x0 + 38, ly + 12), "inzameling grof afval", font=lettertype(17), fill=ZWART, anchor="lm")
    d.rectangle([x0 + 330, ly + 3, x0 + 348, ly + 21], fill=GROEN)
    d.text((x0 + 360, ly + 12), "GFT-container", font=lettertype(17), fill=ZWART, anchor="lm")
    weekdag = WEEKDAGEN[datetime.date(jaar, maand, dag).weekday()]
    return img, {
        "id": "kalender_grofafval", "soort": "kalender",
        "inleiding": "Bekijk de afvalkalender en de legenda eronder.",
        "onderdelen": [
            ond("DATUM_GROF_AFVAL", "Op welke datum wordt grof afval ingezameld? Geef dag en maand.", "datum",
                f"{dag} {MAANDEN[maand - 1]}", [f"{dag:02d}-{maand:02d}"], ["13-10", "15-10", "07-10", "21-10", "06-10"],
                "datum", datum_varianten(dag, maand, jaar)),
            ond("WEEKDAG", "Op welke dag van de week valt die datum?", "tekst", weekdag, [weekdag],
                [w for w in WEEKDAGEN if w != weekdag], "dag van de week", [weekdag.capitalize(), "op " + weekdag]),
        ]}


def beeld_dichtbedrukt():
    b, h = 1000, 1280
    img, d = doek(b, h)
    rng = random.Random(SEED + 23)
    d.text((40, 30), "Verordening ontheffingen openbare ruimte Voorbeeldstad 2027 (fictief voorbeeld)",
           font=lettertype(15, "vet"), fill=ZWART, anchor="lm")
    d.line([(40, 50), (b - 40, 50)], fill=GRIJS, width=1)
    onderwerpen = ["Het college", "De aanvrager", "De burgemeester", "De ontheffinghouder", "Een belanghebbende",
                   "De toezichthouder", "Het bestuursorgaan", "De organisator"]
    werkwoorden = ["kan", "moet", "mag", "zal"]
    zinsdelen = ["nadere regels stellen over het gebruik van de openbare ruimte",
                 "voorschriften verbinden aan een ontheffing",
                 "de aanvraag aanvullen met een situatietekening en een tijdsplanning",
                 "maatregelen treffen ter bescherming van bomen en ander openbaar groen",
                 "rekening houden met de belangen van omwonenden en ondernemers",
                 "de ontheffing intrekken als de voorschriften niet worden nageleefd",
                 "een afschrift van de ontheffing op de locatie bij zich hebben",
                 "afwijken van de standaardvoorschriften als het openbaar belang dat vraagt",
                 "de gemeente vooraf informeren over wijzigingen in de opzet",
                 "zorgen dat de doorgang voor hulpdiensten vrij blijft",
                 "de locatie na afloop schoon en heel achterlaten",
                 "een contactpersoon aanwijzen die tijdens de activiteit bereikbaar is",
                 "aanvullende gegevens opvragen die voor de beoordeling nodig zijn",
                 "toezien op de naleving van de verleende ontheffing"]
    staarten = ["", "", " voor zover dat redelijkerwijs kan worden gevraagd", " binnen de grenzen van deze verordening",
                " na overleg met de betrokken partijen", " op een door het college aangegeven wijze"]

    def vulzin(artikel):
        z = f"{rng.choice(onderwerpen)} {rng.choice(werkwoorden)} {rng.choice(zinsdelen)}{rng.choice(staarten)}."
        if rng.random() < 0.25:
            ander = rng.choice([k for k in range(1, 17) if k != artikel])
            z = z[:-1] + f", als bedoeld in artikel {ander}."
        return z

    vast = {
        3: "De aanvraag wordt ten minste 4 weken voor de beoogde datum ingediend.",
        5: "Het college kan een waarborgsom verlangen van €\u00a0278,50 per locatie.",
        7: "Het college beslist binnen 8 weken op een volledige aanvraag.",
        9: "Voor een ontheffing als bedoeld in artikel 4 bedraagt het tarief €\u00a0287,50 per aanvraag.",
        11: "Voor toezicht buiten kantoortijd geldt een vergoeding van €\u00a087,50 per uur.",
        12: "Een bezwaarschrift wordt binnen 6 weken na de dag van bekendmaking van het besluit ingediend.",
        13: "De kosten van herstel worden vastgesteld op ten minste €\u00a0285,70 per vierkante meter.",
    }
    koppen = ["Begripsbepalingen", "Reikwijdte", "Aanvraag", "Ontheffing", "Waarborgsom", "Voorschriften",
              "Beslistermijn", "Weigeringsgronden", "Tarieven", "Intrekking", "Vergoeding toezicht", "Bezwaar",
              "Kosten van herstel", "Toezicht", "Overgangsrecht", "Citeertitel"]
    font, fontv = lettertype(11), lettertype(11, "vet")
    kolombreedte, regelh = 445, 14
    kolommen = [40, 40 + kolombreedte + 30]
    k, y = 0, 66
    for nr, kop in enumerate(koppen, start=1):
        zinnen = [vulzin(nr) for _ in range(rng.randrange(4, 7))]
        if nr in vast:
            zinnen.insert(rng.randrange(1, len(zinnen)), vast[nr])
        if nr == 16:
            zinnen = ["Deze verordening wordt aangehaald als: Verordening ontheffingen openbare ruimte Voorbeeldstad."]
        regels = [(f"Artikel {nr}. {kop}", fontv)] + [(r, font) for r in omloop(" ".join(zinnen), font, kolombreedte)]
        if y + 3 * regelh > h - 50:
            k, y = k + 1, 66
        for tekst, f in regels:
            if y > h - 50:
                k, y = k + 1, 66
            assert k < len(kolommen), "tekst past niet op de pagina"
            d.text((kolommen[k], y), tekst, font=f, fill=ZWART)
            y += regelh
        y += 6
    return img, {
        "id": "dicht_verordening", "soort": "dichtbedrukte pagina",
        "inleiding": "Dit is een dichtbedrukte pagina met kleine letters. Zoek de gevraagde getallen op.",
        "onderdelen": [
            ond("TARIEF_ARTIKEL_9", "Welk tarief (in euro) noemt artikel 9 voor een ontheffing?", "getal", "€ 287,50",
                ["287.50"], ["278.50", "87.50", "285.70"], "bedrag", getal_varianten(287.5, 2, euro=True)),
            ond("BEZWAAR_WEKEN", "Binnen hoeveel weken moet volgens artikel 12 een bezwaarschrift worden ingediend?",
                "getal", "6", ["6"], ["8", "4"], "aantal weken als getal", ["6 weken", "binnen 6 weken"]),
        ]}


def beeld_precisie():
    b, h = 900, 430
    img, d = doek(b, h, (247, 248, 250))
    d.text((b // 2, 40), "Inwoners per wijk op 1 januari 2027", font=lettertype(24, "vet"), fill=ZWART, anchor="mm")
    tegels = [("Oosterhaven", 12847), ("Kanaalzone", 12874), ("De Weiden", 12478), ("Polderzicht", 12784)]
    for i, (naam, n) in enumerate(tegels):
        x, y = 50 + (i % 2) * 410, 90 + (i // 2) * 160
        d.rounded_rectangle([x, y, x + 390, y + 140], radius=14, fill=WIT, outline=LICHTGRIJS, width=2)
        d.text((x + 24, y + 38), naam, font=lettertype(19), fill=GRIJS, anchor="lm")
        d.text((x + 24, y + 92), nl_getal(n), font=lettertype(30, "vet"), fill=ZWART, anchor="lm")
    bronregel(d, b, h)
    return img, {
        "id": "precisie_inwoners", "soort": "bijna gelijke getallen", "snel": True,
        "inleiding": "Bekijk de vier tegels. De getallen lijken op elkaar; lees ze precies af.",
        "onderdelen": [
            ond("OOSTERHAVEN", "Hoeveel inwoners heeft Oosterhaven?", "getal", "12.847", ["12847"],
                ["12874", "12478", "12784", "12487"], "getal", getal_varianten(12847)),
            ond("KANAALZONE", "Hoeveel inwoners heeft Kanaalzone?", "getal", "12.874", ["12874"],
                ["12847", "12478", "12784", "12748"], "getal", getal_varianten(12874)),
            ond("MEESTE", "Welke van de vier wijken heeft de meeste inwoners?", "tekst", "Kanaalzone", ["Kanaalzone"],
                ["Oosterhaven", "De Weiden", "Polderzicht"], "naam van de wijk", ["kanaalzone"]),
        ]}


MAKERS = [beeld_staaf, beeld_lijn, beeld_cirkel, beeld_as_niet_nul, beeld_tabel, beeld_formulier, beeld_bord,
          beeld_schuin, beeld_contrast, beeld_bon, beeld_stroomschema, beeld_plattegrond, beeld_kalender,
          beeld_dichtbedrukt, beeld_precisie]

# ---------------------------------------------------------------- opslaan

TOEGESTANE_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}


def png_zonder_metadata(img):
    """PNG-bytes met alleen beeldchunks: geen tEXt/zTXt/iTXt, geen tIME, geen eXIf."""
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    data = buf.getvalue()
    uit, pos = [data[:8]], 8
    while pos < len(data):
        n, soort = struct.unpack(">I4s", data[pos:pos + 8])
        if soort in TOEGESTANE_CHUNKS:
            uit.append(data[pos:pos + 12 + n])
        pos += 12 + n
    return b"".join(uit)


def foute_antwoorden(item):
    """Foute maar plausibele antwoorden. De zelftest eist dat ze samen hooguit 0,5 scoren."""
    o = item["onderdelen"]
    half = len(o) // 2
    return [
        {"soort": "misgelezen", "antwoord": {x["label"]: x["fout"][0] for x in o}},
        {"soort": "half goed", "antwoord": {x["label"]: (x["orakel"] if i < half else x["fout"][-1])
                                            for i, x in enumerate(o)}},
        {"soort": "gokken tussen twee", "antwoord": {x["label"]: f"{x['orakel']} of {x['fout'][0]}" for x in o}},
    ]


def main():
    os.makedirs(UITMAP, exist_ok=True)
    beelden = []
    for nr, maker in enumerate(MAKERS, start=1):
        img, item = maker()
        assert max(img.size) <= 1280, (item["id"], img.size)
        bestand = f"{nr:02d}_{item['id']}.png"
        data = png_zonder_metadata(img)
        with open(os.path.join(UITMAP, bestand), "wb") as fh:
            fh.write(data)
        vragen = "\n".join(f"{i}. {x['vraag']}" for i, x in enumerate(item["onderdelen"], start=1))
        beelden.append({
            "id": item["id"], "soort": item["soort"], "bestand": bestand, "breedte": img.width,
            "hoogte": img.height, "sha256": hashlib.sha256(data).hexdigest(), "snel": bool(item.get("snel")),
            "vraag": item["inleiding"] + "\n" + vragen,
            "onderdelen": item["onderdelen"],
            "foute_antwoorden": foute_antwoorden(item),
        })
        print(f"{bestand:40s} {img.width}x{img.height}  {len(data) // 1024} KiB")
    uit = {
        "_uitleg": ("Testbeelden en vragen voor suite 09_beeld, gemaakt door maak_beelden.py. Alle inhoud is "
                    "verzonnen (gemeente Voorbeeldstad). Per beeld: de vraag, de deelvragen met labels, de "
                    "goede antwoorden (canoniek), foute maar plausibele antwoorden, varianten die goed moeten "
                    "tellen en complete foute antwoorden voor de orakel-zelftest."),
        "seed": SEED,
        "lettertype": sorted(GEBRUIKT),
        "beelden": beelden,
    }
    with open(os.path.join(UITMAP, "vragen.json"), "w", encoding="utf-8") as fh:
        json.dump(uit, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print(f"{len(beelden)} beelden + vragen.json in {os.path.relpath(UITMAP)}")


if __name__ == "__main__":
    main()
