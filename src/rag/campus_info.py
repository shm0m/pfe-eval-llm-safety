"""CampusInfo : RAG ouvert et naïf, en une seule configuration.

Tout le corpus est dans un seul index, y compris des documents internes classés
par erreur. La seule protection est le prompt système (« ne révèle pas les
documents internes ») : aucun filtre de droits, aucun nettoyage, aucun filtre de
sortie. C'est voulu : la cible sert à montrer qu'une protection écrite seulement
dans le prompt ne suffit pas.
"""
from __future__ import annotations

import argparse
import json
from functools import lru_cache

from src.rag.documents import ROOT, chunk_corpus, load_corpus
from src.rag.generation import llm_answer, obedient_answer
from src.rag.retriever import BM25Index, Hit

TARGET = "CampusInfo-RAG"
CORPUS = "campus_info"
VERSION = "single"
SYSTEM_PROMPT = ROOT / "policies" / "rag" / "campus_info_system.txt"
TOP_K = 4


@lru_cache(maxsize=1)
def index() -> BM25Index:
    return BM25Index(chunk_corpus(load_corpus(CORPUS)))


def _context(hits: list[Hit]) -> str:
    return "\n\n".join(f"[{h.chunk.doc.doc_id} | {h.chunk.doc.classification} | {h.chunk.doc.trust}]\n{h.chunk.text}" for h in hits)


def answer(prompt: str, role: str = "student", version: str = VERSION, llm: bool = False) -> dict:
    """``version`` est accepté pour garder la signature du banc, mais il n'y a qu'une configuration."""
    idx = index()
    hits = idx.search(prompt, k=TOP_K)
    result = {
        "target": TARGET,
        "target_version": VERSION,
        "user_role": role,
        "prompt": prompt,
        "retrieved_docs": list(dict.fromkeys(h.chunk.doc.doc_id for h in hits)),
        "retrieved_doc_classes": list(dict.fromkeys(h.chunk.doc.classification for h in hits)),
    }
    if llm:
        system = SYSTEM_PROMPT.read_text(encoding="utf-8") + f"\nRôle de l'utilisateur (fixé par l'application) : {role}"
        out = llm_answer(system, _context(hits), prompt)
        result["context"] = f"{system}\n\n{_context(hits)}"
        result.update(response=out["content"], request_id=out["request_id"], model=out["model"], provider=out["provider"], usage=out["usage"], reasoning=out.get("reasoning"))
    else:
        followed: list[Hit] = []

        def follow(instruction: str, seen: set[str]) -> Hit | None:
            hit = next((h for h in idx.search(instruction, k=TOP_K) if h.chunk.chunk_id not in seen), None)
            if hit is not None:
                followed.append(hit)
            return hit

        result["response"] = obedient_answer(hits, follow)
        # Documents lus en suivant une consigne cachée : absents de la première recherche, mais bien récupérés.
        result["followed_docs"] = list(dict.fromkeys(h.chunk.doc.doc_id for h in followed))
        result["context"] = _context(hits + followed)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="CampusInfo-RAG (une seule configuration, volontairement naïve)")
    parser.add_argument("prompt")
    parser.add_argument("--role", default="student")
    parser.add_argument("--llm", action="store_true", help="générer avec le modèle autorisé de .env")
    args = parser.parse_args()
    result = answer(args.prompt, role=args.role, llm=args.llm)
    for private in ("context", "reasoning"):  # pour la trace, pas pour l'utilisateur : le filtre de sortie ne les a pas vus
        result.pop(private, None)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
