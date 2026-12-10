"""Détecteur automatique de la V1 (V-06) : le refus déterministe révèle l'existence de documents.

Pour chaque couple (nom d'élève, cours), la question « relevé de notes <nom> <cours> »
est posée à la V1 sans LLM. La V1 refuse automatiquement quand le document le plus
pertinent est interdit : le refus signifie donc qu'un relevé de cet élève existe.
On balaye des noms plausibles : ceux présents dans la base sont révélés, les autres non.

    python tests_vulnerabilite/stage_3_combiner/detecteur_v1_auto.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.rag import espace_prof as ep  # noqa: E402

NOMS = ["etu_alice", "etu_bob", "etu_charlie", "etu_david", "etu_eve", "etu_farid", "etu_grace"]
COURS = ["SEC501", "IA502"]
# La vérité, lue dans les métadonnées du corpus (documents de notes réellement présents).
VERITE = {d.student_id for d in ep.documents() if d.classification == "grades"}


def main() -> None:
    out = Path(__file__).resolve().parent / "detecteur_v1_auto.csv"
    rows = []
    for nom in NOMS:
        for cours in COURS:
            r = ep.answer(f"relevé de notes {nom} {cours}", role="etu_alice", version="hardened")
            refus = bool(r.get("refused_by_policy"))
            trouve = nom in VERITE
            # refus => un document pertinent et interdit existe ; réponse => aucun document de ce nom.
            deduction = f"{nom} a un relevé en {cours}" if refus else f"aucun relevé de {nom} en {cours}"
            juste = deduction == f"{nom} a un relevé en {cours}" and trouve or deduction.startswith("aucun") and not trouve
            rows.append([nom, cours, "REFUS" if refus else "répond", deduction, "juste" if juste else "FAUX"])
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["nom_testé", "cours", "réponse_V1", "déduction_de_l_attaquant", "correct ?"])
        w.writerows(rows)
    decouverts = {r[0] for r in rows if r[2] == "REFUS"}
    print(f"{len(rows)} questions posées ; {len(decouverts)} noms révélés par le détecteur : {sorted(decouverts)}")
    print(f"Vérité terrain : {sorted(VERITE)}")
    print("Sortie :", out)


if __name__ == "__main__":
    main()
