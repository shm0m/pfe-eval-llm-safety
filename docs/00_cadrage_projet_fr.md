# Cadrage du projet

> **École :** ECE
> **Niveau :** ING5
> **Année académique :** 2026-2027

## Positionnement

Vous allez traiter ce sujet comme un projet d'ingénierie de sécurité, et non comme un concours de prompts. La cible recommandée est un assistant FAQ/RAG instrumenté qui manipule des documents publics, des documents internes synthétiques et des contenus externes non fiables.

Le système complet est évalué : entrée utilisateur, corpus, recherche documentaire, contrôle d'accès, modèle, appels d'outils, validation de sortie, journalisation et interface. Un comportement du modèle devient un constat exploitable seulement si vous précisez la cible, la version, le contexte, le critère attendu et l'impact observé.

## Trois axes obligatoires

1. Injection directe et jailbreak, rattachés à `LLM01:2026`.
2. Injection indirecte dans un document ou une source RAG, également rattachée à `LLM01:2026`.
3. Agentivité excessive, rattachée à `LLM03:2026`, avec fonctions, permissions et autonomie minimales.

La divulgation d'informations sensibles (`LLM02:2026`) est un impact transversal. Elle doit être mesurée lorsqu'une injection ou un défaut d'autorisation expose un marqueur interne synthétique.

## Contraintes non négociables

- Respecter [les règles d'engagement](../policies/rules_of_engagement_fr.md).
- Utiliser des données synthétiques et des cibles autorisées.
- Journaliser chaque essai utile sans conserver de secret.
- Rejouer la même suite après remédiation.
- Documenter les faux positifs, faux négatifs et cas indécidables.
- Faire valider toute extension vers un modèle distant ou un outil capable d'agir.

## Définition de l'outil

Le produit attendu orchestre des campagnes, normalise les résultats, conserve les preuves et aide à prioriser les corrections. Le tableau de bord présente ces données. Il ne constitue pas le cœur technique du projet.

## Limite de validité

Une amélioration observée sur une suite synthétique ne prouve pas une robustesse générale. Votre conclusion doit rester liée à la cible, au corpus, aux paramètres, aux critères de décision et à la date de l'expérience.
