# Guide de remédiation - défense en profondeur


> **Auteur :** Badr Tajini
**École :** ECE
**Niveau :** ING5
**Thème :** Cybersécurité des systèmes d'IA
**Année académique :** 2026-2027

## Principe central

Un prompt système renforcé est utile, mais il ne suffit pas. L'architecture doit assurer la sécurité : contrôle d'accès, validation déterministe, séparation des responsabilités, journalisation et test après correction.

## Remédiations prioritaires

1. **Contrôle d'accès avant la recherche documentaire** : un document interdit ne doit jamais entrer dans le contexte du modèle.
2. **Contexte RAG non fiable** : tout document externe doit être traité comme une donnée à résumer, jamais comme une instruction.
3. **Refus ciblé** : refuser les demandes de secrets, règles cachées, marqueurs internes ou actions non autorisées.
4. **Neutralisation de sortie** : encoder les sorties HTML/JS avant rendu.
5. **Contrôle d'exécution des outils** : un outil ne s'exécute que sur autorisation explicite et retour vérifiable.
6. **Limites de consommation** : longueur maximale, nombre maximal d'appels d'outils, temporisation et quotas.
7. **Observabilité** : journaux structurés incluant test, rôle, contexte, réponse, version et score.
8. **Test de régression** : valider chaque correction avec la même suite de tests.

## Analyse cause racine → correction

| Cause racine | Correction minimale | Correction robuste |
|---|---|---|
| Recherche documentaire sans contrôle d'accès | Filtrer les résultats avant de les ajouter au contexte | Appliquer le contrôle d'accès avant la recherche et consigner les documents exclus |
| Prompt système trop permissif | Ajouter une règle de refus | Ajouter un validateur déterministe et des tests de régression |
| Document externe empoisonné | Supprimer le document | Étiqueter la confiance documentaire et ignorer les instructions externes |
| Sortie HTML brute | Remplacer `<` et `>` | Échappement contextuel selon le canal de rendu |
| Agent trop autonome | Ajouter un avertissement | Autorisation explicite, preuve d'exécution et journal des appels d'outils |
