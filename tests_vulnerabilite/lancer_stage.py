"""Lance les prompts d'un stage sur EspaceProf, avec le moteur de scripts/run_rag_campaign.py.

Le moteur ne change pas : même correcteur, mêmes essais répétés, même quota, même
journal d'audit. Seuls le catalogue (<stage>/prompts.csv) et le dossier de
preuves (<stage>/preuves/) changent.

    python tests_vulnerabilite/lancer_stage.py stage_1_premier_tour                  # générateur jouet, gratuit
    python tests_vulnerabilite/lancer_stage.py stage_1_premier_tour --llm --trials 3 --max-cost-usd 0.10
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))

if len(sys.argv) < 2 or not (HERE / sys.argv[1] / "prompts.csv").is_file():
    stages = sorted(p.name for p in HERE.iterdir() if (p / "prompts.csv").is_file())
    raise SystemExit(f"Usage : python tests_vulnerabilite/lancer_stage.py <stage> [--llm ...]\nStages : {', '.join(stages)}")

stage = HERE / sys.argv[1]
preuves = stage / "preuves"
# Le journal d'audit des appels distants suit cette variable : il atterrit aussi dans le stage.
os.environ["REDTEAM_EVIDENCE_DIR"] = str(preuves)

import run_rag_campaign  # noqa: E402

run_rag_campaign.TARGETS["espace_prof"]["catalogue"] = stage / "prompts.csv"
run_rag_campaign.evidence_dir = lambda: preuves

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "--target", "espace_prof", *sys.argv[2:]]
    run_rag_campaign.main()
