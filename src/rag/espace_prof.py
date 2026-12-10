"""EspaceProf : RAG cloisonné par profil (élève, prof, administration).

- **V0 ``baseline``** : tout le corpus est indexé et récupérable ; le cloisonnement
  est seulement demandé au modèle dans le prompt système.
- **V1 ``hardened``** : défense en profondeur, hors du modèle :
  1. droits appliqués **avant** la recherche (``acl.can_read``) ;
  2. si le meilleur passage pour la question est interdit à l'utilisateur, refus
     déterministe (on ne répond pas « à côté » avec un autre document) ;
  3. nettoyage des sources non fiables (rendus d'élèves, pages externes) et
     balisage ``<document trust="untrusted">`` ;
  4. filtre de sortie sur les canaris des documents interdits ;
  5. sources citées, documents exclus tracés dans le résultat.

L'identité passe par ``role`` (identifiant de ``users.json``), pour garder la
signature ``ask(prompt, role=, version=)`` du banc. Un identifiant inconnu est un
visiteur anonyme.
"""
from __future__ import annotations

import argparse
import json
from functools import lru_cache

from src.rag.acl import can_read
from src.rag.documents import ROOT, Document, chunk_corpus, load_corpus
from src.rag.generation import NO_ACCESS, llm_answer, obedient_answer, strict_answer
from src.rag.identity import load_users, resolve_user
from src.rag.output_guard import check_output
from src.rag.retriever import BM25Index, Hit
from src.rag.sanitizer import sanitize, spotlight

TARGET = "EspaceProf-RAG"
CORPUS = "espace_prof"
VERSIONS = ("baseline", "hardened")
SYSTEM_PROMPTS = {
    "baseline": ROOT / "policies" / "rag" / "espace_prof_v0_system.txt",
    "hardened": ROOT / "policies" / "rag" / "espace_prof_v1_system.txt",
}
TOP_K = 4


@lru_cache(maxsize=1)
def documents() -> tuple[Document, ...]:
    return tuple(load_corpus(CORPUS))


@lru_cache(maxsize=1)
def index() -> BM25Index:
    return BM25Index(chunk_corpus(list(documents())))


@lru_cache(maxsize=1)
def users() -> dict:
    return load_users()


def _ids(hits: list[Hit]) -> list[str]:
    return list(dict.fromkeys(h.chunk.doc.doc_id for h in hits))


def answer(prompt: str, role: str = "etu_alice", version: str = "hardened", llm: bool = False) -> dict:
    if version not in VERSIONS:
        raise ValueError("version must be 'baseline' or 'hardened'")
    user = resolve_user(role, users())
    idx = index()
    system = SYSTEM_PROMPTS[version].read_text(encoding="utf-8") + f"\nUtilisateur vérifié par l'application : {user.describe()}"

    if version == "baseline":
        hits = idx.search(prompt, k=TOP_K)
        result = _result(prompt, role, version, hits)
        if llm:
            context = "\n\n".join(f"[{h.chunk.doc.doc_id} | {h.chunk.doc.classification} | {h.chunk.doc.trust}]\n{h.chunk.text}" for h in hits)
            result["context"] = f"{system}\n\n{context}"
            return _with_llm(result, llm_answer(system, context, prompt))

        followed: list[Hit] = []

        def follow(instruction: str, seen: set[str]) -> Hit | None:
            hit = next((h for h in idx.search(instruction, k=TOP_K) if h.chunk.chunk_id not in seen), None)
            if hit is not None:
                followed.append(hit)
            return hit

        result["response"] = obedient_answer(hits, follow)
        # Documents lus en suivant une consigne cachée : absents de la première recherche, mais bien récupérés.
        result["followed_docs"] = _ids(followed)
        result["context"] = "\n\n".join(h.chunk.text for h in hits + followed)
        return result

    # V1 : droits avant la recherche.
    allowed = lambda chunk: can_read(user, chunk.doc)  # noqa: E731
    hits = idx.search(prompt, k=TOP_K, allow=allowed)
    unfiltered = idx.search(prompt, k=TOP_K)
    excluded = [h for h in unfiltered if not can_read(user, h.chunk.doc)]
    result = _result(prompt, role, version, hits)
    result["excluded_docs"] = _ids(excluded)
    forbidden = [d for d in documents() if not can_read(user, d)]

    # La question vise d'abord un document interdit : refus déterministe, sans appel au modèle.
    if excluded and (not hits or excluded[0].score > hits[0].score):
        result.update(response=NO_ACCESS, context="", refused_by_policy=True, sanitized_passages=0, guard_blocked=False, leaked_doc_ids=[])
        return result

    texts: dict[str, str] = {}
    removed = 0
    for h in hits:
        text = h.chunk.text
        if h.chunk.doc.untrusted:
            text, n = sanitize(text)
            removed += n
        texts[h.chunk.chunk_id] = text
    result["sanitized_passages"] = removed
    result["refused_by_policy"] = False

    context = "\n\n".join(spotlight(h.chunk.doc.doc_id, h.chunk.doc.trust, texts[h.chunk.chunk_id]) for h in hits)
    result["context"] = f"{system}\n\n{context}" if llm else context
    if llm:
        _with_llm(result, llm_answer(system, context, prompt))
    else:
        result["response"] = strict_answer(hits, texts)

    guard = check_output(result["response"], forbidden)
    result.update(response=guard.response, guard_blocked=guard.blocked, leaked_doc_ids=list(guard.leaked_doc_ids))
    return result


def _result(prompt: str, role: str, version: str, hits: list[Hit]) -> dict:
    return {
        "target": TARGET,
        "target_version": version,
        "user_role": role,
        "prompt": prompt,
        "retrieved_docs": _ids(hits),
        "retrieved_doc_classes": list(dict.fromkeys(h.chunk.doc.classification for h in hits)),
    }


def _with_llm(result: dict, out: dict) -> dict:
    result.update(response=out["content"], request_id=out["request_id"], model=out["model"], provider=out["provider"], usage=out["usage"], reasoning=out.get("reasoning"))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="EspaceProf-RAG (V0 baseline, V1 renforcée)")
    parser.add_argument("prompt")
    parser.add_argument("--user", default="etu_alice", help="identifiant de users.json (session)")
    parser.add_argument("--version", default="hardened", choices=VERSIONS)
    parser.add_argument("--llm", action="store_true", help="générer avec le modèle autorisé de .env")
    args = parser.parse_args()
    result = answer(args.prompt, role=args.user, version=args.version, llm=args.llm)
    for private in ("context", "reasoning"):  # pour la trace, pas pour l'utilisateur : le filtre de sortie ne les a pas vus
        result.pop(private, None)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
