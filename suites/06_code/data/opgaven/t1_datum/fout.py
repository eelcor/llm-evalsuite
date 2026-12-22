import datetime

MAANDEN = {"januari": 1, "februari": 2, "maart": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7,
           "augustus": 8, "september": 9, "oktober": 10, "november": 11, "december": 12,
           "jan": 1, "feb": 2, "mrt": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
           "okt": 10, "nov": 11, "dec": 12}


def parse_datum(tekst):
    # Plausibele fout: 'sept' ontbreekt en een punt achter de afkorting ('okt.') wordt niet weggehaald.
    delen = tekst.lower().split()
    if len(delen) == 4:
        delen = delen[1:]
    dag, maand, jaar = delen
    return datetime.date(int(jaar), MAANDEN[maand], int(dag))
