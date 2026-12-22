# Opdracht: volgende ophaaldag

In `afvalkalender.py` staat de afvalkalender van de fictieve gemeente Voorbeeldstad. Voeg aan die module een functie toe:

    volgende_ophaling(wijk, soort, vanaf, feestdagen=())

die de eerstvolgende ophaaldatum (een `datetime.date`) geeft op of na de datum `vanaf`.

- De gewone ophaaldagen volgen uit `SCHEMA` (zie ook `ophaaldagen`).
- Valt een gewone ophaaldag op een datum in `feestdagen`, dan schuift die ophaling naar de eerstvolgende dag die geen zondag en geen feestdag is.
- Bij een verschoven ophaling telt de verschoven datum: ligt `vanaf` na de gewone dag maar op of vóór de verschoven dag, dan is de verschoven dag het antwoord.
- Een onbekende wijk of afvalsoort geeft een `KeyError`.

In `test_afvalkalender.py` staan al twee tests voor de nieuwe functie. Draai de tests met `run_tests`. Er zijn ook verborgen tests. Roep `finish` aan als je klaar bent.
