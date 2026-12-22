from fractions import Fraction

_CIJFERS = "0123456789"


def _tokens(tekst):
    tokens, i, n = [], 0, len(tekst)
    while i < n:
        c = tekst[i]
        if c.isspace():
            i += 1
        elif c in _CIJFERS:
            j = i
            while j < n and tekst[j] in _CIJFERS:
                j += 1
            if j < n and tekst[j] == ".":
                k = j + 1
                while k < n and tekst[k] in _CIJFERS:
                    k += 1
                if k == j + 1:
                    raise ValueError("een getal mag niet op een punt eindigen")
                j = k
            tokens.append(("getal", Fraction(tekst[i:j])))
            i = j
        elif c in "+-*/()":
            tokens.append((c, None))
            i += 1
        else:
            raise ValueError(f"onbekend teken: {c!r}")
    return tokens


class _Parser:
    """Recursive descent: expressie = term (('+'|'-') term)*, term = factor (('*'|'/') factor)*."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0

    def kijk(self):
        return self.tokens[self.i][0] if self.i < len(self.tokens) else None

    def neem(self):
        token = self.tokens[self.i]
        self.i += 1
        return token

    def expressie(self):
        waarde = self.term()
        while self.kijk() in ("+", "-"):
            op = self.neem()[0]
            rechts = self.term()
            waarde = waarde + rechts if op == "+" else waarde - rechts
        return waarde

    def term(self):
        waarde = self.factor()
        while self.kijk() in ("*", "/"):
            op = self.neem()[0]
            rechts = self.factor()
            if op == "*":
                waarde = waarde * rechts
            elif rechts == 0:
                raise ZeroDivisionError("delen door nul")
            else:
                waarde = waarde / rechts
        return waarde

    def factor(self):
        soort = self.kijk()
        if soort in ("+", "-"):
            self.neem()
            waarde = self.factor()
            return waarde if soort == "+" else -waarde
        if soort == "getal":
            return self.neem()[1]
        if soort == "(":
            self.neem()
            waarde = self.expressie()
            if self.kijk() != ")":
                raise ValueError("sluithaakje ontbreekt")
            self.neem()
            return waarde
        raise ValueError("getal of haakje verwacht")


def bereken(expressie):
    """Rekent een expressie met + - * / en haakjes exact uit (Fraction)."""
    if not isinstance(expressie, str):
        raise ValueError("tekst verwacht")
    parser = _Parser(_tokens(expressie))
    waarde = parser.expressie()
    if parser.kijk() is not None:
        raise ValueError("onverwacht teken na het einde van de expressie")
    return waarde
