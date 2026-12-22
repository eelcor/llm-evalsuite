"""Hulpmiddelen voor zelftests: een suite draaien tegen de schijnserver, zonder netwerk of GPU.

Het patroon (orakel-zelftest): een perfect antwoord moet de maximale score halen en een
plausibel maar fout antwoord moet gevangen worden. Haalt het orakel de top niet, dan is de
TOETS fout, niet het model.
"""
from . import client
from .schijnserver import SchijnServer
from .suites import Context


def draai_tegen(suite_mod, responder, runs=1, snel=True, opties=None, model="schijnmodel",
                max_model_len=32768, metrics=None, max_parallel=8, armnaam="schijn"):
    with SchijnServer(responder, model=model, max_model_len=max_model_len, metrics=metrics) as s:
        arm = client.Arm(naam=armnaam, base_url=s.base_url, model=model)
        ctx = Context(arm=arm, runs=runs, snel=snel, log=lambda *a, **k: None,
                      opties=dict(opties or {}), max_parallel=max_parallel)
        return suite_mod.run(ctx)


class Toets:
    """Verzamelt controles: t.check("naam", voorwaarde, "detail")."""

    def __init__(self):
        self.uitkomsten = []

    def check(self, naam, ok, detail=""):
        self.uitkomsten.append((naam, bool(ok), str(detail)[:300]))
        return bool(ok)

    def __iter__(self):
        return iter(self.uitkomsten)
