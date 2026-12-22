from fractions import Fraction
import re


def bereken(expressie):
    # Plausibele fout: de grammatica is rechts-associatief (expressie = term '-' expressie),
    # dus 8 - 3 - 2 wordt 8 - (3 - 2) = 7 en 16 / 4 / 2 wordt 16 / (4 / 2) = 8.
    tokens = re.findall(r"\d+(?:\.\d+)?|[-+*/()]|\S", expressie)
    if not tokens:
        raise ValueError("leeg")
    pos = [0]

    def kijk():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def neem():
        pos[0] += 1
        return tokens[pos[0] - 1]

    def expr():
        links = term()
        if kijk() in ("+", "-"):
            op = neem()
            rechts = expr()
            return links + rechts if op == "+" else links - rechts
        return links

    def term():
        links = factor()
        if kijk() in ("*", "/"):
            op = neem()
            rechts = term()
            if op == "*":
                return links * rechts
            if rechts == 0:
                raise ZeroDivisionError("delen door nul")
            return links / rechts
        return links

    def factor():
        t = kijk()
        if t in ("+", "-"):
            neem()
            return factor() if t == "+" else -factor()
        if t == "(":
            neem()
            w = expr()
            if kijk() != ")":
                raise ValueError("haakje")
            neem()
            return w
        if t is not None and re.fullmatch(r"\d+(?:\.\d+)?", t):
            return Fraction(neem())
        raise ValueError("getal verwacht")

    w = expr()
    if kijk() is not None:
        raise ValueError("rest")
    return w
