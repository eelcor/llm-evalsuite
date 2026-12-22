def formatteer_bedrag(centen):
    """Bedrag in centen als '€ 1.234,56' (negatief: '€ -1.234,56')."""
    centen = int(centen)
    teken = "-" if centen < 0 else ""
    euro, cent = divmod(abs(centen), 100)
    return f"€ {teken}{euro:,}".replace(",", ".") + f",{cent:02d}"
