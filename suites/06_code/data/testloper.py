"""Testloper voor verborgen tests. Draait in de afgeschermde container (of lokaal, na een expliciete keuze).

Gebruik:  python -I -B _testloper.py KENMERK TESTMODULE [MODULE ...] [--per-test SECONDEN]

- Eerst wordt elke MODULE (de code van het model) geïmporteerd. Mislukt dat, dan komt er een
  vervangende module voor in de plaats die bij elk gebruik een ImportError geeft. Zo faalt elke
  test afzonderlijk en blijft het aantal tests gelijk, ook als de code niet eens laadt.
- De map van deze loper komt ACHTERAAN in sys.path (python -I zet hem er niet zelf in): een
  bestand van het model met de naam van een standaardmodule (bijv. unittest.py) overschaduwt de
  standaardbibliotheek dan niet.
- Elke test heeft een eigen tijdslimiet: één hangende test kost niet alle andere tests.
- De uitslag staat op een eigen regel: @@UITSLAG <KENMERK> {json}. Het kenmerk is per run nieuw.
  Dit beschermt tegen toevallige uitvoer, niet tegen code die de uitslag doelbewust vervalst.
"""
import importlib
import io
import json
import os
import re
import signal
import sys
import types
import unittest


class TestTijdOp(BaseException):
    """Tijdslimiet per test. Een BaseException, zodat een `except Exception` in modelcode hem niet opvangt."""


def _alarm(signum, frame):
    raise TestTijdOp("tijdslimiet per test overschreden")


def _vervanger(naam, melding):
    mod = types.ModuleType(naam)

    def __getattr__(attr):
        raise ImportError(f"module {naam} kon niet geladen worden: {melding}")

    mod.__getattr__ = __getattr__
    return mod


class _Uitslag(unittest.TextTestResult):
    per_test = 10.0

    def startTest(self, test):
        signal.setitimer(signal.ITIMER_REAL, self.per_test)
        super().startTest(test)

    def stopTest(self, test):
        signal.setitimer(signal.ITIMER_REAL, 0)
        super().stopTest(test)


_UITZONDERING = re.compile(r"^[A-Za-z_][\w.]*(Error|Exception|Exit|TijdOp|Interrupt)\b")


def _laatste_regel(tb):
    """De regel met de uitzondering (bij een tekstvergelijking staat daarna nog een diff)."""
    regels = [r for r in str(tb).strip().splitlines() if r.strip()]
    for r in reversed(regels):
        if _UITZONDERING.match(r):
            return r[:240]
    return (regels[-1] if regels else "")[:240]


def main(argv):
    per_test = 10.0
    if "--per-test" in argv:
        i = argv.index("--per-test")
        per_test = float(argv[i + 1])
        del argv[i:i + 2]
    kenmerk, testmodule, *modules = argv
    uitvoer_fd = os.dup(1)  # vóór de modelcode: die kan sys.stdout vervangen
    map_ = os.path.dirname(os.path.abspath(__file__))
    if map_ not in sys.path:
        sys.path.append(map_)
    signal.signal(signal.SIGALRM, _alarm)

    importfouten = {}
    for naam in modules:
        signal.setitimer(signal.ITIMER_REAL, per_test)
        try:
            importlib.import_module(naam)
        except BaseException as e:  # ook SystemExit en de tijdslimiet
            importfouten[naam] = f"{type(e).__name__}: {e}"[:300]
            sys.modules[naam] = _vervanger(naam, importfouten[naam])
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)

    _Uitslag.per_test = per_test
    try:
        suite = unittest.defaultTestLoader.loadTestsFromName(testmodule)
        res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0, buffer=True,
                                      resultclass=_Uitslag).run(suite)
        mislukt = res.failures + res.errors
        niet_ok = len(mislukt) + len(res.skipped) + len(res.unexpectedSuccesses)
        uit = {"totaal": res.testsRun, "geslaagd": max(0, res.testsRun - niet_ok),
               "fouten": [f"{t.id().rsplit('.', 1)[-1]}: {_laatste_regel(tb)}" for t, tb in mislukt[:10]],
               "importfouten": importfouten}
    except BaseException as e:
        signal.setitimer(signal.ITIMER_REAL, 0)
        uit = {"totaal": 0, "geslaagd": 0, "fouten": [f"testloper: {type(e).__name__}: {e}"[:300]],
               "importfouten": importfouten}
    os.write(uitvoer_fd, ("\n@@UITSLAG " + kenmerk + " " + json.dumps(uit, ensure_ascii=False) + "\n").encode("utf-8"))
    os._exit(0)  # niet wachten op draden die modelcode eventueel heeft gestart


if __name__ == "__main__":
    main(sys.argv[1:])
