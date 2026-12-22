import datetime as _dt
import re

_VOLUIT = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
           "september", "oktober", "november", "december"]
_AFKORTINGEN = {"jan": 1, "feb": 2, "mrt": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
                "sep": 9, "sept": 9, "okt": 10, "nov": 11, "dec": 12}
_WEEKDAGEN = {"maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"}


def parse_datum(tekst):
    """'3 maart 2027' -> datetime.date(2027, 3, 3); ValueError bij een ongeldige datum."""
    if not isinstance(tekst, str):
        raise ValueError("tekst verwacht")
    delen = tekst.split()
    if len(delen) == 4 and delen[0].lower() in _WEEKDAGEN:
        delen = delen[1:]
    if len(delen) != 3:
        raise ValueError(f"onbekende vorm: {tekst!r}")
    dag, maand, jaar = delen
    if not re.fullmatch(r"[0-9]{1,2}", dag) or not re.fullmatch(r"[0-9]{4}", jaar):
        raise ValueError(f"onbekende vorm: {tekst!r}")
    m = maand.lower()
    if m in _VOLUIT:
        nummer = _VOLUIT.index(m) + 1
    elif m in _AFKORTINGEN:
        nummer = _AFKORTINGEN[m]
    elif m.endswith(".") and m[:-1] in _AFKORTINGEN:
        nummer = _AFKORTINGEN[m[:-1]]
    else:
        raise ValueError(f"onbekende maand: {maand!r}")
    return _dt.date(int(jaar), nummer, int(dag))  # gooit zelf ValueError bij 31 april
