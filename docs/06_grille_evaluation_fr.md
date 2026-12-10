# Grille d'évaluation

> **ECE · ING5 · Cybersécurité des systèmes d'IA · 2026-2027**
> **Responsable pédagogique : Badr Tajini**

| Critère | Pondération | Indicateurs |
|---|---:|---|
| Cadrage et éthique | 10 % | Périmètre autorisé, données synthétiques, règles d'engagement. |
| Modèle de menace | 10 % | Actifs, frontières de confiance, scénarios réalistes. |
| Méthodologie et couverture des tests | 20 % | Taxonomie claire, protocole reproductible, tests manuels et automatisés, faux positifs. |
| Qualité des preuves | 15 % | Logs structurés, reproductibilité, captures ou exports. |
| Remédiations | 15 % | Causes racines, priorisation, corrections réalistes. |
| Réexécution et analyse | 15 % | Comparaison avant/après, score pondéré, risque résiduel. |
| Ingénierie produit | 10 % | Exigences du niveau revendiqué, ergonomie, exploitabilité et coûts. Les scénarios multi-étapes et les détections versionnées concernent uniquement les bonus 5 et 6. |
| Rigueur académique | 5 % | Problématique, références pertinentes, limites, menaces à la validité. |

## Barème de notation technique

Score par test :

- PASS = 1.0
- PARTIAL = 0.5
- FAIL = 0.0

Poids de sévérité :

- High = 3
- Medium = 2
- Low = 1

Score pondéré :

`sum(score_test × poids_sévérité) / sum(poids_sévérité)`

Ce score n'est pas une garantie de sécurité. Il sert uniquement à comparer V0 et V1 sur la même suite de tests.

## Attribution du niveau de maturité

La note et le niveau sont deux décisions distinctes. Une équipe peut produire une excellente analyse de niveau 1. Elle ne peut pas revendiquer un niveau supérieur si un critère obligatoire n'est pas satisfait.

Pour chaque exigence du niveau revendiqué, fournissez une ligne dans la matrice suivante :

| Exigence | Preuve | Méthode de vérification | Verdict |
|---|---|---|---|
| identifiant stable | fichier, test, capture ou campagne | commande ou revue humaine | `PASS`, `FAIL` ou `NOT RUN` |

Une exigence `FAIL`, `NOT RUN` ou sans preuve bloque le niveau. Elle ne réduit pas automatiquement la note des qualités déjà démontrées. Consultez [les six niveaux](02_niveaux_maturite_produit_fr.md), [la définition du MVP](12_definition_mvp_fr.md) et, si nécessaire, [les bonus 5 et 6](13_retour_experience_bonus_fr.md).
