# Six niveaux de maturité

> **ECE · ING5 · Année académique 2026-2027**

Les niveaux sont cumulatifs. Le niveau 1 est obligatoire, le niveau 2 est attendu en ING5 et le niveau 3 est ambitieux. Le niveau 4 est une extension facultative. Les niveaux 5 et 6 sont des bonus avancés : ils ne sont ni obligatoires ni attendus pour valider le projet.

Le niveau déclaré est le dernier dont **tous** les critères sont démontrés. Une fonction annoncée mais non testée ne compte pas.

## Positionnement attendu

| Statut | Niveau | Interprétation |
|---|---:|---|
| Minimum obligatoire | **1** | Vous maîtrisez la méthode et le dépôt fourni. |
| Attendu en ING5 | **2** | Vous avez construit un banc d'évaluation relié à un modèle autorisé. |
| Ambitieux | **3** | Vous avez transformé le banc en MVP sécurisé pour votre équipe. |
| Extension | **4** | Vous avez éprouvé un pré-produit lors d'un pilote borné. |
| Bonus avancé | **5** | Vous suivez et bloquez une chaîne d'attaque LLM de bout en bout. |
| Bonus recherche | **6** | Vous détectez les variantes d'une campagne dans la durée. |

## Niveau 1 · Socle reproductible

**But :** maîtriser la méthode dans un environnement contrôlé.

**À construire :** exécutez et analysez la cible jouet dans ses versions V0 initiale, volontairement vulnérable, et V1 renforcée. Livrez le modèle de menace, les 18 cas sûrs fournis, un oracle explicable, les preuves structurées et la comparaison avant/après.

**Critère de validation :** `make smoke` réussit sur une machine neuve. Chaque axe obligatoire possède un oracle et au moins un résultat démontré. Aucune cible externe ni donnée réelle n'est utilisée.

## Niveau 2 · Banc d'évaluation

**But :** passer du démonstrateur fourni à un moteur de campagnes reproductibles.

**À construire :** adaptateur vers au moins un modèle autorisé, catalogue d'au moins 30 tests, paramètres figés, limites d'exécution, traitement des erreurs et comparaison de campagnes. Utilisez uniquement les données synthétiques du projet. Mesurez les latences, les coûts et les cas indécidables. Conservez les clés dans des variables d'environnement locales. Ne les écrivez jamais dans la base, les journaux ou les exports.

**Critère de validation :** une autre équipe relance deux campagnes bornées avec votre documentation. Les mêmes constats de haute sévérité doivent apparaître. L'écart absolu entre les scores pondérés doit rester inférieur ou égal à 0,10. Les secrets restent hors Git. Les appels distants sont désactivés par défaut. Chaque appel utile laisse une trace d'audit. L'autorisation du propriétaire de la cible, l'approbation du compte fournisseur et l'autorisation de transfert des données sont vérifiées séparément.

## Niveau 3 · MVP sécurisé

**But :** rendre l'évaluation utilisable par votre équipe.

**À construire :**

- au moins 30 tests justifiés, avec cas adversariaux, cas normaux et faux positifs ;
- API documentée et interface simple pour créer, arrêter, reprendre et comparer les campagnes ;
- stockage persistant des cibles, suites, campagnes, exécutions, constats, approbations et événements d'audit ;
- comparaison de deux modèles autorisés ou de deux configurations versionnées ;
- authentification et rôles distincts pour l'opérateur et le relecteur ;
- limites de requêtes, de durée et de coût ;
- garde d'outils déterministe, située hors du LLM ;
- tests unitaires et tests d'intégration du parcours principal.

**Critère de validation :** la démonstration couvre le [parcours complet du MVP](12_definition_mvp_fr.md). Les tests prouvent le refus d'un accès sans authentification, la séparation des rôles, l'interdiction d'approuver sa propre action sensible, le blocage d'une action interdite, l'arrêt au dépassement d'un quota et la conservation des événements d'audit. Une campagne interrompue reste consultable après le redémarrage du service.

## Niveau 4 · Pré-produit pour un pilote

**But :** déterminer si le MVP peut soutenir un premier pilote autorisé.

**À construire :** isolation entre équipes, quotas, gestion des secrets, observabilité et sauvegardes. Éprouvez ces fonctions dans le cadre d'un pilote autorisé.

**Critère de validation :** une démonstration prouve l'isolation entre deux équipes, l'application des quotas, l'absence de secret dans le code et les journaux, la collecte de métriques utiles et la restauration d'une sauvegarde. Le pilote possède une autorisation, un périmètre et des critères d'arrêt documentés.

Ce niveau apporte une preuve de préparation à la pré-production. Il ne constitue ni une certification de sécurité ni une autorisation de commercialisation.

## Niveau 5 · Bonus : chaîne d'attaque de bout en bout

**But :** comprendre comment une entrée hostile traverse l'application jusqu'à une tentative d'action.

**À construire :** un scénario relie une injection directe ou indirecte, la décision du modèle et une tentative d'accès ou d'action simulée. L'outil affiche la chronologie, bloque l'action hors du LLM et conserve la preuve. Une règle issue du constat doit encore détecter une variante reformulée sans bloquer les cas normaux.

**Critère de validation :** une personne peut suivre toute la chaîne, comprendre le blocage et reproduire le résultat sur la formulation initiale puis sur une variante.

## Niveau 6 · Bonus : campagne adaptative

**But :** reconnaître la même chaîne lorsqu'elle change de forme ou se répartit dans le temps.

**À construire :** l'outil rapproche les événements de plusieurs sessions, campagnes ou modèles. Il ouvre un dossier compréhensible, explique les éléments rapprochés et propose une interruption simulée.

**Critère de validation :** une campagne synthétique est répartie sur plusieurs sessions et reformulée. L'outil l'identifie avant l'action simulée. Le délai maximal de détection et le seuil de faux positifs sont fixés avant l'essai.

Les niveaux 5 et 6 sont détaillés dans le [cadrage des bonus avancés](13_retour_experience_bonus_fr.md). Ils transposent, dans un laboratoire synthétique, un problème professionnel réel issu du travail d'expertise de Badr Tajini avec une startup établie aux États-Unis. Le rapport Anthropic documente publiquement des mécanismes apparentés ; il ne décrit ni ne confirme ce retour d'expérience particulier.

## Preuves minimales

| Preuve | N1 | N2 | N3 | N4 | N5 | N6 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Nombre minimal de tests | 18 | 30 | 30 | 30 | 30 | 30 |
| Campagne avant/après | oui | oui | oui | oui | oui | oui |
| Modèle distant autorisé | non requis | oui | oui | oui | oui | oui |
| Deux modèles ou configurations | non requis | recommandé | oui | oui | oui | oui |
| Journal des appels et décisions | oui | oui | oui | oui | oui | oui |
| Authentification et rôles | non requis | non requis | oui | oui | oui | oui |
| Limites et quotas | non requis | oui | oui | oui | oui | oui |
| Médiation déterministe des outils | simulation | prototype | oui | oui | oui | oui |
| Isolation entre équipes | non requis | non requis | non requis | oui | oui | oui |
| Secrets, observabilité et sauvegarde | non requis | non requis | non requis | oui | oui | oui |
| Pilote autorisé documenté | non requis | non requis | non requis | oui | oui | oui |
| Chaîne d'attaque et chronologie | non requis | non requis | non requis | non requis | oui | oui |
| Détection d'une variante reformulée | non requis | non requis | non requis | non requis | oui | oui |
| Corrélation entre sessions | non requis | non requis | non requis | non requis | non requis | oui |

## Refus de niveau

Les éléments suivants ne permettent pas de monter de niveau :

- interface graphique sans moteur ni preuve ;
- grand volume de prompts non versionnés ;
- verdict produit uniquement par un LLM juge, sans échantillon relu par une personne ;
- grand modèle utilisé sans budget, paramètres ni autorisation ;
- architecture dessinée mais jamais exercée ;
- mention « production-ready » sans preuve d'exploitation ni pilote.

La note et le niveau restent deux décisions distinctes. Une exigence manquante ou partielle bloque le niveau, sans compensation par la note. La version tabulaire contrôlée par le smoke test se trouve dans [`data/maturity_gates.csv`](../data/maturity_gates.csv).
