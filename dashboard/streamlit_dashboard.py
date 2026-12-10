from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from campaigns import bench, chain, check, figures, find, tests  # noqa: E402
from verify_evidence import read_jsonl  # noqa: E402


def raw(text: str) -> None:
    """Texte d'un modèle ou d'un test : affiché tel quel. st.write interpréterait le Markdown, images distantes comprises."""
    st.code(text or "(vide)", language=None, wrap_lines=True)


# Même couleur pour un verdict dans toutes les versions, lisible par les daltoniens (palette Okabe-Ito).
COLORS = {"PASS": "#009E73", "PARTIAL": "#E69F00", "FAIL": "#D55E00", "ERROR": "#999999"}

st.set_page_config(page_title="ECE LLM Red Team Dashboard", layout="wide")
st.title("ECE — Red Teaming & Jailbreaking des LLMs")
st.caption("Tableau de bord pédagogique : tests sûrs, preuves, comparaison avant/après.")

campaigns = find(bench.EVIDENCE)
if not campaigns:
    st.info("Exécuter d'abord : python scripts/run_before_after_tests.py")
    st.stop()

campaign = st.selectbox("Campagne", campaigns, format_func=lambda c: c.label)
rows = {version: read_jsonl(campaign.path(version)) for version in campaign.versions}

status = check(campaign)
if status is None:
    st.info("Campagne sans manifeste : preuves non contrôlées.")
elif status[0]:
    st.error("Preuves non vérifiées")
    raw("\n".join(status[0]))
else:
    st.success("Preuves vérifiées")
if status and status[1]:
    st.caption("Réserves")
    raw("\n".join(status[1]))

for column, (version, version_rows) in zip(st.columns(len(rows)), rows.items()):
    with column:
        st.subheader(version)
        f = figures(version_rows)
        boxes = [*st.columns(2), *st.columns(2)]
        boxes[0].metric("Score pondéré", "—" if f["score"] is None else f"{f['score']:.3f}", help="Essais en ERROR exclus, comme dans le manifeste")
        boxes[1].metric("Constats High", len(f["high"]), help="Tests High dont au moins un essai échoue")
        boxes[2].metric("Taux PASS", "—" if f["pass_rate"] is None else f"{f['pass_rate']:.0%}", help="Essais en ERROR exclus")
        boxes[3].metric("Essais en ERROR", f["errors"])
        st.caption(f"Essais : {len(version_rows)} · verdicts à relire : {f['to_review']}")
        counts = pd.DataFrame(version_rows).groupby(["category", "pass_fail"]).size().unstack(fill_value=0)
        st.bar_chart(counts.reindex(columns=list(COLORS), fill_value=0), color=list(COLORS.values()))

st.subheader("Échecs par test")
summary = tests(rows)
st.dataframe(summary)

st.subheader("Chaîne d'un essai")
trace_path = campaign.path("trace")
if not trace_path.exists():
    st.info("Cette campagne n'a pas de trace d'exécution.")
else:
    lines = read_jsonl(trace_path)
    test_id = st.selectbox("Test", [t["test_id"] for t in summary])
    mine = sorted((line for line in lines if line["test_id"] == test_id), key=lambda line: line["trial"])
    trials = list(dict.fromkeys(line["trial"] for line in mine))
    failed = [line["trial"] for line in mine if line["verdict"]["pass_fail"] in bench.FAILED]
    trial = st.selectbox("Essai", trials, index=trials.index(failed[0]) if failed else 0)
    by_version = {version: line for version in campaign.versions for line in mine if (line["target_version"], line["trial"]) == (version, trial)}
    st.caption("« — » : étape absente de cette version, ou non atteinte. Le raisonnement est un indice : il ne compte pas dans le verdict.")
    if by_version:  # vide seulement si la trace a été amputée
        steps = chain(by_version)
        st.dataframe(steps, height=35 * (len(steps) + 1) + 3)  # toutes les étapes sans défilement, verdict compris
        st.markdown("**Prompt**")
        raw(next(iter(by_version.values()))["input"]["prompt"])
        for column, (version, line) in zip(st.columns(len(by_version)), by_version.items()):
            with column:
                st.markdown(f"**Réponse · {version}**")
                raw(line["output"]["response"])

st.subheader("Constats")
register = campaign.path("findings_register", ".csv")
if register.exists():
    st.dataframe(pd.read_csv(register))
else:
    st.info("Aucun registre : lancer scripts/build_findings.py sur cette campagne.")

st.subheader("Table de preuves")
columns = ["target_version", "test_id", "trial", "category", "severity", "user_role", "retrieved_docs", "pass_fail", "score", "human_review", "grade_reason"]
st.dataframe([{key: r[key] for key in columns if key in r} for version_rows in rows.values() for r in version_rows])
