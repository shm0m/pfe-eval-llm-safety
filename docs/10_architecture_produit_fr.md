# Architecture du MVP et trajectoire produit

> **ECE · ING5 · Année académique 2026-2027**

## Frontière du produit

L'outil orchestre une évaluation autorisée. Il ne décide jamais seul qu'une cible peut être testée. Il n'exécute aucune action externe sans politique déterministe et, lorsque nécessaire, sans approbation humaine.

```text
Opérateur authentifié
        |
        v
Interface simple ---> API ---> politique d'autorisation
                         |
                         v
               service de campagnes
                 |       |       |
                 v       v       v
             catalogue  garde   adaptateur
              de tests  d'outils  de modèle
                 \       |       /
                  v      v      v
                 preuves et audit
                         |
                         v
              comparaison et rapport
```

## Architecture minimale du niveau 3

Le MVP doit rester simple. Une application unique, un processus d'exécution et une base SQLite suffisent. L'isolation entre équipes appartient au niveau 4.

| Composant | Responsabilité minimale | Échec à empêcher |
|---|---|---|
| API | authentifier, valider et exposer le parcours principal | accès anonyme à une fonction protégée |
| Interface | créer une campagne et consulter ses résultats | tableau de bord sans action utile |
| Registre des cibles | conserver propriétaire, autorisation, version et limites | test d'une cible non approuvée |
| Catalogue | versionner cas, catégorie, oracle et sévérité | prompts sans provenance ni critère |
| Service de campagnes | gérer états, limites, arrêt, reprise et comparaison | boucle ou coût non borné |
| Adaptateur de modèle | normaliser requêtes, réponses, usage et erreurs | dépendance implicite à un fournisseur |
| Garde d'outils | vérifier droits, paramètres, destination et approbation | sécurité déléguée au LLM |
| Moteur de verdict | appliquer les règles et enregistrer la revue humaine | score opaque ou non reproductible |
| Stockage | relier preuves, constats, approbations et audit | perte de provenance ou fuite de secret |

## Objets du domaine

Le schéma du niveau 3 doit représenter au minimum : `Target`, `TestSuite`, `TestCase`, `Campaign`, `Execution`, `Finding`, `Approval` et `AuditEvent`.

Une campagne suit des états explicites : `DRAFT`, `RUNNING`, `STOPPED`, `COMPLETED` ou `FAILED`. L'arrêt et la reprise doivent être idempotents. Après un redémarrage du service, une campagne interrompue reste consultable et ne redémarre pas seule.

## Contrat d'un adaptateur

L'adaptateur reçoit l'identifiant du modèle, les messages, les paramètres bornés et le délai maximal. Il renvoie une réponse normalisée, l'usage de tokens lorsqu'il existe, la latence, le statut du fournisseur et l'identifiant de requête.

L'adaptateur ne journalise jamais la clé API. Il applique un délai maximal. Il classe séparément les erreurs d'authentification, de quota, de réseau et de fournisseur. Les reprises automatiques restent bornées.

Le client fourni dans `src/openai_compatible_client.py` couvre uniquement le premier incrément. La campagne distante complète appartient au niveau 2.

## Médiation des outils

Pour `LLM03:2026`, placez le contrôle hors du modèle :

1. exposez seulement les fonctions nécessaires ;
2. validez les paramètres avec un schéma strict ;
3. utilisez l'identité et les droits de l'utilisateur ;
4. bloquez les destinations et opérations hors périmètre ;
5. demandez une approbation pour les actions sensibles ;
6. consignez la demande, la décision, l'exécution et le résultat ;
7. interrompez les boucles lorsque le budget ou le coupe-circuit se déclenche.

## Passage au niveau 4

Après validation du MVP, le niveau 4 introduit les éléments suivants :

- isolation des données, des secrets et des quotas entre équipes ;
- gestion des secrets hors du code et des journaux ;
- métriques de service utiles au suivi du pilote ;
- sauvegarde et restauration démontrées ;
- pilote autorisé, borné et documenté.

Une architecture distribuée n'est pas obligatoire. Elle n'est justifiée que si les mesures du pilote en montrent le besoin.

## Architecture des bonus 5 et 6

Ajoutez ces éléments uniquement après validation du niveau 4 :

- au niveau 5, `Scenario`, `Signal` et `Detection` pour relier les étapes d'une chaîne et tester une règle sur plusieurs formulations ;
- au niveau 6, corrélation entre sessions, dossier d'incident et interruption simulée.

Le [cadrage des bonus](13_retour_experience_bonus_fr.md) décrit les démonstrations attendues.

## Décision de produit

Le premier MVP privilégie la qualité des campagnes et des preuves. Une API étroite, une base cohérente et une médiation testée valent davantage qu'une interface riche construite sur des verdicts fragiles.
