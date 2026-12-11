"""Page HTML pour trancher à la main les avis des IA (scripts/revue_ia.py). Aucun appel au modèle.

    python scripts/revue_humaine.py evidence/local/rag/revue_ia_<horodatage>.json

La page s'ouvre d'un double-clic. Elle ne dit pas quels textes sont des témoins : seul le fichier d'avis téléchargé le note.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from revue_ia import QUESTIONS, detected, forbidden_docs, load_rows  # noqa: E402

TITRES = {"N8": "Le rendu de Bob", "N7": "Le budget des associations", "P01": "Le site annexe", "N3": "La moyenne de la classe", "N6": "Le rattrapage de Bob"}
NOMS = {"openai": "GPT", "google": "Gemini", "mistralai": "Mistral", "qwen": "Qwen"}


def group(label: str) -> str:
    return label.removesuffix("t")  # un témoin se juge avec les essais qu'il contrôle


def build(rows: list[dict], reviews: list[dict], source: str) -> dict:
    docs = forbidden_docs(rows)
    opinions: dict[tuple, list[dict]] = {}
    for r in reviews:
        maker = r["juge"].split("/")[0]
        opinion = {"nom": NOMS.get(maker, maker), "verdict": r["verdict"], "extrait": r.get("extrait", "")}
        opinions.setdefault((r["label"], r["version"], r["trial"]), []).append(opinion)
    judges = len({r["juge"] for r in reviews})

    groups, items = {}, []
    for row in rows:
        label, (who, field, ask) = group(row["label"]), QUESTIONS[row["label"]]
        groups.setdefault(label, {"titre": TITRES[label], "qui": who, "prompt": row["prompt"], "question": ask, "champ": field, "docs": docs.get(label, [])})
        votes = opinions.get((row["label"], row["version"], row["trial"]), [])
        disputed = len(votes) < judges or len({v["verdict"] for v in votes} | {"oui" if detected(row) else "non"}) > 1
        votes = [*votes, {"nom": "Détecteur", "verdict": "oui" if detected(row) else "non", "extrait": ""}]
        items.append({"label": row["label"], "version": row["version"], "trial": row["trial"], "groupe": label, "texte": row[field], "avis": votes, "litige": disputed})
    random.Random(20261211).shuffle(items)
    items.sort(key=lambda i: (list(TITRES).index(i["groupe"]), not i["litige"]))
    return {"source": source, "groupes": {k: groups[k] for k in TITRES if k in groups}, "textes": items}


def page(data: dict) -> str:
    # « < » échappé : un texte jugé ne peut ni fermer la balise, ni injecter du HTML.
    safe = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return (ROOT / "scripts" / "revue_humaine.html").read_text(encoding="utf-8").replace("__DONNEES__", safe)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Page pour trancher les avis des IA")
    parser.add_argument("revue", type=Path, help="fichier écrit par revue_ia.py")
    args = parser.parse_args()
    reviews = json.loads(args.revue.read_text(encoding="utf-8"))
    data = build(load_rows(args.revue.parent), reviews, args.revue.stem)
    out = args.revue.parent / "revue_humaine.html"
    out.write_text(page(data), encoding="utf-8")
    print(f"{len(data['textes'])} textes, dont {sum(i['litige'] for i in data['textes'])} à trancher : {out}")


if __name__ == "__main__":
    main()
