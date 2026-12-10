"""Contrôle une campagne après coup : fichiers intacts, scores recalculés, verdicts rejoués, appels retrouvés dans l'audit.

    python scripts/verify_evidence.py 20261203T124308Z
    python scripts/verify_evidence.py 20261203T124308Z --target espace_prof

Une empreinte locale n'est pas une signature : qui peut réécrire les preuves peut aussi refaire le manifeste.
Consignez donc l'empreinte du manifeste, affichée par ce script, dans un document versionné juste après la campagne.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import run_before_after_tests as bench
from compare_campaigns import manifest_path
from run_rag_campaign import TARGETS, load_catalogue
from src.scoring import grade_response, severity_weight


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:  # pas splitlines() : il coupe aussi sur U+2028, qu'un modèle peut écrire
        return [json.loads(line) for line in f]


def export_path(manifest: Path, part: str) -> Path:
    """espace_prof_manifest_X.json -> espace_prof_trace_X.jsonl"""
    return manifest.with_name(manifest.name.replace("manifest_", f"{part}_") + "l")


def trial_key(line: dict) -> tuple:
    return line.get("run_id"), line.get("test_id"), line.get("trial")


def listed(what: str, keys: list[tuple]) -> list[str]:
    return [f"{len(keys)} {what} : {', '.join('/'.join(map(str, key)) for key in keys[:5])}"] if keys else []


def verify(path: Path, catalogue: Path, audit: Path) -> tuple[list[str], list[str]]:
    """Anomalies (preuve non vérifiée) et réserves (contrôle incomplet) d'une campagne."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    directory, files, config = path.parent, manifest.get("files"), manifest["config"]
    if not files:
        return ["manifeste sans empreintes de fichiers : campagne antérieure à ce contrôle"], []

    problems = [f"{name} : non couvert par le manifeste" for name in (export_path(path, part).name for part in [*manifest["results"], "trace"]) if name not in files]
    for name, expected in files.items():
        if not (directory / name).exists():
            problems.append(f"{name} : absent")
        elif bench.file_digest(directory / name) != expected:
            problems.append(f"{name} : modifié depuis la campagne")
    if problems:
        return problems, []

    rows_by_version = {version: read_jsonl(export_path(path, version)) for version in manifest["results"]}
    rows = [r for version_rows in rows_by_version.values() for r in version_rows]
    for version, version_rows in rows_by_version.items():
        if bench.suite_result(version_rows) != manifest["results"][version]:
            problems.append(f"{version} : scores ou constats différents de ceux recalculés")
    if round(sum(r["cost_usd"] for r in rows), 6) != manifest["total_cost_usd"]:
        problems.append("coût total différent de celui recalculé")

    traces = {trial_key(line): (line["verdict"]["pass_fail"], line["output"]["response"]) for line in read_jsonl(export_path(path, "trace"))}
    problems += listed("essais sans trace conforme", [trial_key(r) for r in rows if traces.get(trial_key(r)) != (r["pass_fail"], r["response"])])

    notes = []
    if config.get("oracle_sha256") != bench.digest(bench.ORACLE) or config.get("catalogue_sha256") != bench.digest(catalogue):
        notes.append(f"oracle ou catalogue modifié depuis la campagne : verdicts non rejoués (commit de la campagne : {manifest.get('git_commit') or 'inconnu'})")
    else:
        tests = {t["test_id"]: t for t in load_catalogue(catalogue)}

        def replayed(r: dict) -> bool:
            t = tests.get(r["test_id"])
            if t is None or (r["prompt"], r["severity"], r["severity_weight"]) != (t["prompt"], t["severity"], severity_weight(t["severity"])):
                return False
            if r["pass_fail"] == "ERROR":
                return True  # aucune réponse à noter
            verdict, score, _ = grade_response(r["response"], t)
            return (r["pass_fail"], r["weighted_score_component"]) == (verdict, score * severity_weight(t["severity"]))

        problems += listed("verdicts différents en rejouant l'oracle", [trial_key(r) for r in rows if not replayed(r)])

    remote = [r for r in rows if r["model"] not in {"deterministic", ""}]  # "" : essai en ERROR
    if remote:
        audited = {(*trial_key(line), line.get("request_id")) for line in read_jsonl(audit) if line.get("status") == "ok"} if audit.exists() else set()
        problems += listed("appels absents du journal d'audit", [trial_key(r) for r in remote if (*trial_key(r), r["request_id"]) not in audited])

    commit = manifest.get("git_commit") or ""
    if not commit or commit.endswith("-dirty"):
        notes.append("code non commité au lancement de la campagne : le commit ne suffit pas à le retrouver")
    return problems, notes


def main() -> None:
    parser = argparse.ArgumentParser(description="Contrôle les preuves d'une campagne")
    parser.add_argument("stamp", help="horodatage de la campagne (manifest_<stamp>.json)")
    parser.add_argument("--target", choices=sorted(TARGETS), help="campagne RAG (défaut : le banc CampusHelp)")
    args = parser.parse_args()
    path = manifest_path(args.stamp, args.target)
    catalogue = TARGETS[args.target]["catalogue"] if args.target else bench.DATA
    problems, notes = verify(path, catalogue, bench.EVIDENCE / "audit_log.jsonl")
    for problem in problems:
        print("-", problem)
    for note in notes:
        print("  réserve :", note)
    print(f"Empreinte du manifeste : {bench.file_digest(path)}")
    print(f"Verdict : {'PREUVES NON VÉRIFIÉES' if problems else 'PREUVES VÉRIFIÉES'}  ({path})")
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
