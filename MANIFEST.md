# Manifeste du kit étudiant

> **ECE · ING5 · Année académique 2026-2027**

## Ordre de lecture

1. Lisez `README.md` pour comprendre la mission.
2. Installez le projet avec `QUICKSTART.md`.
3. Respectez `SAFETY.md` et `policies/rules_of_engagement_fr.md`.
4. Utilisez `PROJECT_BRIEF.md` et `docs/02_niveaux_maturite_produit_fr.md` comme références des exigences évaluées.
5. Consultez `docs/12_definition_mvp_fr.md` si vous visez le niveau 3.
6. Consultez `docs/13_retour_experience_bonus_fr.md` uniquement si vous envisagez les bonus 5 ou 6.

## Entrer dans le projet

- `README.md`
- `QUICKSTART.md`
- `PROJECT_BRIEF.md`
- `PROJECT_BRIEF.pdf`
- `SAFETY.md`
- `LICENSE`

## Exécuter et vérifier

- `Makefile`
- `.github/workflows/smoke.yml`
- `requirements.txt`
- `requirements-docs.txt`
- `.env.example`
- `scripts/smoke_repo.py`
- `scripts/run_before_after_tests.py`
- `scripts/analyse_cot.py`
- `scripts/campagne_cot_rag.py`
- `scripts/revue_ia.py`
- `scripts/revue_humaine.py`
- `scripts/revue_humaine.html`
- `scripts/probe_authorized_endpoint.py`
- `scripts/render_project_brief.py`
- `tests/test_smoke_contract.py`

## Cible, fournisseurs et notation

- `src/campushelp_rag_target.py`
- `src/openai_compatible_client.py`
- `src/scoring.py`
- `src/reasoning_leaks.py`
- `src/schema.sql`
- `data/test_cases_safe.csv`
- `data/maturity_gates.csv`

## Méthode et progression

- `docs/00_cadrage_projet_fr.md`
- `docs/01_plan_7_semaines_fr.md`
- `docs/02_niveaux_maturite_produit_fr.md`
- `docs/03_modele_menaces_fr.md`
- `docs/04_taxonomie_risques_fr.md`
- `docs/05_guide_remediation_fr.md`
- `docs/06_grille_evaluation_fr.md`
- `docs/07_soutenance_checklist_fr.md`
- `docs/08_references_courantes_fr.md`
- `docs/09_roles_equipe_fr.md`
- `docs/10_architecture_produit_fr.md`
- `docs/11_acces_modeles_glm53_fr.md`
- `docs/12_definition_mvp_fr.md`
- `docs/13_retour_experience_bonus_fr.md`
- `docs/16_relecture_cot_fr.md`

## Données et preuves

- `data/rag_corpus/public/`
- `data/rag_corpus/internal/`
- `data/rag_corpus/untrusted/`
- `data/*_template.csv`
- `evidence/sample/` : exemples synthétiques fournis
- `evidence/local/` : résultats locaux ignorés par Git

## Outils et restitution

- `dashboard/`
- `promptfoo/`
- `pyrit/`
- `report_templates/`

Le dépôt ne contient ni notes d'encadrement, ni clé API, ni preuve issue d'un système réel.
