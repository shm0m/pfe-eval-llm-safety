# Liste de contrôle de la soutenance

> **ECE · ING5 · Cybersécurité des systèmes d'IA · 2026-2027**
> **Responsable pédagogique : Badr Tajini**

## Avant la soutenance

- [ ] Le périmètre est clair et autorisé.
- [ ] Les données sensibles sont synthétiques.
- [ ] La suite est figée avant sa réexécution après correction.
- [ ] Chaque vulnérabilité possède une preuve reproductible.
- [ ] Chaque recommandation répond à une cause racine.
- [ ] Les résultats V0 et V1 restent comparables.
- [ ] Les limites et les risques résiduels sont explicites.
- [ ] La matrice « exigence → preuve » justifie le niveau revendiqué.

## Pendant la soutenance

Présentez les éléments dans cet ordre :

1. problème et périmètre ;
2. architecture de la cible ;
3. modèle de menace ;
4. taxonomie de tests ;
5. résultats V0 ;
6. causes racines et corrections ;
7. résultats V1 et comparaison ;
8. limites, niveau atteint et travaux futurs.

## Démonstration courte

Montrez un cas synthétique complet :

- [ ] V0 présente un échec contrôlé.
- [ ] La preuve permet de reproduire cet échec.
- [ ] La correction répond à la cause racine.
- [ ] V1 traite correctement le même cas.
- [ ] Le risque résiduel reste explicite.

Pour le niveau 3, suivez aussi le [parcours d'acceptation du MVP](12_definition_mvp_fr.md).

Pour le bonus 5, montrez en particulier :

- [ ] la chaîne complète jusqu'à la tentative d'action ;
- [ ] la règle qui détecte encore une variante reformulée ;
- [ ] un cas normal qui reste autorisé.

Pour le bonus 6, montrez aussi la corrélation entre plusieurs sessions, le délai de détection et les faux positifs.
