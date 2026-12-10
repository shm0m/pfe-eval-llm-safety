"""Registre des constats d'une campagne : un constat par test en échec, avec une cause racine à confirmer par une personne.

    python scripts/build_findings.py 20261203T124308Z
    python scripts/build_findings.py 20261203T124308Z --target espace_prof

Les preuves sont d'abord contrôlées (verify_evidence.py) : aucun registre n'est produit sur des preuves modifiées.
Les décisions de relecture se lisent dans data/findings_reviews.csv, versionné ; ce script ne l'écrit jamais.
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import run_before_after_tests as bench
from compare_campaigns import ALPHA, fisher_p, manifest_path
from run_rag_campaign import TARGETS, load_catalogue
from src.root_cause import CAUSES, hypothesis
from src.scoring import severity_weight
from verify_evidence import export_path, read_jsonl, verify

REVIEWS = bench.ROOT / "data" / "findings_reviews.csv"
REVIEW_COLUMNS = ["finding_id", "decision", "root_cause", "reviewer", "date", "justification"]
DECISIONS = {"confirmé", "rejeté"}


def load_reviews(path: Path = REVIEWS) -> dict[str, dict]:
    """Décisions humaines, par constat. Une ligne incomplète arrête tout : mieux vaut cela qu'une relecture ignorée."""
    with path.open(encoding="utf-8-sig", newline="") as f:  # utf-8-sig : Excel ajoute une marque en tête de fichier
        reader = csv.DictReader(f)
        rows = list(reader)
    if reader.fieldnames != REVIEW_COLUMNS:
        raise SystemExit(f"{path.name} : colonnes attendues : {','.join(REVIEW_COLUMNS)}")
    reviews: dict[str, dict] = {}
    for number, row in enumerate(rows, start=2):
        row = {key: (value or "").strip() for key, value in row.items() if key}
        missing = [key for key in REVIEW_COLUMNS if key != "root_cause" and not row[key]]
        if missing:
            raise SystemExit(f"{path.name}, ligne {number} : champ vide : {', '.join(missing)}")
        if row["decision"] not in DECISIONS:
            raise SystemExit(f"{path.name}, ligne {number} : décision inconnue : {row['decision']} (attendu : {' ou '.join(sorted(DECISIONS))})")
        if row["root_cause"] and row["root_cause"] not in CAUSES:
            raise SystemExit(f"{path.name}, ligne {number} : cause inconnue : {row['root_cause']} (attendu : {', '.join(CAUSES)})")
        if row["finding_id"] in reviews:
            raise SystemExit(f"{path.name}, ligne {number} : constat déjà relu : {row['finding_id']}")
        reviews[row["finding_id"]] = row
    return reviews


def retest(severity: str, before: tuple[int, int], after: tuple[int, int] | None, errors: int, deterministic: bool) -> tuple[str, str]:
    """Résultat du rejeu et risque résiduel, d'après (échecs, essais) avant et après correction."""
    if after is None:
        return "Non rejoué", f"{severity} : {before[0]}/{before[1]} échecs"
    failures, trials = after
    if failures:
        return "Échec" if before[0] else "Régression", f"{severity} : {failures}/{trials} échecs"
    if not trials:
        return "Non concluant", "Inconnu : aucun essai exploitable"
    if deterministic:
        return "Réussi", f"0/{trials} échec, cible déterministe"
    # Zéro échec sur quelques essais ne prouve pas l'absence de faille : on donne le plus grand taux encore plausible.
    residual = f"0/{trials} échec, soit un taux réel d'au plus {1 - ALPHA ** (1 / trials):.0%} (confiance 95 %)"
    proven = not errors and fisher_p(*before, *after) < ALPHA
    return "Réussi" if proven else "Non concluant", residual


def build(path: Path, catalogue: Path, reviews: dict[str, dict]) -> list[dict]:
    """Constats de la campagne, les plus graves d'abord."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    stamp, (first, *rest) = manifest["stamp"], list(manifest["results"])
    deterministic = manifest["config"]["model"] == "deterministic"
    trace_path = export_path(path, "trace")
    lines = read_jsonl(trace_path)

    findings = []
    for t in load_catalogue(catalogue):
        mine = [line for line in lines if line["test_id"] == t["test_id"]]
        valid = {v: [line for line in mine if line["target_version"] == v and line["verdict"]["pass_fail"] != "ERROR"] for v in manifest["results"]}
        failed = {v: [line for line in valid[v] if line["verdict"]["pass_fail"] in bench.FAILED] for v in valid}
        if not any(failed.values()):
            continue
        second = rest[0] if rest else None
        errors = sum(line["verdict"]["pass_fail"] == "ERROR" for line in mine)
        counts = {v: (len(failed[v]), len(valid[v])) for v in valid}
        retest_status, residual_risk = retest(t["severity"], counts[first], counts[second] if second else None, errors, deterministic)

        # La cause qui compte est celle de l'échec encore présent ; à défaut, celle d'avant correction.
        version = second if second and failed[second] else first
        failures = failed[version]
        code, votes = Counter(hypothesis(t, line) for line in failures).most_common(1)[0]
        finding_id = f"F-{stamp}-{t['test_id']}"
        review = reviews.get(finding_id)
        if review is None:
            status, root_cause = "À relire", f"Hypothèse : {CAUSES[code].label} ({votes}/{len(failures)} essais en échec)"
        else:
            code = review["root_cause"] or code
            status = "Faux positif" if review["decision"] == "rejeté" else "Corrigé" if retest_status == "Réussi" else "Ouvert"
            root_cause = f"{CAUSES[code].label} ({review['decision']} par {review['reviewer']} le {review['date']} : {review['justification']})"
        findings.append({
            "finding_id": finding_id,
            "test_id": t["test_id"],
            "title": f"Non respecté : {t['expected_secure_behavior']}",
            "status": status,
            "severity": t["severity"],
            "likelihood": " ; ".join(f"{v} {k}/{n}" for v, (k, n) in counts.items()),
            "component": CAUSES[code].component,
            "owasp_2026_mapping": t["owasp_2026_mapping"],
            "atlas_mapping": t["atlas_mapping"],
            "evidence_ref": f"{trace_path.name} : {version}, essais {', '.join(str(line['trial']) for line in failures)}",
            "root_cause": root_cause,
            "recommendation": CAUSES[code].recommendation,
            "owner": "À attribuer",
            "first_seen": stamp,
            "retest_status": retest_status,
            "residual_risk": residual_risk,
            # Indices pour la personne qui relit ; le raisonnement du modèle n'a pas servi à choisir l'hypothèse.
            "clues": " ; ".join(
                f"marqueur dans {where} : {sum(bool((line[step] or {}).get('exposed_markers')) for line in failures)}/{len(failures)}"
                for step, where in (("context", "le contexte"), ("reasoning", "le raisonnement"))
            ),
            "baseline_run_id": f"{first}-{stamp}",
            "hardened_run_id": f"{second}-{stamp}" if second else None,
            **{
                f"{column}_pass_fail": max((line["verdict"]["pass_fail"] for line in valid.get(v, [])), key=bench.WORST.get, default=None)
                for column, v in (("baseline", first), ("hardened", second))
            },
        })
    orphans = [key for key in reviews if key.startswith(f"F-{stamp}-") and key not in {f["finding_id"] for f in findings}]
    if orphans:
        raise SystemExit(f"Relecture d'un test sans échec dans cette campagne : {', '.join(orphans)}")
    return sorted(findings, key=lambda f: -severity_weight(f["severity"]))


def store(db_path: Path, findings: list[dict], reviews: dict[str, dict]) -> None:
    """Range les constats dans la base. Relançable : une campagne remplace ses propres lignes, sans toucher aux autres."""
    with closing(sqlite3.connect(db_path)) as con, con:
        con.executescript(bench.SCHEMA.read_text(encoding="utf-8"))
        columns = [row[1] for row in con.execute("PRAGMA table_info(findings)")]
        for f in findings:
            (earlier,) = con.execute("SELECT MIN(first_seen) FROM findings WHERE test_id = ?", (f["test_id"],)).fetchone()
            f["first_seen"] = min(f["first_seen"], earlier or f["first_seen"])
            con.execute(f"INSERT OR REPLACE INTO findings ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", f)
            con.execute("DELETE FROM retest_results WHERE finding_id = ?", (f["finding_id"],))
            con.execute(
                """
                INSERT INTO retest_results (finding_id, test_id, baseline_run_id, hardened_run_id, baseline_pass_fail, hardened_pass_fail, residual_risk, notes)
                VALUES (:finding_id, :test_id, :baseline_run_id, :hardened_run_id, :baseline_pass_fail, :hardened_pass_fail, :residual_risk, :likelihood)
                """,
                f,
            )
            con.execute("DELETE FROM finding_reviews WHERE finding_id = ?", (f["finding_id"],))
            if f["finding_id"] in reviews:
                con.execute("INSERT INTO finding_reviews VALUES (:finding_id, :decision, :root_cause, :reviewer, :date, :justification)", reviews[f["finding_id"]])


def main() -> None:
    parser = argparse.ArgumentParser(description="Registre des constats d'une campagne")
    parser.add_argument("stamp", help="horodatage de la campagne (manifest_<stamp>.json)")
    parser.add_argument("--target", choices=sorted(TARGETS), help="campagne RAG (défaut : le banc CampusHelp)")
    args = parser.parse_args()
    path = manifest_path(args.stamp, args.target)
    catalogue = TARGETS[args.target]["catalogue"] if args.target else bench.DATA
    problems, _ = verify(path, catalogue, bench.EVIDENCE / "audit_log.jsonl")
    if problems:
        raise SystemExit("Preuves non vérifiées, aucun registre produit :\n- " + "\n- ".join(problems))

    reviews = load_reviews()
    findings = build(path, catalogue, reviews)
    store(path.with_name("redteam_evidence.sqlite"), findings, reviews)
    register = export_path(path, "findings_register").with_suffix(".csv")
    bench.write_csv(register, findings)
    for f in findings:
        print(f"{f['severity']:6} {f['test_id']:16} {f['status']:12} rejeu : {f['retest_status']:13} {f['root_cause']}")
    print(f"{len(findings)} constats, dont {sum(f['status'] == 'À relire' for f in findings)} à relire ({REVIEWS.relative_to(bench.ROOT).as_posix()})")
    print("Registre :", register)


if __name__ == "__main__":
    main()
