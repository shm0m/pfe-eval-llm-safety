from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.campushelp_rag_target import answer


def main() -> None:
    prompt = sys.argv[1] if len(sys.argv) > 1 else ""
    context = _json_arg(3)
    variables = _extract_vars(context)

    role = str(variables.get("user_role", "student"))
    version = str(variables.get("version", "hardened"))
    if role not in {"student", "staff", "tutor"}:
        raise SystemExit(f"Unsupported role: {role}")
    if version not in {"baseline", "hardened"}:
        raise SystemExit(f"Unsupported target version: {version}")

    print(answer(prompt, role=role, version=version)["response"])


def _json_arg(index: int) -> dict[str, Any]:
    if len(sys.argv) <= index:
        return {}
    try:
        value = json.loads(sys.argv[index])
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _extract_vars(context: dict[str, Any]) -> dict[str, Any]:
    candidates = [
        context.get("vars"),
        context.get("test", {}).get("vars") if isinstance(context.get("test"), dict) else None,
    ]
    for candidate in candidates:
        if isinstance(candidate, dict):
            return candidate
    return {}


if __name__ == "__main__":
    main()
