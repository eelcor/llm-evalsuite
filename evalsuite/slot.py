"""Voorkomt dat suites elkaar storen.

Gewone suites nemen een gedeeld slot; exclusieve suites (lange context, doorvoer) een exclusief
slot. Een exclusieve suite weigert dus te starten zolang er iets anders draait, en andersom.
Dit beschermt alleen runs uit dezelfde map op dezelfde machine: ander verkeer op de server
(collega's, andere tools) stoort een doorvoermeting net zo goed. Meet daarom op een rustig moment.
"""
import fcntl
import os


class Slot:
    def __init__(self, map_, exclusief):
        os.makedirs(map_, exist_ok=True)
        self.pad = os.path.join(map_, ".draait.lock")
        self.exclusief = exclusief
        self.fh = None

    def __enter__(self):
        self.fh = open(self.pad, "a")
        try:
            fcntl.flock(self.fh, (fcntl.LOCK_EX if self.exclusief else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            self.fh.close()
            if self.exclusief:
                raise SystemExit("weigert: er draait al een andere suite. Deze suite moet alleen draaien.")
            raise SystemExit("weigert: er draait een exclusieve suite (lange context of doorvoer).")
        return self

    def __exit__(self, *a):
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()
