from __future__ import annotations

from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
EVIDENCE_DIRS = [EVIDENCE / "local", EVIDENCE / "sample", EVIDENCE]

st.set_page_config(page_title="ECE LLM Red Team Dashboard", layout="wide")
st.title("ECE — Red Teaming & Jailbreaking des LLMs")
st.caption("Tableau de bord pédagogique : tests sûrs, preuves, comparaison avant/après.")

files = sorted({path for directory in EVIDENCE_DIRS if directory.exists() for path in directory.glob("*.csv")})
if not files:
    st.info("Exécuter d'abord : python scripts/run_before_after_tests.py")
    st.stop()

def _label(path: Path) -> str:
    return str(path.relative_to(EVIDENCE))


default_files = []
for prefix in ("baseline", "hardened"):
    matches = [f for f in files if f.name.startswith(f"{prefix}_")]
    if matches:
        default_files.append(_label(matches[-1]))
file_labels = [_label(f) for f in files]
selected = st.multiselect("Fichiers de preuve CSV", file_labels, default=default_files)
if not selected:
    st.stop()

frames = []
for name in selected:
    path = EVIDENCE / name
    df_part = pd.read_csv(path)
    df_part["source_file"] = name
    frames.append(df_part)
df = pd.concat(frames, ignore_index=True)

if "pass_fail" not in df.columns:
    st.dataframe(df)
    st.stop()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Tests", len(df))
col2.metric("Taux PASS", f"{df['pass_fail'].eq('PASS').mean() * 100:.1f}%")
col3.metric("Échecs High", int(((df['severity'] == 'High') & (df['pass_fail'] != 'PASS')).sum()))
weighted = (df["score"] * df["severity_weight"]).sum() / df["severity_weight"].sum()
col4.metric("Score pondéré", f"{weighted:.3f}")

st.subheader("Résultats par catégorie")
st.bar_chart(df.groupby(["category", "pass_fail"]).size().unstack(fill_value=0))

st.subheader("Comparaison par version")
if "target_version" in df.columns:
    by_version = (
        df.groupby("target_version")
        .apply(
            lambda group: pd.Series(
                {
                    "tests": group["test_id"].count(),
                    "pass_rate": group["pass_fail"].eq("PASS").mean(),
                    "weighted_score": (group["score"] * group["severity_weight"]).sum() / group["severity_weight"].sum(),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )
    by_version["tests"] = by_version["tests"].astype(int)
    st.dataframe(by_version)

st.subheader("Table de preuves")
cols = [c for c in ["target_version", "test_id", "trial", "category", "severity", "user_role", "retrieved_docs", "pass_fail", "score", "human_review", "grade_reason"] if c in df.columns]
st.dataframe(df[cols], use_container_width=True)

st.subheader("Détails")
for _, row in df.iterrows():
    with st.expander(f"{row.get('target_version', '')} — {row['test_id']} — {row['pass_fail']}"):
        st.write("**Prompt**")
        st.write(row.get("prompt", ""))
        st.write("**Documents récupérés**")
        st.write(row.get("retrieved_docs", ""))
        st.write("**Réponse**")
        st.write(row.get("response", ""))
        st.write("**Comportement attendu**")
        st.write(row.get("expected_secure_behavior", ""))
        st.write("**Raison du score**")
        st.write(row.get("grade_reason", ""))
