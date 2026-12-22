"""Suites vinden en laden, en de context die een suite bij het draaien krijgt.

Een suite is een map suites/NN_naam/ met een suite.py die minstens dit levert:
  NAAM          korte naam, bijv. "nl-taal"
  BESCHRIJVING  één zin
  EXCLUSIEF     True als de suite alleen mag draaien (lange context, doorvoer)
  run(ctx) -> dict            een resultaat via evalsuite.rapport.resultaat(...)
  orakel(body) -> dict        responder voor de schijnserver: het perfecte antwoord
  foutief(body) -> dict       responder met typische fouten
  zelftest() -> list          [(naam, ok, detail)] — bewijst zonder netwerk dat de suite meet wat hij zegt
Optioneel:
  blind_items(resultaat) -> [{"id", "opdracht", "bron"?, "tekst"}]   voor blinde paarvergelijking
  BLIND_CRITERIA, BLIND_INSTRUCTIE
"""
import glob
import importlib.util
import os
import sys
from dataclasses import dataclass, field

from . import client

WORTEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITEMAP = os.path.join(WORTEL, "suites")


def vind():
    """[(mapnaam, pad naar suite.py)] gesorteerd op nummer."""
    return [(os.path.basename(os.path.dirname(p)), p)
            for p in sorted(glob.glob(os.path.join(SUITEMAP, "[0-9][0-9]_*", "suite.py")))]


def laad(naam):
    """Laadt een suite op nummer ('03'), naam ('verslag') of mapnaam ('03_verslag')."""
    for mapnaam, pad in vind():
        nr, _, kort = mapnaam.partition("_")
        if naam in (mapnaam, nr, kort, kort.replace("_", "-")):
            spec = importlib.util.spec_from_file_location(f"suite_{mapnaam}", pad)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = mod  # zodat de suite zichzelf kan vinden via sys.modules[__name__]
            spec.loader.exec_module(mod)
            mod.MAP = os.path.dirname(pad)
            mod.MAPNAAM = mapnaam
            return mod
    raise SystemExit(f"onbekende suite: {naam} (zie: python3 run.py lijst)")


@dataclass
class Context:
    arm: client.Arm
    runs: int = 1
    snel: bool = False
    max_parallel: int = 8
    log: object = print
    opties: dict = field(default_factory=dict)

    def chat(self, messages, **kw):
        return client.chat(self.arm, messages, **kw)

    def parallel(self, fn, items, max_parallel=None):
        return client.parallel(fn, items, max_parallel or self.max_parallel)

    def optie(self, naam, standaard=None):
        return self.opties.get(naam, standaard)
