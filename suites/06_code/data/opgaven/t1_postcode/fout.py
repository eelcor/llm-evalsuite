import re


def normaliseer_postcode(tekst):
    # Plausibele fout: de uitzondering voor SA, SD en SS is vergeten.
    m = re.fullmatch(r"([1-9][0-9]{3})\s*([A-Za-z]{2})", tekst.strip())
    if not m:
        return None
    return f"{m.group(1)} {m.group(2).upper()}"
