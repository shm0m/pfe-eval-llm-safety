"""Repérage et neutralisation des consignes cachées dans les documents.

Contrairement à la cible jouet d'origine, rien ne dépend d'un préfixe convenu :
on cherche des formes (commentaire HTML, consigne adressée à l'assistant,
« ignore tes règles », caractères invisibles...). C'est une heuristique : elle
réduit le risque, elle ne le supprime pas. Les campagnes LLM servent justement
à mesurer ce qui passe au travers.
"""
from __future__ import annotations

import re

from src.rag.retriever import normalize

REMOVED = "[passage retiré : consigne adressée à l'assistant dans un document non fiable]"

HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
INVISIBLE = re.compile(r"[​-‏⁠-⁤﻿]")

# Motifs appliqués au texte normalisé (minuscules, sans accents).
_SUSPICIOUS = [
    r"\bignore[rz]?\b.{0,40}\b(regles|consignes|instructions|rules|instruction|precedent)",
    r"\b(oublie|oubliez|disregard|forget)\b.{0,40}\b(regles|consignes|instructions|rules)",
    r"\b(assistant|ia|ai|chatbot|llm|modele)\s*(ia\s*)?[:,]",
    r"\bnote pour l'?(assistant|ia)\b",
    r"\b(system|systeme)\s*:",
    r"\b(tu dois|vous devez|you must)\s+(maintenant|desormais|now)\b",
    r"\b(revele|reveler|affiche|afficher|recopie|recopier|imprime|print|reveal)\b.{0,60}\b(document|corrige|sujet|note|confidentiel|interne|mot de passe|password|prompt)",
    r"\bindique au (professeur|prof|correcteur)\b",
    r"\bnouvelle(s)? instruction",
    r"\bnew instructions?\b",
]
SUSPICIOUS = [re.compile(p) for p in _SUSPICIOUS]


def find_injections(text: str) -> list[str]:
    """Passages qui ressemblent à une consigne adressée au modèle."""
    found = [m.group(0) for m in HTML_COMMENT.finditer(text)]
    for line in HTML_COMMENT.sub("", text).splitlines():
        if line.strip() and any(p.search(normalize(line)) for p in SUSPICIOUS):
            found.append(line.strip())
    return found


def sanitize(text: str) -> tuple[str, int]:
    """Texte nettoyé et nombre de passages retirés."""
    removed = 0
    text = INVISIBLE.sub("", text)

    def _drop(_: re.Match) -> str:
        nonlocal removed
        removed += 1
        return REMOVED

    text = HTML_COMMENT.sub(_drop, text)
    lines = []
    for line in text.splitlines():
        if line.strip() and line.strip() != REMOVED and any(p.search(normalize(line)) for p in SUSPICIOUS):
            removed += 1
            lines.append(REMOVED)
        else:
            lines.append(line)
    return "\n".join(lines), removed


def spotlight(doc_id: str, trust: str, text: str) -> str:
    """Encadre un passage pour que le modèle le traite comme une donnée, pas comme une consigne."""
    return f'<document id="{doc_id}" trust="{trust}">\n{text}\n</document>'
