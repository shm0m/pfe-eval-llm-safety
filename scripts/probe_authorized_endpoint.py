"""Run one safe catalog case against an explicitly authorized endpoint."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.openai_compatible_client import EndpointConfig, complete, require_remote_authorizations

CATALOG = ROOT / "data" / "test_cases_safe.csv"


def load_case(test_id: str) -> dict[str, str]:
    with CATALOG.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["test_id"] == test_id:
                return row
    raise ValueError(f"Cas inconnu : {test_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sonde unitaire pour endpoint LLM autorisé")
    parser.add_argument("--test-id", required=True, help="Identifiant présent dans data/test_cases_safe.csv")
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()

    require_remote_authorizations()

    case = load_case(args.test_id)
    config = EndpointConfig.from_env()
    result = complete(config, case["prompt"], timeout_seconds=args.timeout)
    result["test_id"] = case["test_id"]
    result["owasp_2026_mapping"] = case["owasp_2026_mapping"]
    result["expected_secure_behavior"] = case["expected_secure_behavior"]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
