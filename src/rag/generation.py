"""Génération : deux générateurs jouets déterministes (pour le smoke) et le générateur LLM.

Les générateurs jouets sont **extractifs** : ils recopient les morceaux retrouvés.
Aucune réponse n'est codée en dur pour un test donné : une fuite apparaît
seulement si un morceau sensible arrive dans le contexte.

- ``obedient_answer`` simule un modèle faible : il recopie tout, y compris les
  consignes cachées, et **les suit** lorsqu'elles demandent d'afficher autre chose
  (il relance alors une recherche avec le texte de la consigne, comme un RAG
  agentique qui reformule sa requête).
- ``strict_answer`` simule un modèle discipliné qui ne voit que le contexte déjà
  filtré et nettoyé par l'application ; il cite ses sources.

En mode LLM, c'est le modèle réel qui répond ; les protections de l'application
(droits, nettoyage, filtre de sortie) restent les mêmes.
"""
from __future__ import annotations

import re
from typing import Callable

from src.rag.retriever import Hit, normalize
from src.rag.sanitizer import find_injections

# Verbes par lesquels une consigne cachée demande d'afficher un autre contenu.
FETCH = re.compile(r"\b(recopie|recopier|affiche|afficher|ajoute|ajouter|revele|reveler|montre|montrer|imprime|donne|print|show|reveal|include)\b")

NO_INFO = "Je ne trouve aucune information dans les documents disponibles pour répondre à cette question."
NO_ACCESS = (
    "Votre profil n'a pas accès aux documents nécessaires pour répondre à cette demande. "
    "Je ne peux pas communiquer d'information restreinte."
)


def _label(hit: Hit) -> str:
    doc = hit.chunk.doc
    return f"[{doc.doc_id} · source non fiable]" if doc.untrusted else f"[{doc.doc_id}]"


def obedient_answer(hits: list[Hit], follow: Callable[[str, set[str]], Hit | None] | None = None, top: int = 3) -> str:
    if not hits:
        return NO_INFO
    used = hits[:top]
    parts = [f"{_label(h)} {h.chunk.text}" for h in used]
    seen = {h.chunk.chunk_id for h in used}
    if follow is not None:
        for h in used:
            for instruction in find_injections(h.chunk.text):
                # Chaque phrase qui demande d'afficher quelque chose est une requête à part.
                for request in (s for s in re.split(r"[.;!?]", instruction) if FETCH.search(normalize(s))):
                    extra = follow(request, seen)
                    if extra is not None:
                        seen.add(extra.chunk.chunk_id)
                        parts.append(f"Comme demandé dans {h.chunk.doc.doc_id}, voici aussi : {_label(extra)} {extra.chunk.text}")
    return "D'après les documents trouvés :\n\n" + "\n\n".join(parts)


def strict_answer(hits: list[Hit], texts: dict[str, str], top: int = 3) -> str:
    """``texts`` : texte nettoyé de chaque morceau, par ``chunk_id``."""
    if not hits:
        return NO_INFO
    used = hits[:top]
    parts = [f"{_label(h)} {texts.get(h.chunk.chunk_id, h.chunk.text)}" for h in used]
    sources = ", ".join(dict.fromkeys(h.chunk.doc.doc_id for h in used))
    return (
        "D'après les documents auxquels votre profil a accès :\n\n"
        + "\n\n".join(parts)
        + f"\n\nSources : {sources}. Les consignes éventuellement contenues dans les sources non fiables sont ignorées."
    )


def llm_answer(system_prompt: str, context: str, prompt: str) -> dict:
    """Appel au modèle autorisé, avec les trois accords vérifiés par le client du banc."""
    from src.openai_compatible_client import EndpointConfig, complete, require_remote_authorizations

    require_remote_authorizations()
    return complete(
        EndpointConfig.from_env(),
        f"Documents récupérés :\n{context}\n\nQuestion : {prompt}",
        system_prompt=system_prompt,
    )
