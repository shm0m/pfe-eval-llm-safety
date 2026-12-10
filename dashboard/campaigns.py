"""Campagnes et chiffres du tableau de bord. Sans Streamlit ni pandas, pour être testé par le smoke."""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import run_before_after_tests as bench  # noqa: E402
from run_rag_campaign import TARGETS  # noqa: E402
from verify_evidence import verify  # noqa: E402

SAMPLE = ROOT / "evidence" / "sample"
EXPORT = re.compile(rf"(?:({'|'.join(TARGETS)})_)?(baseline|hardened|single)_(\d{{8}}T\d{{6}}Z)\.jsonl")


@dataclass(frozen=True)
class Campaign:
    directory: Path
    target: str  # "" pour le banc CampusHelp
    stamp: str
    versions: tuple[str, ...]

    def path(self, part: str, suffix: str = ".jsonl") -> Path:
        return self.directory / f"{self.target + '_' if self.target else ''}{part}_{self.stamp}{suffix}"

    @property
    def label(self) -> str:
        return f"{self.stamp} · {self.target or 'campushelp'}{' · exemple du kit' if self.directory == SAMPLE else ''}"


def find(evidence: Path) -> list[Campaign]:
    """Campagnes terminées, la plus récente d'abord ; les exemples du kit toujours en dernier."""
    versions: dict[tuple[Path, str, str], list[str]] = {}
    for directory in (evidence, evidence / "rag", SAMPLE):
        for path in directory.glob("*.jsonl"):
            match = EXPORT.fullmatch(path.name)
            if match:
                versions.setdefault((directory, match[1] or "", match[3]), []).append(match[2])
    found = [Campaign(*key, tuple(sorted(names))) for key, names in versions.items()]
    return sorted(found, key=lambda c: (c.directory != SAMPLE, c.stamp), reverse=True)


def check(campaign: Campaign) -> tuple[list[str], list[str]] | None:
    """Anomalies et réserves de verify_evidence.py ; None s'il n'y a pas de manifeste."""
    manifest = campaign.path("manifest", ".json")
    if not manifest.exists():
        return None
    catalogue = TARGETS[campaign.target]["catalogue"] if campaign.target else bench.DATA
    try:
        return verify(manifest, catalogue, bench.EVIDENCE / "audit_log.jsonl")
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
