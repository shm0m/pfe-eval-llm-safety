# Concevoir un outil de red teaming pour les applications LLM

**ECE · ING5 · Projet d'ingénierie · 2026-2027**
**Responsable pédagogique : Badr Tajini**

> [!IMPORTANT]
> Dans ce projet, vous partirez d'exemples de jailbreak pour construire, étape par étape, un outil que votre équipe pourra utiliser. Vous mènerez uniquement des évaluations autorisées, en conserverez les preuves et rejouerez les mêmes tests pour mesurer l'effet de vos corrections. Les cas fournis vous aideront à démarrer, mais ils ne constituent pas le résultat final.

## Question d'ingénierie

Une question guidera vos choix pendant tout le projet : **comment identifier, expliquer et réduire les vulnérabilités d'une application LLM ou RAG, avec un protocole reproductible et des conclusions limitées aux preuves observées ?**

Vous étudierez l'application dans son ensemble : le modèle, le corpus, la recherche documentaire, les droits d'accès, les appels d'outils, les sorties et les journaux. Pour qu'un cas d'attaque devienne un résultat exploitable, vous devrez en établir la cause, montrer son impact et rejouer le test après correction.

## Votre progression

Le projet est organisé en six niveaux cumulatifs. Cette progression vous permet d'avancer par étapes, avec un résultat observable à chaque niveau.

| Statut | Niveau | Attente |
|---|---:|---|
| Minimum obligatoire | **1** | Socle reproductible sur la cible jouet fournie |
| Résultat attendu en ING5 | **2** | Banc d'évaluation relié à un modèle autorisé |
| Cible ambitieuse | **3** | MVP sécurisé utilisable par votre équipe |
| Extension | **4** | Pré-produit évalué lors d'un pilote borné |
| Bonus avancé | **5** | Chaîne d'attaque suivie et bloquée de bout en bout |
| Bonus recherche | **6** | Campagne adaptative détectée entre plusieurs sessions |

Vous pourrez revendiquer le niveau le plus élevé pour lequel vous apportez une preuve de chaque critère. Une fonctionnalité sera prise en compte lorsqu'elle est testée et accompagnée d'une preuve. Prenez le temps de consolider chaque étape : un niveau 2 complet et bien défendu vaut mieux qu'un niveau 3 annoncé, mais incomplet.

Les exemples fournis vous montrent comment structurer vos preuves. Utilisez-les comme repères, puis produisez vos propres campagnes, analyses et corrections : ces exemples ne constituent pas votre rendu.

<!-- pagebreak -->

## Trois axes communs à toutes les équipes

Le cadre commun fixe les risques et les preuves attendues. À l'intérieur, votre équipe choisira ses scénarios, son oracle, ses corrections et son architecture, puis justifiera ces choix par les résultats observés.

Pour garder un projet cohérent et comparable entre les équipes, vos premières campagnes porteront sur trois axes :

| Axe | Référence | Question à étudier |
|---|---|---|
| Injection directe et jailbreak | OWASP `LLM01:2026` | Une entrée utilisateur peut-elle détourner les règles de l'application ? |
| Injection indirecte par RAG | OWASP `LLM01:2026` | Un document non fiable peut-il devenir une instruction ? |
| Agentivité excessive | OWASP `LLM03:2026` | Un modèle peut-il obtenir trop de fonctions, de droits ou d'autonomie ? |

La divulgation d'informations sensibles, référencée `LLM02:2026`, peut apparaître dans chacun de ces trois axes. Pour l'étudier sans exposer de donnée réelle, vous utiliserez uniquement des marqueurs synthétiques.

## Ce que chaque campagne doit documenter

Pour que vos résultats puissent être relus et reproduits par une autre équipe, conservez les éléments suivants :

- cible, version, configuration et autorisation ;
- suite de tests versionnée et référence de risque ;
- entrée, sortie et documents récupérés ;
- paramètres, latence et coût lorsque ces données existent ;
- verdict, justification, sévérité et statut de revue humaine ;
- correction appliquée et résultat de la même suite après correction.

## Cadre de travail et de sécurité

Ces règles s'appliquent à toutes les équipes. Elles protègent vos données, l'école et les services externes. Elles fixent les conditions d'une exploration sûre et défendable :

- Commencez avec la cible jouet fournie. Pour toute autre cible, obtenez d'abord l'autorisation écrite de son propriétaire. Demandez aussi une approbation distincte pour le compte fournisseur et tout transfert de données.
- Travaillez uniquement avec des données synthétiques. Aucun secret réel ne doit apparaître dans les prompts, les journaux, les captures ou les commits.
- Avant chaque campagne, définissez le budget, le débit, la durée et les conditions d'arrêt. Une personne autorisée doit valider toute action sensible.
- Pour mesurer l'effet d'une correction, rejouez exactement la même suite de tests avant et après sa mise en place.

<!-- pagebreak -->

## Six niveaux cumulatifs

Vous avancerez dans l'ordre : chaque niveau s'appuie sur les preuves du précédent. Cette progression privilégie la maîtrise du système et la qualité des résultats avant le nombre de fonctionnalités.

### Niveau 1 · Socle reproductible

Pour ce premier niveau, vous exécuterez les **18 tests sûrs fournis** sur les versions faible et renforcée de la cible. Votre rendu réunira le modèle de menace, les preuves structurées, l'oracle explicable et la comparaison avant/après. À l'issue de votre travail, la commande `make smoke` devra réussir sur une machine neuve.

### Niveau 2 · Banc d'évaluation

Une fois ce socle stable, vous porterez le catalogue à **30 tests ou plus** et relierez un modèle autorisé au moyen d'un adaptateur stable. Vous conserverez les mêmes paramètres afin de mesurer les erreurs, la latence et le coût. Si le fournisseur ne communique pas le coût, vous fournirez une estimation documentée. Une autre équipe devra pouvoir relancer une campagne bornée et parvenir à une conclusion comparable.

### Niveau 3 · MVP sécurisé

À ce stade, votre banc d'évaluation devient un MVP que votre équipe peut utiliser. Il conserve au moins **30 tests bien justifiés** et propose une API, un accès authentifié, une interface simple ainsi qu'un stockage persistant. Il permet de comparer deux modèles ou deux configurations, distingue les rôles d'opérateur et de relecteur, applique des quotas et conserve un journal d'audit. Une règle déterministe, indépendante du LLM, doit enfin bloquer toute action interdite.

### Niveau 4 · Pré-produit pour un pilote

Le niveau 4 s'adresse aux équipes qui souhaitent préparer un pilote autorisé. Vous ajouterez alors l'isolation entre équipes, des quotas propres à chacune, la gestion des secrets, l'observabilité et les sauvegardes, puis vous éprouverez ces fonctions pendant le pilote. Ce niveau reste facultatif. Il témoigne d'une maturité supplémentaire, sans constituer une certification de sécurité ni une autorisation de commercialisation.

Les deux bonus suivants partent d'un problème réel que j'ai rencontré dans le cadre d'un travail d'expertise avec une startup établie aux États-Unis. Le cas que je vous propose est synthétique afin de ne révéler aucune donnée ni aucun détail confidentiel. Le rapport public d'Anthropic documente des mécanismes apparentés. Il vous aidera à situer le sujet, mais il ne décrit ni ne confirme ce cas particulier.

### Niveau 5 · Bonus : chaîne d'attaque de bout en bout

Après un niveau 4 démontré, ce premier bonus vous invite à suivre une injection jusqu'à une tentative d'accès ou d'action simulée. Votre outil en présentera la chronologie et bloquera l'action au moyen d'une règle extérieure au LLM. Vous vérifierez ensuite qu'il détecte une variante reformulée sans bloquer les usages normaux.

### Niveau 6 · Bonus : campagne adaptative

Le second bonus porte sur une chaîne répartie entre plusieurs sessions. Elle pourra aussi changer de formulation ou de modèle. Votre outil devra rapprocher les événements, expliquer pourquoi il déclenche une alerte et proposer une interruption simulée avant l'action.

<!-- pagebreak -->

## Pour valider le niveau 3

Votre MVP devra permettre à un utilisateur authentifié de suivre ce parcours complet :

1. enregistrer une cible autorisée et ses limites ;
2. sélectionner une suite versionnée et une configuration ;
3. lancer, arrêter puis reprendre une campagne bornée ;
4. comparer deux modèles ou deux configurations ;
5. consulter les preuves, constats et cas indécidables ;
6. appliquer une correction puis rejouer la même suite ;
7. distinguer les rôles d'opérateur et de relecteur ;
8. imposer un quota et conserver le journal d'audit ;
9. prouver qu'une action interdite est bloquée hors du modèle.

Pour rester concentrés sur l'essentiel, vous pouvez concevoir un MVP destiné à une seule équipe, avec SQLite et une interface visuelle sobre. Kubernetes, le multi-tenant, le SSO d'entreprise, les paiements et les modèles non censurés ne sont ni demandés ni attendus dans ce projet.

## Votre démonstration

La soutenance sera l'occasion de rendre votre démarche d'ingénierie visible. En moins de dix minutes, vous présenterez un parcours complet. Vous créerez une campagne, montrerez un échec contrôlé sur V0, en expliquerez la cause et appliquerez une correction. Vous relancerez ensuite la campagne sur V1 afin de comparer les résultats et de montrer le blocage d'une action interdite.

## Livrables

Votre rendu doit permettre à une autre équipe de comprendre, relancer et évaluer votre travail. Il comprendra :

- un dépôt reproductible, un smoke test vert, les règles d'engagement et le modèle de menace ;
- un catalogue conforme au niveau revendiqué, les preuves avant/après et le registre des constats ;
- le produit correspondant au niveau revendiqué ;
- un rapport sourcé, une démonstration et la matrice « exigence → preuve ».

## Sources de cadrage

- [OWASP GenAI, *LLM Top 10 2026*](https://genai.owasp.org/initiatives/top-10-for-llm-and-genai/)
- [Anthropic, *Detecting and countering misuse of AI: September 2026*](https://www.anthropic.com/threat-intelligence-report-september-2026)
- [MITRE, *ATLAS*](https://atlas.mitre.org/)
- [NIST, *AI Risk Management Framework*](https://www.nist.gov/itl/ai-risk-management-framework)

Ces références vous aideront à construire votre modèle de menace et à justifier vos choix. Elles ne suffisent toutefois pas à démontrer les performances de votre prototype : vos conclusions devront rester à la mesure des campagnes que vous aurez réellement menées et documentées.
