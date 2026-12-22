import time
from collections import OrderedDict


class LRUCache:
    """LRU-cache met een vaste vervaltijd per item (vanaf het moment van opslaan)."""

    def __init__(self, capaciteit, ttl, klok=time.monotonic):
        if not isinstance(capaciteit, int) or isinstance(capaciteit, bool) or capaciteit < 1:
            raise ValueError("capaciteit moet een geheel getal van minstens 1 zijn")
        self.capaciteit = capaciteit
        self.ttl = ttl
        self.klok = klok
        self._items = OrderedDict()  # sleutel -> (waarde, vervalt_op); oudste gebruik vooraan

    def _ruim_verlopen_op(self, nu):
        for sleutel in [s for s, (_, vervalt) in self._items.items() if nu >= vervalt]:
            del self._items[sleutel]

    def put(self, sleutel, waarde):
        nu = self.klok()
        if sleutel in self._items:
            self._items[sleutel] = (waarde, nu + self.ttl)
            self._items.move_to_end(sleutel)
            return
        if len(self._items) >= self.capaciteit:
            self._ruim_verlopen_op(nu)
            if len(self._items) >= self.capaciteit:
                self._items.popitem(last=False)
        self._items[sleutel] = (waarde, nu + self.ttl)

    def get(self, sleutel, standaard=None):
        if sleutel not in self._items:
            return standaard
        waarde, vervalt = self._items[sleutel]
        if self.klok() >= vervalt:
            del self._items[sleutel]
            return standaard
        self._items.move_to_end(sleutel)
        return waarde

    def __len__(self):
        nu = self.klok()
        return sum(1 for _, vervalt in self._items.values() if nu < vervalt)
