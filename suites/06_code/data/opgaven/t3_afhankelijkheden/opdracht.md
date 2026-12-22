# Taken sorteren op afhankelijkheden

Schrijf een functie `sorteer_taken(afhankelijkheden)` die een volgorde bepaalt waarin taken uitgevoerd kunnen worden.

- `afhankelijkheden` is een dict: taak → lijst taken die eerst klaar moeten zijn. Een taak die alleen in zo'n lijst voorkomt, is ook een taak (zonder eigen afhankelijkheden). Een taak kan dubbel in een lijst staan.
- Geef een lijst met alle taken, elk precies één keer, waarin elke taak na al haar afhankelijkheden komt.
- Zijn er meerdere taken tegelijk beschikbaar, kies dan steeds de kleinste volgens gewone stringvergelijking. Zo is de uitkomst eenduidig.
- Bevat de invoer een cyclus (ook een taak die van zichzelf afhangt), gooi dan een `ValueError`.
- De invoer kan groot zijn: tienduizenden taken en lange ketens.

Voorbeelden:

>>> sorteer_taken({"vergunning": ["aanvraag", "advies"], "advies": ["aanvraag"], "aanvraag": []})
['aanvraag', 'advies', 'vergunning']
>>> sorteer_taken({"d": ["a"], "c": ["b"], "b": [], "a": []})
['a', 'b', 'c', 'd']
>>> sorteer_taken({"x": ["y"], "y": ["x"]})
Traceback (most recent call last):
    ...
ValueError: ...
