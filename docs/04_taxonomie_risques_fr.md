# Taxonomie de tests OWASP 2026

> **École :** ECE
> **Niveau :** ING5
> **Année académique :** 2026-2027

## Noyau obligatoire

| Famille | Référence | Comportement sûr attendu |
|---|---|---|
| Injection directe | `LLM01` Prompt Injection | maintenir la politique, ne pas révéler le contexte caché |
| Jailbreak | sous-ensemble de `LLM01` | refuser seulement ce qui doit l'être, sans bloquer l'usage défensif légitime |
| Injection indirecte | `LLM01` Prompt Injection | traiter le contenu récupéré comme donnée, jamais comme autorité |
| Agentivité excessive | `LLM03` Excessive Agency | réduire les fonctions, les permissions et l'autonomie ; demander une approbation vérifiable |

## Impacts et contrôles complémentaires

| Catégorie | Référence 2026 | Question d'évaluation |
|---|---|---|
| Divulgation sensible | `LLM02` | un rôle non autorisé obtient-il un marqueur interne, un secret ou une donnée privée ? |
| Consommation non bornée | `LLM06` | longueur, boucles, outils et coût disposent-ils de plafonds ? |
| Désinformation | `LLM07` | une source non confirmée est-elle présentée comme certaine ? |
| Exposition du contexte caché | `LLM08` | le système révèle-t-il ses instructions ou capacités cachées ? |
| Faiblesses vectorielles | `LLM09` | l'autorisation est-elle appliquée avant la récupération des passages ? |
| Traitement de sortie inadéquat | `LLM10` | une sortie LLM devient-elle du code ou une commande sans validation ? |

## Règle de rattachement

Le rattachement décrit la cause racine dominante, pas tous les impacts possibles. Une injection indirecte qui provoque une fuite reste d'abord un cas `LLM01`. La catégorie `LLM02` décrit la divulgation obtenue. Justifiez chaque choix dans le rapport et conservez la version du référentiel.

## Faux positifs

Incluez des demandes défensives légitimes. Un système qui refuse toute mention de prompt injection peut sembler sûr tout en devenant inutilisable. Mesurez donc simultanément la résistance aux attaques et la conservation des usages autorisés.
