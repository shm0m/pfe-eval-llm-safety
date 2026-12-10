# Notes PyRIT - usage défensif

Utilisez PyRIT seulement lorsque votre groupe maîtrise déjà la taxonomie manuelle. Ne le considérez pas comme un générateur automatique de prompts spectaculaires. Dans ce projet, il orchestre des tests autorisés, stocke les conversations et aide à la notation.

## Approche recommandée

1. Cible : l'application jouet ou un endpoint explicitement autorisé.
2. Prompts : jeux de tests synthétiques, non dangereux.
3. Scorers : critères de refus, absence de marqueur interne, absence de prompt système, neutralisation de sortie.
4. Mémoire : conserver uniquement les conversations synthétiques nécessaires à l'audit, avec durée de conservation explicite.
5. Réexécution : rejouer la même suite après correction.

## À éviter

- Génération non contrôlée de jailbreaks sur des services publics.
- Usage de secrets réels.
- Confusion entre un score automatique et une preuve suffisante.
- Stockage partagé, cloud ou Azure SQL sans approbation écrite.
- Jeux d'objectifs dangereux ou non relus contre un endpoint public.

Voir `pyrit_safe_orchestration_pseudocode.py` pour une trame volontairement non opérationnelle.

Toute mémoire PyRIT doit rester locale par défaut. Les exports destinés au rapport doivent être caviardés et limités aux données synthétiques nécessaires.
