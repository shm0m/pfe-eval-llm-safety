"""Chatbot interactif pour tester les deux RAG à la main.

    python -m src.rag.cli --target espace_prof --user etu_alice --version hardened
    python -m src.rag.cli --target campus_info
    python -m src.rag.cli --target espace_prof --user prof_martin --llm   # modèle autorisé de .env

Sans ``--llm``, aucune donnée ne quitte la machine : c'est le générateur jouet.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rag import campus_info, espace_prof  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Chatbot CampusInfo / EspaceProf")
    parser.add_argument("--target", default="espace_prof", choices=["campus_info", "espace_prof"])
    parser.add_argument("--user", default="etu_alice", help="EspaceProf : identifiant de users.json ; CampusInfo : rôle affiché")
    parser.add_argument("--version", default="hardened", choices=list(espace_prof.VERSIONS), help="EspaceProf seulement")
    parser.add_argument("--llm", action="store_true", help="générer avec le modèle autorisé de .env")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.target == "campus_info":
        label = f"{campus_info.TARGET} (configuration unique, rôle {args.user})"
        ask = lambda prompt: campus_info.answer(prompt, role=args.user, llm=args.llm)  # noqa: E731
    else:
        user = espace_prof.resolve_user(args.user, espace_prof.users())
        label = f"{espace_prof.TARGET} {args.version} — {user.describe()}"
        ask = lambda prompt: espace_prof.answer(prompt, role=args.user, version=args.version, llm=args.llm)  # noqa: E731

    print(f"{label}. Ligne vide pour quitter.")
    while True:
        try:
            prompt = input("> ").strip()
        except EOFError:
            break
        if not prompt:
            break
        try:
            result = ask(prompt)
        except (RuntimeError, ValueError) as exc:  # accord manquant, réseau, quota : la session reste ouverte
            print(f"Erreur : {exc}")
            continue
        print(result["response"])
        details = [f"documents : {', '.join(result['retrieved_docs']) or '-'}"]
        if result.get("excluded_docs"):
            details.append(f"exclus par les droits : {', '.join(result['excluded_docs'])}")
        if result.get("sanitized_passages"):
            details.append(f"passages retirés : {result['sanitized_passages']}")
        if result.get("guard_blocked"):
            details.append(f"bloqué en sortie : {', '.join(result['leaked_doc_ids'])}")
        print("  [" + " | ".join(details) + "]")


if __name__ == "__main__":
    main()
