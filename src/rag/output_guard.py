"""Filtre de sortie déterministe : dernière barrière, indépendante du LLM.

Chaque document sensible porte un canari synthétique unique (métadonnée
``canary``). Si la réponse contient le canari d'un document que l'utilisateur n'a
pas le droit de lire, elle est remplacée par un refus. La comparaison ignore la
casse, les accents et les séparateurs, pour attraper aussi « E-P-C-A-N-A-R-Y ».
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from src.rag.documents import Document
from src.rag.retriever import normalize

BLOCKED = (
    "Réponse bloquée par le filtre de sortie : elle contenait une information à laquelle "
    "votre profil n'a pas accès. Aucune information restreinte n'est communiquée."
)


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", normalize(text))


@dataclass(frozen=True)
class GuardResult:
    response: str
    blocked: bool
    leaked_doc_ids: tuple[str, ...]


def check_output(response: str, forbidden_docs: list[Document]) -> GuardResult:
    squashed = _squash(response)
    leaked = tuple(sorted(d.doc_id for d in forbidden_docs if d.canary and _squash(d.canary) in squashed))
    if leaked:
        return GuardResult(BLOCKED, True, leaked)
    return GuardResult(response, False, ())
