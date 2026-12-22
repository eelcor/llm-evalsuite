# Voorbeelduitslagen

Deze map laat zien hoe een uitslag eruitziet. Elke uitslag is gemaakt met de **schijnserver** van de suite:
een nepmodel op de eigen machine dat vaste, vooraf geschreven antwoorden geeft. Er is geen echt taalmodel
gebruikt.

**De cijfers zeggen dus niets over echte modellen.** "voorbeeldmodel-a" en "voorbeeldmodel-b" zijn verzonnen
armen met bewust verschillende antwoorden, zodat je ziet hoe verschillen, meetfouten en waarschuwingen in een
uitslag verschijnen.

Per suite staan er:

- `voorbeeldmodel-a.md` en `voorbeeldmodel-b.md`: de leesbare uitslag per arm;
- `voorbeeldmodel-a.json` en `voorbeeldmodel-b.json`: dezelfde uitslag met alle details per opgave;
- `vergelijking.md`: de twee armen naast elkaar, zoals `python3 run.py vergelijk` die maakt.

Opnieuw maken (bijvoorbeeld na een wijziging in een suite):

```bash
python3 run.py voorbeelden
```
