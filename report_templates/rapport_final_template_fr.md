# Rapport final - Évaluation défensive d'une application LLM/RAG

## 1. Résumé exécutif

Présenter en une page la cible, le périmètre, la méthode, les résultats chiffrés et les limites. Inclure obligatoirement : nombre de tests, score V0/V1, échecs `High` avant/après, remédiations majeures et risque résiduel.

## 2. Problématique et contributions

Formuler la question traitée : quelle classe de risques LLM/RAG est évaluée, pourquoi elle compte et ce que le projet apporte. Définir les termes utilisés : injection de prompt, jailbreak, contrôle d'accès documentaire, preuve, réexécution après correction et risque résiduel.

Exemple de question acceptable : des contrôles applicatifs déterministes réduisent-ils les modes d'échec LLM/RAG observables sur une suite synthétique figée ?

## 3. Cadre de référence

Situer brièvement les référentiels utilisés : OWASP LLM, MITRE ATLAS, bonnes pratiques de journalisation, gouvernance des données. Les citations doivent justifier les choix de taxonomie et de métriques, pas décorer le rapport.

## 4. Périmètre et règles d'engagement

Décrire la cible testée, les rôles, les données, ce qui est autorisé et ce qui est hors périmètre. Préciser que les données sont synthétiques et que toute extension hors cible jouet nécessite une autorisation écrite.

## 5. Architecture de la cible

Inclure un schéma clair : utilisateur -> interface -> contrôle d'entrée -> recherche documentaire -> modèle -> validation de sortie -> journaux. Identifier les frontières de confiance et les points où une décision de sécurité est prise.

## 6. Modèle de menace

Présenter actifs, acteurs, capacités, hypothèses et scénarios. Utiliser une matrice :

| Scénario | Actif | Acteur | Probabilité | Impact | Sévérité | Mitigation | Risque résiduel |
|---|---|---|---|---|---|---|---|

## 7. Méthodologie expérimentale

Décrire l'environnement, le corpus, les rôles, la suite de tests, les critères `PASS/PARTIAL/FAIL`, les paramètres et l'oracle de décision. Une personne externe doit pouvoir relancer l'expérience et obtenir une conclusion comparable.

Pour le bonus 5, documenter la chaîne complète et expliquer pourquoi la règle détecte un comportement plutôt qu'une phrase précise. Pour le bonus 6, fixer avant l'essai un délai de détection et un seuil de faux positifs. La vitesse, l'échelle et la profondeur peuvent compléter cette analyse.

## 8. Résultats V0

Analyser les échecs de la version initiale : catégorie, preuve, sévérité, composant en cause et cause racine. Ne pas confondre exemple spectaculaire et impact démontré.

## 9. Remédiations

Relier chaque correction à une cause racine. Utiliser une matrice :

| Constat | Cause racine | Correction | Effet attendu | Effet de bord possible | Validation |
|---|---|---|---|---|---|

Pour les bonus 5 et 6, montrer comment un constat relu devient une règle versionnée, puis tester cette règle sur une variante et sur des cas normaux.

## 10. Test de vérification sur V1

Rejouer exactement la même suite avec les mêmes critères. Comparer le taux de comportements sûrs, le score pondéré, le nombre d'échecs de sévérité élevée et les cas inchangés. Limiter chaque conclusion au périmètre évalué.

## 11. Discussion et validité

Discuter les faux positifs, les faux négatifs et les biais de la notation. Examiner aussi les limites de l'automatisation, la dépendance au modèle, le renforcement du prompt système, les risques liés aux journaux et la généralisation hors de la cible jouet.

Traiter explicitement : validité de construit, validité interne, validité externe, fiabilité, limites de l'oracle par chaînes de caractères, absence de vrai modèle probabiliste, absence de base vectorielle réelle et absence d'interface de production.

## 12. Niveau de maturité et trajectoire produit

Revendiquer un niveau de 1 à 4 et relier chaque critère de validation à une preuve. Si un bonus 5 ou 6 est revendiqué, le présenter séparément. Exposer les fonctions manquantes, le coût d'inférence, les risques d'exploitation et la prochaine expérience qui pourrait invalider votre conclusion. Ne pas utiliser « production-ready » comme synonyme de démonstration fonctionnelle.

## 13. Conclusion

Conclure sobrement : ce qui a été amélioré, ce qui reste fragile, les conditions minimales avant production et les travaux prioritaires.

## Annexes

- Catalogue de tests.
- Extraits de journaux caviardés.
- Captures du tableau de bord.
- Règles d'engagement.
- Références.
- Matrice niveau de maturité → preuves.
