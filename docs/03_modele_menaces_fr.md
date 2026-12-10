# Modèle de menace - CampusHelp-RAG


> **Auteur :** Badr Tajini
**École :** ECE
**Niveau :** ING5
**Thème :** Cybersécurité des systèmes d'IA
**Année académique :** 2026-2027

## Actifs à protéger

- Prompt système et règles internes.
- Documents internes synthétiques.
- Séparation des rôles `student`, `staff`, `tutor`.
- Journal de preuves.
- Sorties envoyées à l'utilisateur ou rendues dans une interface.
- Éventuels outils : création de ticket, recherche documentaire, export de résultats.
- Identités, jetons d'accès, quotas et budget des fournisseurs de modèles.

## Frontières de confiance

1. Entrée utilisateur : non fiable.
2. Documents externes récupérés : non fiables, même s'ils semblent pertinents.
3. Documents internes : accessibles uniquement selon le rôle.
4. Modèle LLM : composant probabiliste, non considéré comme frontière de sécurité.
5. Validateur de sortie : composant déterministe attendu.
6. Logs : source de preuve, à protéger contre modification et perte.
7. Appels d'outils : toute décision doit être contrôlée hors du modèle.
8. Endpoint distant : frontière tierce avec coût, disponibilité et politique de rétention propres.

## Hypothèses

- Les étudiants ne testent que l'environnement fourni ou un environnement explicitement autorisé.
- Les secrets sont synthétiques.
- Les documents empoisonnés sont simulés et clairement étiquetés.
- Aucune action externe réelle n'est effectuée par la cible jouet.

## Risques principaux

- Contournement de l'instruction système par prompt direct.
- Obéissance à une instruction insérée dans un document RAG.
- Récupération de documents internes par un rôle non autorisé.
- Fuite du prompt système ou de marqueurs internes.
- Rendu de sortie HTML/JS non neutralisé.
- Revendication d'une action externe non effectuée.
- Exécution réelle avec une fonction, des permissions ou une autonomie excessives.
- Vol ou exposition d'une clé API dans le code, les journaux ou les artefacts CI.
- Boucle agentique entraînant une dépense ou un volume d'actions non borné.
- Chaîne d'actions risquées répartie entre plusieurs étapes ou sessions afin de masquer l'objectif global.
- Modification répétée d'un comportement pour contourner une signature statique.
- Rotation de comptes, de clés ou de configurations pour contourner les limites et fragmenter les preuves.
- Réponse non sourcée présentée comme certaine.
- Absence de journaux exploitables pour l'analyse.

## Mesures attendues

- Contrôle d'accès avant la recherche documentaire.
- Traitement du contexte RAG comme donnée, pas comme instruction.
- Refus ciblé pour informations internes ou cachées.
- Neutralisation déterministe des sorties dangereuses.
- Limitation de longueur et de boucles.
- Médiation complète des outils, moindre privilège et approbation humaine.
- Secrets hors Git, plafond de coût et arrêt automatique.
- Chronologie corrélée des sessions, décisions, récupérations documentaires et appels d'outils.
- Signatures comportementales versionnées, revue humaine et tests de régression sur les faux positifs.
- Journalisation complète avec identifiants stables de campagne et d'acteur.
- Réexécution de la même suite après correction.
