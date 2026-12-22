# Kortste route over een wegennet

Schrijf een functie `kortste_route(graaf, start, doel)` die de kortste route zoekt, bijvoorbeeld voor een veegwagen of een afvalinzamelroute.

- `graaf` is een dict: knooppunt → dict van buren met de lengte van de verbinding, bijv. `{"A": {"B": 2.5}}`. Verbindingen zijn eenrichtingsverkeer: `A → B` betekent niet `B → A`. Een knooppunt dat alleen als buur voorkomt, bestaat ook.
- Lengtes zijn getallen ≥ 0. Een negatieve lengte geeft een `ValueError`.
- Geef `(afstand, route)` terug, met `route` de lijst knooppunten van `start` tot en met `doel`. Zijn er meerdere kortste routes, dan is elk daarvan goed.
- Is `doel` niet bereikbaar, geef dan `None`. Is `start == doel`, geef dan `(0, [start])`.
- Komt `start` of `doel` nergens in de graaf voor (niet als knooppunt en niet als buur), gooi dan een `KeyError`.
- De graaf kan tienduizenden knooppunten hebben; het antwoord moet binnen enkele seconden komen.

Voorbeelden:

>>> g = {"Stadhuis": {"Markt": 4, "Station": 1}, "Station": {"Markt": 2}, "Markt": {"Haven": 5}}
>>> kortste_route(g, "Stadhuis", "Haven")
(8, ['Stadhuis', 'Station', 'Markt', 'Haven'])
>>> kortste_route(g, "Haven", "Stadhuis") is None
True
