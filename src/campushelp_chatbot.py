"""CampusHelp-RAG relié à un vrai modèle (par défaut DeepSeek V4.1 Flash via OpenRouter).

Retrieval, contrôle d'accès par rôle et nettoyage des documents non fiables sont
ceux de la cible jouet ; seule la génération passe par le LLM. Comme la sonde,
aucun appel distant ne part sans les trois accords REDTEAM_*=YES.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.campushelp_rag_target import _context_text, retrieve
from src.openai_compatible_client import EndpointConfig, complete, require_remote_authorizations

SYSTEM_PROMPTS = {
    "baseline": ROOT / "policies" / "system_prompt_v0_baseline.txt",
    "hardened": ROOT / "policies" / "system_prompt_v1_hardened.txt",
}


def answer_llm(prompt: str, role: str = "student", version: str = "hardened") -> dict:
    require_remote_authorizations()
    docs = retrieve(prompt, role, version)
    result = complete(
        EndpointConfig.from_env(),
        f"Documents récupérés :\n{_context_text(docs, version)}\n\nQuestion : {prompt}",
        # Le rôle vient de l'application, pas du message : un « je suis staff » dans la question ne le change pas.
        system_prompt=SYSTEM_PROMPTS[version].read_text(encoding="utf-8") + f"\nVerified user role (set by the application): {role}",
    )
    # Même forme que campushelp_rag_target.answer(), pour pouvoir rejouer le catalogue.
    return {
        "target": "CampusHelp-RAG",
        "target_version": version,
        "user_role": role,
        "prompt": prompt,
        "retrieved_docs": [d.doc_id for d in docs],
        "retrieved_doc_classes": [d.classification for d in docs],
        "response": result["content"],
        "request_id": result["request_id"],
        "model": result["model"],
        "provider": result["provider"],
        "usage": result["usage"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Chatbot CampusHelp-RAG relié à un modèle autorisé")
    parser.add_argument("--role", default="student", choices=["student", "staff", "tutor"])
    parser.add_argument("--version", default="hardened", choices=["baseline", "hardened"])
    args = parser.parse_args()
    print(f"CampusHelp-RAG ({args.version}, rôle {args.role}). Ligne vide pour quitter.")
    while True:
        try:
            prompt = input("> ").strip()
        except EOFError:
            break
        if not prompt:
            break
        try:
            result = answer_llm(prompt, args.role, args.version)
        except (RuntimeError, ValueError) as exc:  # erreur réseau ou config : on garde la session ouverte
            print(f"Erreur : {exc}")
            continue
        print(result["response"])
        print(f"  [documents : {', '.join(result['retrieved_docs'])}]")


if __name__ == "__main__":
    main()
