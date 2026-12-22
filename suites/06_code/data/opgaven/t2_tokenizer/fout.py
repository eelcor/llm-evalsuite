LEESTEKENS = set(".,:;!?()[]\"'-")


def tokeniseer(tekst):
    # Plausibele fout: alleen bekende leestekens worden afgehandeld. Bij elk ander teken
    # (bijv. '_' of een emoji) schuift i niet op en blijft de lus eeuwig draaien.
    tokens = []
    i, n = 0, len(tekst)
    while i < n:
        c = tekst[i]
        if c.isspace():
            i += 1
        elif c.isalnum():
            j = i + 1
            while j < n and (tekst[j].isalnum()
                             or (tekst[j] in "-'" and j + 1 < n and tekst[j + 1].isalnum())
                             or (tekst[j] in ",." and tekst[j - 1].isdigit() and j + 1 < n and tekst[j + 1].isdigit())):
                j += 1
            tokens.append(tekst[i:j].lower())
            i = j
        elif c in LEESTEKENS:
            tokens.append(c)
            i += 1
    return tokens
