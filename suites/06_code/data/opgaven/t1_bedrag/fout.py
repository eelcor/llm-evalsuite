def formatteer_bedrag(centen):
    # Plausibele fout: divmod op een negatief getal rondt naar beneden af,
    # dus -5 cent wordt (-1, 95) en dat geeft '€ -1,95'.
    euro, cent = divmod(centen, 100)
    return "€ " + f"{euro:,}".replace(",", ".") + f",{cent:02d}"
