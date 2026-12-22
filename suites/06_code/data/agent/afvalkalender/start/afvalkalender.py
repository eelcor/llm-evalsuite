"""Afvalkalender van de fictieve gemeente Voorbeeldstad.

Elke afvalsoort wordt per wijk op vaste dagen opgehaald: vanaf een eerste ophaaldag elke
`interval` dagen.
"""
import datetime as dt

# wijk -> afvalsoort -> (eerste ophaaldag, interval in dagen)
SCHEMA = {
    "Oude Centrum": {
        "rest": (dt.date(2027, 1, 4), 7),        # maandag, elke week
        "gft": (dt.date(2027, 1, 6), 14),        # woensdag, om de week
        "papier": (dt.date(2027, 1, 15), 28),    # vrijdag, elke vier weken
    },
    "Oosterhaven": {
        "rest": (dt.date(2027, 1, 5), 7),        # dinsdag
        "gft": (dt.date(2027, 1, 13), 14),       # woensdag
        "papier": (dt.date(2027, 1, 22), 28),    # vrijdag
    },
    "De Weiden": {
        "rest": (dt.date(2027, 1, 7), 7),        # donderdag
        "gft": (dt.date(2027, 1, 8), 14),        # vrijdag
    },
}


def soorten(wijk):
    """Afvalsoorten die in een wijk worden opgehaald, gesorteerd."""
    return sorted(SCHEMA[wijk])


def ophaaldagen(wijk, soort, jaar):
    """Alle gewone ophaaldagen (zonder verschuiving) van een afvalsoort in een jaar."""
    eerste, interval = SCHEMA[wijk][soort]
    dag = eerste
    uit = []
    while dag.year <= jaar:
        if dag.year == jaar:
            uit.append(dag)
        dag += dt.timedelta(days=interval)
    return uit
