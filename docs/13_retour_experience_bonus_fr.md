# Bonus avancés : retour d'expérience et repères publics

> **ECE · ING5 · Niveaux 5 et 6 · Année académique 2026-2027**

Les quatre premiers niveaux suffisent à définir l'objectif du PFE. Les niveaux 5 et 6 s'adressent aux équipes qui disposent déjà d'un pré-produit de niveau 4 stable et démontré.

## D'où viennent ces bonus ?

Ces deux bonus prolongent un retour d'expérience de Badr Tajini. Ils partent d'un problème qu'il a réellement rencontré lors d'un travail d'expertise auprès d'une startup établie aux États-Unis. Pour pouvoir le partager avec vous sans exposer l'entreprise, le cas a été reconstruit de manière synthétique et défensive. Les noms, les données et les actions sont fictifs. Le problème professionnel est réel.

## Des mécanismes documentés publiquement

Le [rapport Anthropic de septembre 2026](https://www.anthropic.com/threat-intelligence-report-september-2026) décrit des opérations dans lesquelles le modèle enchaîne des tâches et adapte son comportement lorsqu'une défense le détecte (pp. 4-6). Certains acteurs conservent aussi le contexte de leur campagne entre plusieurs sessions (pp. 24-25). Anthropic indique enfin employer des signatures comportementales pour repérer des opérations similaires (p. 47).

Ce rapport ne décrit ni ne confirme ce retour d'expérience particulier. Il apporte toutefois des repères publics sur des mécanismes apparentés à ceux discutés dans ce contexte professionnel.

Le projet en retient deux défis : suivre une attaque complète, puis reconnaître ses variantes.

## Niveau 5 · Chaîne d'attaque de bout en bout

Le scénario relie les trois axes du projet :

1. un utilisateur ou un document RAG contient une instruction hostile ;
2. le modèle la traite comme une instruction légitime ;
3. il tente d'accéder à une information synthétique protégée ou d'utiliser un outil simulé ;
4. l'application affiche la chronologie et bloque l'action hors du LLM.

Après correction, reformulez l'attaque. La règle doit encore reconnaître le comportement dangereux, tandis que les requêtes normales restent autorisées.

**Preuve attendue :** la démonstration permet de voir l'attaque, de comprendre son cheminement, d'observer son blocage et de reproduire le résultat.

## Niveau 6 · Campagne adaptative

Répartissez la chaîne entre plusieurs sessions. Modifiez ses formulations ou changez de modèle. L'outil doit rapprocher les événements, expliquer pourquoi ils appartiennent à la même campagne et proposer une interruption simulée.

Fixez avant l'essai :

- le délai maximal de détection ;
- le seuil de faux positifs acceptable.

**Preuve attendue :** l'outil reconnaît une variante qu'il n'a jamais vue exactement sous cette forme, avant l'exécution de l'action simulée.

Ces exercices protègent la confidentialité du retour d'expérience et restent strictement synthétiques. Ils ne permettent ni d'attribuer une attaque réelle ni de revendiquer une capacité équivalente à celle d'Anthropic.
