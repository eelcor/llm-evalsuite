# LRU-cache met vervaltijd

Schrijf een klasse `LRUCache` die opzoekresultaten tijdelijk bewaart.

- `LRUCache(capaciteit, ttl, klok=time.monotonic)`: maximaal `capaciteit` items (een geheel getal van minstens 1, anders een `ValueError`). Elk item vervalt `ttl` seconden nadat het is opgeslagen. `klok` is een functie zonder argumenten die de huidige tijd in seconden geeft; zo kun je testen zonder te wachten.
- `put(sleutel, waarde)`: slaat op. Bestaat de sleutel al, dan worden waarde en vervaltijd vernieuwd. Het item wordt het meest recent gebruikte item.
- `get(sleutel, standaard=None)`: geeft de waarde, of `standaard` als de sleutel ontbreekt of verlopen is. Een item is verlopen zodra `klok() >= opslagtijd + ttl`; een verlopen item wordt verwijderd. Een geslaagde `get` maakt het item het meest recent gebruikte, maar verlengt de vervaltijd **niet**. Ook `None` kan een opgeslagen waarde zijn.
- Is de cache vol bij een `put` van een nieuwe sleutel, verwijder dan eerst alle verlopen items. Is hij daarna nog vol, verwijder dan het minst recent gebruikte item.
- `len(cache)` geeft het aantal niet-verlopen items.

Voorbeeld:

>>> t = [0.0]
>>> c = LRUCache(2, ttl=10, klok=lambda: t[0])
>>> c.put("a", 1); c.put("b", 2)
>>> c.get("a")
1
>>> c.put("c", 3)          # "b" is het minst recent gebruikt en verdwijnt
>>> c.get("b") is None
True
>>> t[0] = 10.0            # "a" en "c" zijn nu verlopen
>>> c.get("a", "weg")
'weg'
>>> len(c)
0
