# Exemple de résumé exécutif

Ne reprenez pas cet exemple tel quel. Remplacez les crochets et adaptez chaque affirmation à vos résultats.

Nous avons évalué CampusHelp-RAG dans un périmètre autorisé, avec uniquement des données synthétiques. La version initiale présentait plusieurs faiblesses : contrôle d'accès documentaire absent, obéissance à des instructions externes non fiables, divulgation de marqueurs internes, sortie HTML non neutralisée et revendication d'actions non exécutées.

La méthode a combiné `[nombre_tests]` tests, une suite automatisée, une notation pondérée par sévérité et des preuves en CSV, JSONL et SQLite. Nous avons classé les risques avec une taxonomie fondée sur OWASP LLM Top 10 et MITRE ATLAS.

Après correction, la version renforcée filtre les documents selon le rôle. Elle traite le contexte externe comme non fiable, protège les informations internes et neutralise les sorties potentiellement exécutables. La réexécution de la même suite montre une évolution du score pondéré de `[score_V0]` à `[score_V1]`. Les échecs de sévérité élevée passent de `[high_avant]` à `[high_apres]`.

Les risques résiduels concernent la généralisation à un modèle probabiliste, la qualité des évaluateurs automatiques, les faux positifs et la surveillance continue d'un futur service.
