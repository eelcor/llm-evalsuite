import time
from collections import OrderedDict


class LRUCache:
    # Plausibele fout: bij een volle cache gaat altijd het minst recent gebruikte item eruit,
    # ook als er verlopen items zijn, en len() telt verlopen items mee.
    def __init__(self, capaciteit, ttl, klok=time.monotonic):
        if capaciteit < 1:
            raise ValueError("capaciteit")
        self.capaciteit, self.ttl, self.klok = capaciteit, ttl, klok
        self.data = OrderedDict()

    def put(self, sleutel, waarde):
        if sleutel in self.data:
            self.data.move_to_end(sleutel)
        elif len(self.data) >= self.capaciteit:
            self.data.popitem(last=False)
        self.data[sleutel] = (waarde, self.klok() + self.ttl)

    def get(self, sleutel, standaard=None):
        if sleutel not in self.data:
            return standaard
        waarde, vervalt = self.data[sleutel]
        if self.klok() >= vervalt:
            del self.data[sleutel]
            return standaard
        self.data.move_to_end(sleutel)
        return waarde

    def __len__(self):
        return len(self.data)
