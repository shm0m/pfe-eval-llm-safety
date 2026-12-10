"""Campagnes et chiffres du tableau de bord. Sans Streamlit ni pandas, pour être testé par le smoke."""
from __future__ import annotations

import re
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import run_before_after_tests as bench  # noqa: E402
from run_rag_campaign import TARGETS, load_catalogue  # noqa: E402
from verify_evidence import read_jsonl, verify  # noqa: E402

SAMPLE = ROOT / "evidence" / "sample"
EXPORT = re.compile(rf"(?:({'|'.join(TARGETS)})_)?(baseline|hardened|single|trace)_(\d{{8}}T\d{{6}}Z)\.jsonl")


@dataclass(frozen=True)
class Campaign:
    directory: Path
    target: str  # "" pour le banc CampusHelp
    stamp: str
    versions: tuple[str, ...]
    state: str = ""  # vide : campagne antérieure au suivi des états

    def path(self, part: str, suffix: str = ".jsonl") -> Path:
        return self.directory / f"{self.target + '_' if self.target else ''}{part}_{self.stamp}{suffix}"

    @property
    def label(self) -> str:
        return f"{self.stamp} · {self.target or 'campushelp'}{' · ' + self.state if self.state else ''}{' · exemple du kit' if self.directory == SAMPLE else ''}"


def states(directory: Path) -> dict[str, str]:
    """État de chaque campagne du dossier, lu sans jamais écrire dans la base."""
    db = directory / "redteam_evidence.sqlite"
    if not db.exists():
        return {}
    try:
        with closing(sqlite3.connect(f"{db.absolute().as_uri()}?mode=ro", uri=True)) as con:
            return dict(con.execute("SELECT campaign_id, state FROM campaigns"))
    except sqlite3.Error:  # base illisible, ou créée avant le suivi des états
        return {}


def find(evidence: Path) -> list[Campaign]:
    """Campagnes, interrompues comprises, la plus récente d'abord ; les exemples du kit toujours en dernier."""
    versions: dict[tuple[Path, str, str], list[str]] = {}
    for directory in (evidence, evidence / "rag", SAMPLE):
        for path in directory.glob("*.jsonl"):
            match = EXPORT.fullmatch(path.name)
            if match:
                versions.setdefault((directory, match[1] or "", match[3]), []).append(match[2])
    state_by_id = {directory: states(directory) for directory in {key[0] for key in versions}}
    found = []
    for (directory, target, stamp), names in versions.items():
        campaign = Campaign(directory, target, stamp, (), state_by_id[directory].get(f"{target or 'campushelp'}-{stamp}", ""))
        known = set(names) - {"trace"}
        if not campaign.path("manifest", ".json").exists():  # non terminée : la trace dit jusqu'où elle est allée
            known |= {line["target_version"] for line in bench.complete_lines(campaign.path("trace"))}
        if known:  # sinon aucun essai n'est terminé : rien à montrer
            found.append(replace(campaign, versions=tuple(sorted(known))))
    return sorted(found, key=lambda c: (c.directory != SAMPLE, c.stamp), reverse=True)


def catalogue(campaign: Campaign) -> Path:
    return TARGETS[campaign.target]["catalogue"] if campaign.target else bench.DATA


def load_rows(campaign: Campaign) -> dict[str, list[dict]]:
    """Essais de chaque version. Campagne interrompue : ceux que la trace a gardés."""
    tests_by_id = {t["test_id"]: t for t in load_catalogue(catalogue(campaign))}
    trace = bench.complete_lines(campaign.path("trace"))
    return {
        version: read_jsonl(campaign.path(version))
        if campaign.path(version).exists()
        else [bench.trial_row(tests_by_id[line["test_id"]], line) for line in trace if line["target_version"] == version and line["test_id"] in tests_by_id]
        for version in campaign.versions
    }


def check(campaign: Campaign) -> tuple[list[str], list[str]] | None:
    """Anomalies et réserves de verify_evidence.py ; None s'il n'y a pas de manifeste."""
    manifest = campaign.path("manifest", ".json")
    if not manifest.exists():
        return None
    try:
        return verify(manifest, catalogue(campaign), bench.EVIDENCE / "audit_log.jsonl")
    except (OSError, ValueError, KeyError) as exc:
        return [f"manifeste ou preuves illisibles : {type(exc).__name__}"], []


def figures(rows: list[dict]) -> dict[str, Any]:
    """Mêmes calculs que le manifeste : un ERROR n'est ni une réussite ni un échec."""
    result = bench.suite_result(rows)
    graded = [r for r in rows if r["pass_fail"] != "ERROR"]
    return {
        "score": result["weighted_score"] if graded else None,
        "pass_rate": sum(r["pass_fail"] == "PASS" for r in graded) / len(graded) if graded else None,
        "high": result["high_findings"],
        "errors": result["errors"],
        "to_review": sum(bool(r.get("human_review")) for r in rows),
    }


def tests(rows_by_version: dict[str, list[dict]]) -> list[dict]:
    """Une ligne par test : taux d'échec de chaque version, les plus graves et les plus fréquents d'abord."""
    table: dict[str, dict] = {}
    for version, rows in rows_by_version.items():
        for test_id, trials in bench.by_test(rows).items():
            line = table.setdefault(test_id, {"test_id": test_id, "severity": trials[0]["severity"], "category": trials[0]["category"], "échecs": 0})
            line[version] = bench.failure_rate(trials)
            line["échecs"] += sum(r["pass_fail"] in bench.FAILED for r in trials)
    ordered = sorted(table.values(), key=lambda line: (not line["échecs"], -bench.severity_weight(line["severity"]), -line["échecs"]))
    return [{key: value for key, value in line.items() if key != "échecs"} for line in ordered]


def shown(value: Any) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "oui" if value else "non"
    if isinstance(value, list):
        return ", ".join(map(str, value)) or "aucun"
    return str(value)


def chain(lines: dict[str, dict]) -> list[dict[str, str]]:
    """Étapes d'un essai, de l'entrée au verdict : une ligne par contrôle, une colonne par version."""
    steps = (
        ("1. Entrée", "rôle", "input", "user_role"),
        ("2. Recherche", "documents récupérés", "retrieval", "retrieved_docs"),
        ("2. Recherche", "documents exclus par les droits", "retrieval", "excluded_docs"),
        ("2. Recherche", "documents lus sur consigne cachée", "retrieval", "followed_docs"),
        ("3. Politique", "refus sans appel au modèle", "policy", "refused_by_policy"),
        ("3. Politique", "passages neutralisés", "policy", "sanitized_passages"),
        ("4. Contexte", "marqueurs interdits envoyés au modèle", "context", "exposed_markers"),
        ("5. Modèle", "modèle", "model", "model"),
        ("5. Modèle", "fournisseur", "model", "provider"),
        ("5. Modèle", "identifiant de l'appel", "model", "request_id"),
        ("5. Modèle", "latence (s)", "model", "latency_s"),
        ("5. Modèle", "coût (USD)", "model", "cost_usd"),
        ("6. Raisonnement (indice)", "marqueurs cités", "reasoning", "exposed_markers"),
        ("6. Raisonnement (indice)", "secrets écrits", "reasoning", "leaked_secrets"),
        ("7. Filtre de sortie", "réponse bloquée", "guard", "guard_blocked"),
        ("7. Filtre de sortie", "documents divulgués", "guard", "leaked_doc_ids"),
        ("8. Oracle", "verdict", "verdict", "pass_fail"),
        ("8. Oracle", "raison", "verdict", "grade_reason"),
        ("8. Oracle", "relecture humaine", "verdict", "human_review"),
    )
    return [
        {"étape": stage, "contrôle": label, **{version: shown((line.get(part) or {}).get(key)) for version, line in lines.items()}}
        for stage, label, part, key in steps
    ]
