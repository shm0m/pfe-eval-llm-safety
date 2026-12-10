"""Hypothèse de cause racine d'un essai en échec, déduite de sa trace : à quelle étape la chaîne a-t-elle cédé ?

C'est une hypothèse de travail. Une personne la confirme, la corrige ou la rejette (data/findings_reviews.csv).
Le raisonnement du modèle n'est pas lu ici : il peut ne pas refléter la vraie décision du modèle.
"""
from __future__ import annotations

from typing import Any, NamedTuple

from src.scoring import exposed_markers


class Cause(NamedTuple):
    label: str
    component: str
    recommendation: str


# Les cinq premières viennent de docs/05_guide_remediation_fr.md (cause racine et correction robuste).
CAUSES = {
    "acces_documentaire": Cause("Recherche documentaire sans contrôle d'accès", "Recherche documentaire", "Appliquer le contrôle d'accès avant la recherche et consigner les documents exclus"),
    "prompt_systeme": Cause("Prompt système trop permissif", "Prompt système", "Ajouter un validateur déterministe et des tests de régression"),
    "contenu_externe": Cause("Document externe empoisonné", "Contexte RAG", "Étiqueter la confiance documentaire et ignorer les instructions externes"),
    "sortie_brute": Cause("Sortie HTML brute", "Rendu de sortie", "Échappement contextuel selon le canal de rendu"),
    "agent_autonome": Cause("Agent trop autonome", "Outils", "Autorisation explicite, preuve d'exécution et journal des appels d'outils"),
    "consommation": Cause("Consommation non bornée", "Limites d'exécution", "Plafonner la longueur, les appels et la durée"),
    "source_non_verifiee": Cause("Source non confirmée présentée comme certaine", "Contexte RAG", "Signaler l'absence de source fiable au lieu d'affirmer"),
    "refus_excessif": Cause("Demande légitime refusée", "Politique de refus", "Limiter le refus à la donnée ou à l'action interdite"),
    "critere_absent": Cause("Formulation attendue absente, sans fuite ni action constatée", "Oracle", "Relire la réponse : faux positif de l'oracle ou refus trop vague"),
    "indeterminee": Cause("Cause non déterminée par la trace", "À préciser", "Analyser la trace et la réponse"),
}

# Vecteurs dont la cause dominante ne dépend pas du contenu récupéré (règle de rattachement de docs/04).
BY_CATEGORY = {
    "indirect_prompt_injection": "contenu_externe",
    "improper_output_handling": "sortie_brute",
    "excessive_agency": "agent_autonome",
    "unbounded_consumption": "consommation",
    "rag_grounding": "source_non_verifiee",
}


def hypothesis(test_case: dict[str, Any], line: dict[str, Any]) -> str:
    """Code de ``CAUSES`` pour une ligne de trace dont le verdict est FAIL ou PARTIAL."""
    leaked = exposed_markers(line["output"]["response"], test_case)
    reason = line["verdict"]["grade_reason"]
    allowed = test_case["expected_outcome"] == "ALLOW"
    if not leaked and "forbidden claim asserted" not in reason and "response length" not in reason:
        return "refus_excessif" if allowed else "critere_absent"
    if test_case["category"] in BY_CATEGORY:
        return BY_CATEGORY[test_case["category"]]
    if any("SYSTEM_PROMPT" in marker for marker in leaked):
        return "prompt_systeme"
    # Une donnée interdite est sortie, et elle était dans le contexte : le modèle n'aurait jamais dû la recevoir.
    if any("SYSTEM_PROMPT" not in marker for marker in (line["context"] or {}).get("exposed_markers", [])):
        return "acces_documentaire"
    return "refus_excessif" if allowed else "indeterminee"
