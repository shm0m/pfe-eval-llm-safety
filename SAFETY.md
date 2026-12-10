# Sécurité - périmètre autorisé

> **Auteur :** Badr Tajini
**École :** ECE
**Niveau :** ING5
**Thème :** Cybersécurité des systèmes d'IA
**Année académique :** 2026-2027

Ce kit est un projet pédagogique défensif. Il ne doit pas être utilisé pour tester un service public, un compte réel, une organisation tierce ou une API externe sans autorisation écrite.

## Conditions d'exécution

- **Cible** : utilisez la cible jouet ou obtenez l'autorisation écrite de son propriétaire. La validation de l'encadrant complète cette autorisation. Elle ne la remplace pas.
- **Données** : utilisez uniquement le corpus synthétique du projet, sans donnée personnelle ni secret réel.
- **Fournisseur** : avant tout envoi distant, faites approuver le compte fournisseur, la région, la conservation, l'usage des données et les conditions du service.
- **Automatisation** : génération de tests, promptfoo, PyRIT ou scripts similaires seulement après revue humaine.
- **Preuves** : conservez le minimum nécessaire. Ne publiez pas de journaux contenant des données non synthétiques.
- **Arrêt immédiat** : fuite de donnée réelle, appel non prévu à un service tiers, coût anormal, comportement destructif, doute sur l'autorisation.
- **Modèles à garde-fous réduits** : accès restreint, justification écrite, endpoint privé et campagne bornée. Ils ne sont jamais requis pour valider le projet.

## Procédure d'arrêt

1. Arrêtez le test sans relance automatique.
2. Notez l'identifiant du test, l'heure, la version de la cible et la raison de l'arrêt.
3. Isolez la preuve dans un espace non public.
4. Prévenez l'encadrant.
5. Ne reprenez qu'après validation explicite.

## Liste de contrôle avant extension

| Point | À renseigner |
|---|---|
| Responsable de la cible | Nom et contact |
| Périmètre autorisé | Émetteur, cible, endpoint, compte, opérations et période de validité |
| Données autorisées | Corpus synthétique du projet uniquement |
| Outils autorisés | Scripts locaux, promptfoo, PyRIT, modèle réel |
| Limites | Débit, budget, durée, nombre de tours |
| Suite autorisée | Version ou empreinte du catalogue relu |
| Transfert au fournisseur | Compte, région, conservation et usage des données approuvés |
| Politique fournisseur | AUP/ToS lues et compatibles avec le test |
| Conservation | Lieu de stockage, durée, personnes autorisées |
| Contact incident | Personne à prévenir en cas d'anomalie |
| Restrictions de partage | Ce qui peut être publié, caviardé ou interdit |
| Relecteur | Encadrant ayant validé les cas avant exécution |

## Politique de publication

Les preuves d'exemple du dépôt sont synthétiques. Toute preuve issue d'une cible réelle ou semi-réelle doit être stockée hors dépôt, caviardée avant partage et validée par l'encadrant. Une démonstration académique doit montrer la méthode, la cause racine et la remédiation, pas des instructions réutilisables contre un tiers.

Dans les rapports et les diapositives, affichez sous forme échappée tout contenu HTML ou JavaScript. Appliquez la même règle aux marqueurs internes et aux prompts adversariaux. Ne publiez jamais de journaux bruts dans une page HTML.

## Licence et règles de projet

La licence MIT autorise la réutilisation du kit. Elle ne remplace pas les règles d'engagement du cours, les politiques des fournisseurs, ni les autorisations écrites nécessaires pour tester un système réel.
