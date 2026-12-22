def is_geldig_bsn(tekst):
    # Plausibele fout: alle niet-cijfers worden weggegooid (ook streepjes en letters),
    # en 000000000 wordt niet afgewezen.
    cijfers = [int(c) for c in tekst if c.isdigit()]
    if len(cijfers) != 9:
        return False
    som = sum(c * g for c, g in zip(cijfers, (9, 8, 7, 6, 5, 4, 3, 2, -1)))
    return som % 11 == 0
