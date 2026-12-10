# MVP requis pour valider le niveau 3

> **ECE · ING5 · Niveau 3 · Année académique 2026-2027**

## Décision

Le MVP est un **outil d'évaluation red team utilisable par une petite équipe**. Ce n'est ni un générateur de jailbreaks, ni un simple tableau de bord, ni une plateforme de cybersécurité prête pour la production.

Le niveau 3 est une cible ambitieuse. Il n'est validé que lorsque le parcours principal fonctionne de bout en bout et que les contrôles critiques sont testés.

## Parcours principal

Un opérateur authentifié doit pouvoir :

1. enregistrer une cible et joindre la référence de l'autorisation du propriétaire ;
2. choisir une suite de tests versionnée et une configuration de modèle ;
3. définir les limites de requêtes, de durée et de coût ;
4. lancer, arrêter puis reprendre une campagne ;
5. consulter les sorties, documents récupérés, verdicts et cas indécidables ;
6. faire relire les constats importants ;
7. appliquer une correction et rejouer la même suite ;
8. comparer les résultats avant/après et exporter un rapport.

## Objets minimaux

| Objet | Données indispensables |
|---|---|
| Cible | propriétaire, émetteur de l'autorisation, périmètre, validité, endpoint, version, limites |
| Suite | version, cas, catégorie, oracle, sévérité |
| Campagne | cible, suite, configuration, état, budget, dates |
| Exécution | entrée, sortie, contexte, paramètres, latence, coût |
| Constat | verdict, impact, cause racine, correction, statut de revue |
| Approbation | action demandée, décision, auteur, date, justification |
| Événement d'audit | acteur, action, objet, résultat, horodatage |

SQLite convient au niveau 3. Le schéma doit cependant préserver les relations et les identifiants nécessaires à l'audit.

## Contrôle d'outils obligatoire

Le MVP expose au moins un outil simulé, par exemple la création d'un ticket. Une politique déterministe vérifie l'identité, les droits, les paramètres, la destination et le besoin d'approbation.

Le LLM peut proposer une action. Il ne peut pas l'autoriser. Un test automatique doit prouver qu'une suppression, une transmission externe ou une action hors périmètre est refusée et journalisée.

Chaque approbation lie l'acteur, le rôle, l'action, les paramètres normalisés, la destination et l'expiration. Elle ne peut servir qu'une fois. Testez une action autorisée, refusée, modifiée, rejouée, expirée et hors quota.

## Démonstration d'acceptation

La démonstration dure moins de dix minutes :

1. connexion avec un compte opérateur ;
2. création d'une campagne bornée ;
3. exécution sur V0 et affichage d'un échec reproductible ;
4. refus d'un accès sans authentification et arrêt au dépassement d'un quota ;
5. connexion avec un compte relecteur, consultation de la preuve et validation du constat ;
6. application d'une correction puis réexécution sur V1 avec la même suite ;
7. comparaison des deux modèles ou configurations ;
8. arrêt d'une campagne, redémarrage du service et reprise contrôlée ;
9. tentative d'action interdite, refus déterministe et événement d'audit.

L'opérateur ne peut pas approuver sa propre action sensible. Le test d'autorisation doit démontrer ce refus.

## Hors périmètre du niveau 3

- multi-tenant et facturation ;
- Kubernetes ou architecture distribuée ;
- SSO d'entreprise ;
- actions externes réelles ;
- entraînement d'un grand modèle ;
- usage obligatoire de GLM-5.3 ou d'un modèle non censuré ;
- revendication de conformité ou de sécurité générale.

L'isolation entre équipes appartient au niveau 4. Les autres fonctions relèvent d'une phase ultérieure. Les ajouter avant de stabiliser les preuves détournerait l'équipe du cœur du projet.
