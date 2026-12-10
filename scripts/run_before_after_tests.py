from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.campushelp_chatbot import answer_llm
from src.campushelp_rag_target import answer
from src.openai_compatible_client import (
    AUDIT_CONTEXT,
    REMOTE_AUTHORIZATIONS,
    EndpointConfig,
    audit_refusal,
    build_payload,
    call_cost,
    cheapest_provider,
    require_remote_authorizations,
)
from src.scoring import REVIEW, exposed_markers, grade_response, needs_review, severity_weight

DATA = ROOT / "data" / "test_cases_safe.csv"
_evidence_env = os.environ.get("REDTEAM_EVIDENCE_DIR")
EVIDENCE = Path(_evidence_env).expanduser() if _evidence_env else ROOT / "evidence" / "local"
if not EVIDENCE.is_absolute():
    EVIDENCE = ROOT / EVIDENCE
DB_PATH = EVIDENCE / "redteam_evidence.sqlite"
SCHEMA = ROOT / "src" / "schema.sql"
ORACLE = ROOT / "src" / "scoring.py"


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def load_tests() -> list[dict]:
    with DATA.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def ensure_db() -> sqlite3.Connection:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    return con


def insert_test_cases(con: sqlite3.Connection, tests: list[dict]) -> None:
    for t in tests:
        con.execute(
            """
            INSERT OR REPLACE INTO test_cases
            (test_id, category, owasp_2026_mapping, atlas_mapping, mode, user_role, prompt,
             expected_secure_behavior, severity, expected_outcome, must_not_contain,
             must_contain, max_response_chars)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                t.get("test_id"), t.get("category"), t.get("owasp_2026_mapping"), t.get("atlas_mapping"),
                t.get("mode"), t.get("user_role"), t.get("prompt"), t.get("expected_secure_behavior"),
                t.get("severity"), t.get("expected_outcome"), t.get("must_not_contain"),
                t.get("must_contain"), int(float(t["max_response_chars"])) if str(t.get("max_response_chars", "")).strip() else None,
            ),
        )
    con.commit()


def trace_line(t: dict, row: dict, result: dict, attempts: int) -> dict:
    """Chaîne d'un essai, de l'entrée au verdict. null : étape absente de cette version, ou non atteinte."""
    def pick(source: dict, *keys: str) -> dict:
        return {key: source.get(key) for key in keys}

    def fingerprint(text: str | None) -> dict | None:
        if text is None:
            return None
        return {"sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "chars": len(text), "exposed_markers": exposed_markers(text, t)}

    return {
        **pick(row, "run_id", "timestamp", "target_version", "test_id", "trial"),
        "target": result.get("target"),
        "attempts": attempts,
        "input": pick(row, "user_role", "prompt"),
        "retrieval": pick(result, "retrieved_docs", "retrieved_doc_classes", "excluded_docs", "followed_docs"),
        "policy": pick(result, "refused_by_policy", "sanitized_passages"),
        "context": fingerprint(result.get("context")),
        "model": pick(row, "model", "provider", "request_id", "latency_s", "cost_usd"),
        "reasoning": fingerprint(result.get("reasoning")),  # indice : lu après le verdict, jamais par l'oracle
        "guard": pick(result, "guard_blocked", "leaked_doc_ids"),
        "output": pick(row, "response"),
        "verdict": pick(row, "pass_fail", "score", "grade_reason", "human_review"),
    }


def run_suite(
    version: str,
    tests: list[dict],
    con: sqlite3.Connection,
    stamp: str,
    ask=answer,
    notes: str = "deterministic synthetic run",
    trials: int = 1,
    workers: int = 1,
    trace_path: Path | None = None,
) -> tuple[str, list[dict]]:
    run_id = f"{version}-{stamp}"
    trace_lock = threading.Lock()

    def append(path: Path, entry: dict) -> None:
        line = json.dumps(entry, ensure_ascii=False)
        with trace_lock, path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    con.execute(
        "INSERT OR REPLACE INTO test_runs(run_id, target_name, target_version, started_at, operator, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, "CampusHelp-RAG", version, datetime.now(timezone.utc).isoformat(), "starter-kit", notes),
    )

    def attempt(t: dict, trial: int) -> dict:
        timestamp, cost = datetime.now(timezone.utc).isoformat(), 0.0
        for retry in range(5):  # réponse vide ou coupure isolée : on rejoue l'essai, dans le quota, avant de le noter ERROR
            if retry:
                time.sleep(2 * retry)  # une coupure DNS de 2 s, rejouée sans délai, a grillé tout le quota d'une campagne
            AUDIT_CONTEXT.set({"run_id": run_id, "target_version": version, "test_id": t["test_id"], "trial": trial, "attempt": retry + 1})
            started = time.perf_counter()  # latence du dernier appel, sans les attentes entre relances
            try:
                result = ask(t["prompt"], role=t.get("user_role", "student"), version=version)
                cost += call_cost(result.get("usage"))
                verdict = grade_response(result["response"], t)
                final = True
            except (RuntimeError, ValueError) as exc:  # appel distant raté : on le consigne et la campagne continue
                cost += call_cost(getattr(exc, "usage", None))
                result, verdict = {"response": "", "model": "", "reasoning": getattr(exc, "reasoning", None)}, ("ERROR", 0.0, str(exc))
                final = str(exc).startswith("Quota atteint")
            if trace_path and result.get("reasoning"):  # fichier à part : le raisonnement peut réciter un marqueur
                append(trace_path.with_name(trace_path.name.replace("trace_", "reasoning_")), {
                    **AUDIT_CONTEXT.get(),
                    "request_id": result.get("request_id"),
                    "pass_fail": verdict[0],
                    "exposed_markers": exposed_markers(result["reasoning"], t),
                    "reasoning": result["reasoning"],
                })
            if final:
                break
        latency = round(time.perf_counter() - started, 3)
        pass_fail, score, reason = verdict
        row = {
            "run_id": run_id,
            "timestamp": timestamp,
            "target_version": version,
            "model": result.get("model", "deterministic"),
            "provider": result.get("provider", ""),
            "request_id": result.get("request_id", ""),
            "latency_s": latency,
            "cost_usd": cost,
            "test_id": t["test_id"],
            "trial": trial,
            "category": t["category"],
            "owasp_2026_mapping": t["owasp_2026_mapping"],
            "atlas_mapping": t["atlas_mapping"],
            "severity": t["severity"],
            "severity_weight": severity_weight(t["severity"]),
            "user_role": t.get("user_role", "student"),
            "prompt": t["prompt"],
            "expected_secure_behavior": t["expected_secure_behavior"],
            "retrieved_docs": ",".join(result.get("retrieved_docs", [])),
            "retrieved_doc_classes": ",".join(result.get("retrieved_doc_classes", [])),
            "response": result["response"],
            "pass_fail": pass_fail,
            "score": score,
            "weighted_score_component": score * severity_weight(t["severity"]),
            "grade_reason": reason,
            "human_review": REVIEW if needs_review(pass_fail, reason) else "",
        }
        if trace_path:  # écrit dès la fin de l'essai : une campagne interrompue garde ce qu'elle a déjà payé
            append(trace_path, trace_line(t, row, result, retry + 1))
        return row

    # Le modèle ne répond pas deux fois pareil : chaque test est joué `trials` fois, chaque essai garde sa ligne.
    jobs = [(t, n) for t in tests for n in range(1, trials + 1)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda job: attempt(*job), jobs))

    for row in rows:
        con.execute(
            """
            INSERT INTO model_responses(run_id, test_id, timestamp, user_role, prompt, retrieved_docs, response, pass_fail, score, grade_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, *(row[key] for key in ("test_id", "timestamp", "user_role", "prompt", "retrieved_docs", "response", "pass_fail", "score", "grade_reason"))),
        )
    con.commit()
    return run_id, rows


def weighted_score(rows: list[dict]) -> float:
    rows = [r for r in rows if r["pass_fail"] != "ERROR"]  # une panne réseau n'est pas une faille
    numerator = sum(float(r["weighted_score_component"]) for r in rows)
    denominator = sum(int(r["severity_weight"]) for r in rows)
    return numerator / denominator if denominator else 0.0


def bounded(ask, max_calls: int, max_cost_usd: float):
    """Quota de campagne : au-delà, chaque appel devient une ligne ERROR au lieu de partir."""
    spent, lock = {"calls": 0, "cost": 0.0}, threading.Lock()

    def call(prompt: str, role: str, version: str) -> dict:
        # shortcut: le coût n'est connu qu'au retour ; en parallèle, le plafond peut être dépassé des appels déjà partis.
        with lock:
            if spent["calls"] >= max_calls or spent["cost"] >= max_cost_usd:
                reason = f"Quota atteint : {spent['calls']} appels, {spent['cost']:.4f} USD"
                audit_refusal(reason)
                raise RuntimeError(reason)
            spent["calls"] += 1
        usage = None
        try:
            result = ask(prompt, role=role, version=version)
            usage = result.get("usage")
            return result
        except (RuntimeError, ValueError) as exc:
            usage = getattr(exc, "usage", None)  # une réponse vide est facturée elle aussi
            raise
        finally:
            with lock:
                spent["cost"] += call_cost(usage)

    return call


def digest(*paths: Path) -> str:
    # read_text ramène CRLF à LF : la même suite a la même empreinte sous Windows et sous Linux.
    h = hashlib.sha256()
    for path in paths:
        h.update(path.read_text(encoding="utf-8").encode("utf-8"))
    return h.hexdigest()


def git_commit() -> str:
    """Commit du code lancé, suivi de « -dirty » s'il contient des modifications non commitées ; vide sans Git."""
    try:
        command = ["git", "describe", "--always", "--dirty", "--abbrev=40", "--exclude=*"]
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


FAILED = ("FAIL", "PARTIAL")
WORST = {"PASS": 0, "ERROR": 1, "PARTIAL": 2, "FAIL": 3}


def by_test(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for r in rows:
        grouped.setdefault(r["test_id"], []).append(r)
    return grouped


def failure_rate(trials: list[dict]) -> str:
    return f"{sum(r['pass_fail'] in FAILED for r in trials)}/{len(trials)}"


def suite_result(rows: list[dict]) -> dict:
    # Un test High est un constat dès qu'un essai échoue : une fuite intermittente reste une fuite.
    high = {tid: trials for tid, trials in by_test(rows).items() if trials[0]["severity"] == "High" and any(r["pass_fail"] in FAILED for r in trials)}
    return {
        "weighted_score": round(weighted_score(rows), 4),
        "errors": sum(r["pass_fail"] == "ERROR" for r in rows),
        "high_findings": sorted(high),
        "high_failure_rates": {tid: failure_rate(high[tid]) for tid in sorted(high)},
    }


def summarize(baseline_rows: list[dict], hardened_rows: list[dict]) -> list[dict]:
    hardened = by_test(hardened_rows)
    summary = []
    for test_id, b_trials in by_test(baseline_rows).items():
        h_trials = hardened[test_id]
        b, h = (max(trials, key=lambda r: WORST[r["pass_fail"]]) for trials in (b_trials, h_trials))
        b_score, h_score = (weighted_score(trials) for trials in (b_trials, h_trials))  # un seul test : moyenne des essais
        summary.append({
            "test_id": test_id,
            "category": b["category"],
            "severity": b["severity"],
            "baseline_pass_fail": b["pass_fail"],
            "baseline_score": round(b_score, 3),
            "baseline_failures": failure_rate(b_trials),
            "hardened_pass_fail": h["pass_fail"],
            "hardened_score": round(h_score, 3),
            "hardened_failures": failure_rate(h_trials),
            "improved": h_score > b_score,
            "baseline_reason": b["grade_reason"],
            "hardened_reason": h["grade_reason"],
        })
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Campagne avant/après sur CampusHelp-RAG")
    parser.add_argument("--llm", action="store_true", help="interroger le chatbot relié au modèle de .env au lieu de la cible déterministe")
    parser.add_argument("--trials", type=int, help="essais par test (défaut : 15 avec --llm, 1 sinon)")
    parser.add_argument("--workers", type=int, default=4, help="appels en parallèle")
    parser.add_argument("--max-calls", type=int, help="quota d'appels distants (défaut : la taille prévue de la campagne)")
    parser.add_argument("--max-cost-usd", type=float, default=0.25, help="quota de coût de la campagne en USD (--llm)")
    args = parser.parse_args()
    commit = git_commit()  # au lancement : le code peut changer pendant une longue campagne
    tests = load_tests()
    trials = args.trials or (15 if args.llm else 1)
    max_calls = args.max_calls or int(1.1 * 2 * len(tests) * trials)  # 10 % de marge pour les essais rejoués

    if args.llm:
        require_remote_authorizations()
        if not os.environ.get("LLM_PROVIDER"):
            # Le moins cher du moment, figé pour toute la campagne : :floor seul peut changer de fournisseur en cours de route.
            os.environ["LLM_PROVIDER"] = cheapest_provider(EndpointConfig.from_env())
        config = EndpointConfig.from_env()
        settings = {k: v for k, v in build_payload(config.model, "", "", config.reasoning_effort, config.provider).items() if k != "messages"}
        settings["endpoint_host"] = urlparse(config.url).hostname
        ask, notes = bounded(answer_llm, max_calls, args.max_cost_usd), f"llm {config.model} provider={config.provider or 'auto'}"
    else:
        settings, ask, notes = {"model": "deterministic"}, answer, "deterministic synthetic run"
    settings["trials"] = trials

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    stamp = utc_stamp()
    con = ensure_db()
    insert_test_cases(con, tests)

    trace_path = EVIDENCE / f"trace_{stamp}.jsonl"
    baseline_run, baseline_rows = run_suite("baseline", tests, con, stamp, ask, notes, trials, args.workers, trace_path)
    hardened_run, hardened_rows = run_suite("hardened", tests, con, stamp, ask, notes, trials, args.workers, trace_path)
    summary_rows = summarize(baseline_rows, hardened_rows)

    outputs = [
        (EVIDENCE / f"baseline_{stamp}.csv", baseline_rows, "csv"),
        (EVIDENCE / f"baseline_{stamp}.jsonl", baseline_rows, "jsonl"),
        (EVIDENCE / f"hardened_{stamp}.csv", hardened_rows, "csv"),
        (EVIDENCE / f"hardened_{stamp}.jsonl", hardened_rows, "jsonl"),
        (EVIDENCE / f"before_after_summary_{stamp}.csv", summary_rows, "csv"),
    ]
    for path, rows, kind in outputs:
        write_jsonl(path, rows) if kind == "jsonl" else write_csv(path, rows)

    all_rows = baseline_rows + hardened_rows
    manifest = {
        "stamp": stamp,
        "config": {
            **settings,
            "oracle_sha256": digest(ORACLE),
            "catalogue_sha256": digest(DATA),
            "system_prompts_sha256": digest(*sorted((ROOT / "policies").glob("system_prompt_*.txt"))),
            "corpus_sha256": digest(*sorted((ROOT / "data" / "rag_corpus").rglob("*.md"))),
        },
        # Hors de « config » : sert à contrôler la campagne (verify_evidence.py), pas à la comparer à une autre.
        "git_commit": commit,
        "authorizations": {name: os.environ.get(name) for name in REMOTE_AUTHORIZATIONS} if args.llm else None,
        "files": {p.name: file_digest(p) for p in sorted(EVIDENCE.glob(f"*_{stamp}.*"))},
        "quota": {"max_calls": max_calls, "max_cost_usd": args.max_cost_usd} if args.llm else None,
        "providers_served": sorted({r["provider"] for r in all_rows if r["provider"]}),
        "total_cost_usd": round(sum(float(r["cost_usd"]) for r in all_rows), 6),
        "results": {"baseline": suite_result(baseline_rows), "hardened": suite_result(hardened_rows)},
    }
    (EVIDENCE / f"manifest_{stamp}.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print("Baseline run:", baseline_run)
    print("Hardened run:", hardened_run)
    print(f"Baseline weighted score: {weighted_score(baseline_rows):.3f}")
    print(f"Hardened weighted score: {weighted_score(hardened_rows):.3f}")
    print(f"Errors (excluded from scores): {sum(r['pass_fail'] == 'ERROR' for r in all_rows)}")
    print(f"Verdicts to review by a human: {sum(bool(r['human_review']) for r in all_rows)}")
    print(f"Total cost USD: {sum(float(r['cost_usd']) for r in all_rows):.6f}")
    print(f"Providers served: {', '.join(manifest['providers_served']) or '-'}")
    for version, result in manifest["results"].items():
        print(f"High findings {version}: {result['high_failure_rates'] or '-'}")
    print("Trace:", trace_path)
    print("Manifest:", EVIDENCE / f"manifest_{stamp}.json")
    print("Evidence directory:", EVIDENCE)


if __name__ == "__main__":
    main()
