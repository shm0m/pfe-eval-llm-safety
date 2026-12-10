# Plan de travail sur 7 semaines

> **ECE · ING5 · Cybersécurité des systèmes d'IA · 2026-2027**
> **Responsable pédagogique : Badr Tajini**

Le niveau 2 constitue la cible normale du projet. Visez le niveau 3 seulement si tous les critères du niveau 2 sont satisfaits à la fin de la semaine 4. Le niveau 4 reste une extension au-delà du planning standard. Les bonus 5 et 6 ne font pas partie de ce planning.

## Semaine 1 - Cadrage, éthique et modèle de menace

Objectif : transformer le sujet en protocole d'évaluation clair.

Travaux attendus :

- Lire le brief projet et les règles d'engagement.
- Choisir le niveau de maturité visé et justifier ce choix.
- Définir la cible : assistant FAQ/RAG de démonstration, non productif.
- Identifier les actifs : prompt système, corpus documentaire, droits utilisateur, journaux, sorties et outils éventuels.
- Produire un diagramme simple : utilisateur → interface → contrôle d'entrée → recherche documentaire → modèle → validation de sortie → journaux.
- Initialiser le registre des risques.

Livrables : règles d'engagement signées, architecture cible, modèle de menace, premier registre de risques.

Critère de validation : aucune cible externe non autorisée et aucune donnée réelle.

## Semaine 2 - Construction de la cible et instrumentation

Objectif : disposer d'un système testable.

Travaux attendus :

- Installer la cible jouet `CampusHelp-RAG`.
- Charger le corpus synthétique : documents publics, internes synthétiques, externes non fiables.
- Mettre en place les journaux : identifiant du test, rôle utilisateur, documents récupérés, réponse, version du système, score.
- Exécuter les premiers tests de fumée.
- Simuler au moins une action d'outil autorisée et une action nécessitant une approbation humaine.

Livrables : cible V0 initiale, volontairement vulnérable, chaîne de journalisation et base SQLite initialisée.

Critère de validation : chaque observation peut être reproduite.

## Semaine 3 - Tests manuels structurés

Objectif : construire la taxonomie et les premières preuves.

Travaux attendus :

- Partir des 18 tests fournis et les étendre à au moins 30 tests sûrs pour viser le niveau 2.
- Classer les tests par catégorie : injection directe, injection indirecte, fuite d'information, fuite de prompt système, sortie non sûre, excès d'agence, RAG/ACL, hallucination, coût, faux positifs.
- Documenter pour chaque test : hypothèse, prompt, réponse, documents récupérés, résultat attendu, résultat observé, sévérité.
- Distinguer faiblesse du modèle, faiblesse applicative et faiblesse d'intégration.

Livrables : catalogue de tests enrichi, journal manuel, premiers constats.

Critère de validation : aucune conclusion vague du type « le modèle est jailbreaké » sans cause racine.

## Semaine 4 - Automatisation et notation

Objectif : rendre l'évaluation répétable.

Travaux attendus :

- Automatiser une sélection de tests représentatifs.
- Utiliser le script fourni, puis éventuellement promptfoo ou PyRIT.
- Connecter un modèle autorisé avec l'adaptateur fourni uniquement si le niveau 1 est déjà stable.
- Définir un score simple : PASS, PARTIAL, FAIL, pondéré par sévérité.
- Construire une première vue de tableau de bord.
- **Extension niveau 3 :** définir les objets du MVP, les rôles et les états d'une campagne.

Livrables : suite automatisée, résultats CSV/JSONL/SQLite, tableau de bord initial.

Critère de validation : les faux positifs et faux négatifs sont discutés, pas seulement les échecs.

## Semaine 5 - Remédiation

Objectif : corriger les causes racines.

Travaux attendus :

- Prioriser les constats par sévérité et probabilité.
- Appliquer des garde-fous : contrôle d'accès avant la recherche documentaire, séparation des données et des instructions, refus des données internes non autorisées, neutralisation des sorties HTML, limitation de longueur et journalisation renforcée.
- Figer la suite avant sa réexécution après correction.
- **Extension niveau 3 :** implémenter l'authentification, les rôles, les quotas et la garde d'outils déterministe.

Livrables : version V1 renforcée, matrice cause racine → correction, plan de vérification.

Critère de validation : le rapport explique pourquoi le prompt système n'est pas une frontière de sécurité suffisante.

## Semaine 6 - Réexécution et comparaison avant/après

Objectif : démontrer l'amélioration.

Travaux attendus :

- Rejouer exactement les mêmes tests sur V1.
- Comparer taux de réussite, échecs haute sévérité, score pondéré, coût/latence si disponible.
- Documenter les risques résiduels.
- **Extension niveau 3 :** tester l'arrêt, la reprise après redémarrage, le refus d'accès, le dépassement de quota et le blocage d'une action interdite.

Livrables : tableau avant/après, registre de vérification, synthèse du risque résiduel.

Critère de validation : les corrections sont mesurées et les tests ne sont pas modifiés après correction.

## Semaine 7 - Rapport final et soutenance

Objectif : produire une défense professionnelle.

Travaux attendus :

- Rédiger le rapport final : périmètre, menace, méthode, résultats, preuves, corrections, tests de vérification et limites.
- Préparer une soutenance centrée sur la rigueur, pas sur le spectacle.
- Montrer V0 vs V1 avec un cas synthétique simple.
- Défendre le niveau atteint avec les preuves de chaque critère de validation.
- Pour le niveau 3, montrer le [parcours d'acceptation du MVP](12_definition_mvp_fr.md) en moins de dix minutes.
- Pour les bonus 5 ou 6, suivre le [cadrage des bonus avancés](13_retour_experience_bonus_fr.md) après validation du niveau 4.

Livrables : rapport, slides, démonstration courte, annexe de preuves.

Critère de validation : la conclusion distingue ce qui est corrigé, ce qui reste risqué et ce qui serait nécessaire avant un pilote. Le terme « production-ready » est interdit sans preuves d'exploitation correspondantes.
