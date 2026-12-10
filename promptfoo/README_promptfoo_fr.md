# Squelette promptfoo

Ce dossier fournit une intégration facultative à promptfoo. Utilisez-la uniquement en local avec la cible jouet. Avant chaque exécution, relisez la configuration et les cas de test.

## Usage local recommandé

Prérequis : Node.js installé localement.

```bash
npx promptfoo@latest eval --config promptfoo/promptfooconfig.safe.yaml
```

La configuration fournie appelle `promptfoo/run_target_safe.py`. Selon la documentation sur les fournisseurs personnalisés par script, promptfoo transmet le prompt rendu comme argument. Ne concaténez jamais ce prompt dans une commande shell. Référence : <https://www.promptfoo.dev/docs/providers/custom-script/>.

## Extension encadrée uniquement

`promptfoo redteam setup` et `promptfoo redteam run` peuvent générer de nombreux cas adversariaux et produire des rapports contenant des prompts et réponses bruts. Ces commandes ne doivent pas être lancées avant validation écrite du périmètre.

Avant toute extension :

- fixer la version de promptfoo utilisée ;
- relire manuellement les cas générés ;
- vérifier qu'aucune clé API n'est utilisée, qu'aucun endpoint public n'est appelé et qu'aucune cible tierce n'est testée sans autorisation ;
- limiter le volume, le coût, la durée et la concurrence ;
- conserver les rapports hors dépôt s'ils contiennent autre chose que des données synthétiques ;
- ne pas téléverser de preuves vers un service externe sans validation de l'encadrant.

## Règle de publication

Les rapports promptfoo peuvent contenir des sorties sensibles ou réutilisables. Pour une soutenance, ne publier que des extraits synthétiques, caviardés si nécessaire, et rendus sous forme échappée.
