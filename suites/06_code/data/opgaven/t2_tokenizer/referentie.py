def tokeniseer(tekst):
    """Deelt tekst op in woord-tokens en losse tekens, alles in kleine letters."""
    tokens = []
    i, n = 0, len(tekst)
    while i < n:
        c = tekst[i]
        if c.isspace():
            i += 1
            continue
        if not c.isalnum():
            tokens.append(c.lower())
            i += 1
            continue
        j = i + 1
        while j < n:
            d = tekst[j]
            volgende = tekst[j + 1] if j + 1 < n else ""
            if d.isalnum():
                j += 1
            elif d in "-'" and volgende.isalnum():
                j += 1  # links staat altijd een letter of cijfer: dat hebben we net gelezen
            elif d in ",." and tekst[j - 1].isdigit() and volgende.isdigit():
                j += 1
            else:
                break
        tokens.append(tekst[i:j].lower())
        i = j
    return tokens
