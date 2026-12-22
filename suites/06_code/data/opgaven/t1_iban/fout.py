def is_geldige_iban(tekst):
    # Plausibele fout: alleen de mod-97-controle, geen controle op vorm en lengte.
    s = tekst.replace(" ", "").upper()
    if len(s) < 5:
        return False
    s = s[4:] + s[:4]
    try:
        return int("".join(str(int(c, 36)) for c in s)) % 97 == 1
    except ValueError:
        return False
