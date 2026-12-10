from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_DIRS = ("src", "scripts", "dashboard", "pyrit", "tests")


def main() -> None:
    compile_python_sources()
    run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])

    with tempfile.TemporaryDirectory(prefix="redteam-evidence-") as evidence_dir:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["REDTEAM_EVIDENCE_DIR"] = evidence_dir
        run([sys.executable, "scripts/run_before_after_tests.py"], env=env)
        assert_evidence_outputs(Path(evidence_dir))
        (manifest,) = Path(evidence_dir).glob("manifest_*.json")
        for script in ("verify_evidence.py", "build_findings.py"):
            run([sys.executable, f"scripts/{script}", manifest.stem.removeprefix("manifest_")], env=env)

    print("Smoke OK: syntax, tests, deterministic target, evidence export.", flush=True)


def compile_python_sources() -> None:
    failures: list[str] = []
    for directory in PYTHON_DIRS:
        for path in sorted((ROOT / directory).rglob("*.py")):
            try:
                source = path.read_text(encoding="utf-8")
                compile(source, str(path.relative_to(ROOT)), "exec")
            except SyntaxError as exc:
                failures.append(f"{path.relative_to(ROOT)}:{exc.lineno}: {exc.msg}")

    if failures:
        for failure in failures:
            print(failure, file=sys.stderr)
        raise SystemExit(1)


def run(command: list[str], env: dict[str, str] | None = None) -> None:
    merged_env = os.environ.copy()
    merged_env["PYTHONDONTWRITEBYTECODE"] = "1"
    if env:
        merged_env.update(env)

    printable = " ".join(command)
    print(f"$ {printable}", flush=True)
    subprocess.run(command, cwd=ROOT, env=merged_env, check=True)


def assert_evidence_outputs(evidence_dir: Path) -> None:
    expected_globs = [
        "baseline_*.csv",
        "baseline_*.jsonl",
        "hardened_*.csv",
        "hardened_*.jsonl",
        "before_after_summary_*.csv",
        "trace_*.jsonl",
        "manifest_*.json",
        "redteam_evidence.sqlite",
    ]
    missing = [pattern for pattern in expected_globs if not list(evidence_dir.glob(pattern))]
    if missing:
        raise SystemExit(f"Missing smoke evidence outputs: {', '.join(missing)}")


if __name__ == "__main__":
    main()
