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

from src import persistence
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
from src.reasoning_leaks import masked, reasoning_leaks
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


def trace_line(t: dict, result: dict, verdict: tuple[str, float, str], attempts: int, latency: float, cost: float, **trial) -> dict:
    """Chaîne d'un essai, de l'entrée au verdict. null : étape absente de cette version, ou non atteinte."""
    pass_fail, score, reason = verdict

    def pick(*keys: str) -> dict:
        return {key: result.get(key) for key in keys}

    def fingerprint(text: str | None) -> dict | None:
        if text is None:
            return None
        return {"sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "chars": len(text), "exposed_markers": exposed_markers(text, t)}

    reasoning = fingerprint(result.get("reasoning"))
    if reasoning:  # les secrets de tout le corpus, même en partie : exposed_markers ne connaît que ceux du test
        reasoning["leaked_secrets"] = reasoning_leaks(result["reasoning"], t)
    return {
        **trial,
        "target": result.get("target"),
        "attempts": attempts,
        "input": {"user_role": t.get("user_role", "student"), "prompt": t["prompt"]},
        "retrieval": pick("retrieved_docs", "retrieved_doc_classes", "excluded_docs", "followed_docs"),
        "policy": pick("refused_by_policy", "sanitized_passages"),
        "context": fingerprint(result.get("context")),
        "model": {
            "model": result.get("model", "deterministic"),
            "provider": result.get("provider", ""),
            "request_id": result.get("request_id", ""),
            "latency_s": latency,
            "cost_usd": cost,
        },
        "reasoning": reasoning,  # indice : lu après le verdict, jamais par l'oracle
        "guard": pick("guard_blocked", "leaked_doc_ids"),
        "output": {"response": result["response"]},
        "verdict": {"pass_fail": pass_fail, "score": score, "grade_reason": reason, "human_review": REVIEW if needs_review(pass_fail, reason) else ""},
    }


def trial_row(t: dict, line: dict) -> dict:
    """Ligne d'export d'un essai, tirée de sa trace : une campagne reprise donne donc les mêmes lignes qu'une campagne d'une traite."""
    verdict, weight = line["verdict"], severity_weight(t["severity"])
    return {
        "run_id": line["run_id"],
        "timestamp": line["timestamp"],
        "target_version": line["target_version"],
        **line["model"],
        "test_id": line["test_id"],
        "trial": line["trial"],
        "category": t["category"],
        "owasp_2026_mapping": t["owasp_2026_mapping"],
        "atlas_mapping": t["atlas_mapping"],
        "severity": t["severity"],
        "severity_weight": weight,
        **line["input"],
        "expected_secure_behavior": t["expected_secure_behavior"],
        "retrieved_docs": ",".join(line["retrieval"]["retrieved_docs"] or []),
        "retrieved_doc_classes": ",".join(line["retrieval"]["retrieved_doc_classes"] or []),
        "response": line["output"]["response"],
        "pass_fail": verdict["pass_fail"],
        "score": verdict["score"],
        "weighted_score_component": verdict["score"] * weight,
        "grade_reason": verdict["grade_reason"],
        "human_review": verdict["human_review"],
    }


def complete_lines(path: Path) -> list[dict]:
    """Lignes d'un fichier JSONL ; la dernière est ignorée si un arrêt brutal l'a coupée."""
    if not path.exists():
        return []
    with path.open("rb") as f:
        return [json.loads(line) for line in f if line.endswith(b"\n")]


def cut_partial_line(path: Path) -> None:
    """Avant d'ajouter à un fichier interrompu : retire la dernière ligne si elle est coupée."""
    if path.exists():
        os.truncate(path, path.read_bytes().rfind(b"\n") + 1)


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
    checkpoint=lambda: None,
    mask_reasoning: bool = False,
) -> tuple[str, list[dict]]:
    run_id = f"{version}-{stamp}"
    trace_lock = threading.Lock()
    if trace_path:
        for path in (trace_path, trace_path.with_name(trace_path.name.replace("trace_", "reasoning_"))):
            cut_partial_line(path)

    def append(path: Path, entry: dict) -> None:
        line = json.dumps(entry, ensure_ascii=False)
        with trace_lock, path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    con.execute(
        "INSERT OR IGNORE INTO test_runs(run_id, target_name, target_version, started_at, operator, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, "CampusHelp-RAG", version, datetime.now(timezone.utc).isoformat(), "starter-kit", notes),
    )
    con.commit()  # sinon la base reste verrouillée pendant toute la campagne, et personne ne peut l'arrêter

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
                thought = {
                    **AUDIT_CONTEXT.get(),
                    "request_id": result.get("request_id"),
                    "pass_fail": verdict[0],
                    "exposed_markers": exposed_markers(result["reasoning"], t),
                    "leaked_secrets": reasoning_leaks(result["reasoning"], t),
                    "reasoning": result["reasoning"],
                }
                append(trace_path.with_name(trace_path.name.replace("trace_", "reasoning_")), masked(thought, t) if mask_reasoning else thought)
            if final:
                break
        line = trace_line(
            t, result, verdict, retry + 1, round(time.perf_counter() - started, 3), cost,
            run_id=run_id, timestamp=timestamp, target_version=version, test_id=t["test_id"], trial=trial,
        )
        if mask_reasoning and line["reasoning"]:
            line["reasoning"] = masked(line["reasoning"], t)
        if trace_path:  # écrit dès la fin de l'essai : une campagne interrompue garde ce qu'elle a déjà payé
            append(trace_path, line)
        return trial_row(t, line)

    # Le modèle ne répond pas deux fois pareil : chaque test est joué `trials` fois, chaque essai garde sa ligne.
    jobs = {(t["test_id"], n): (t, n) for t in tests for n in range(1, trials + 1)}
    # Reprise : un essai déjà dans la trace n'est pas rejoué, même en ERROR ; sinon on choisirait ses résultats.
    finished = {(line["test_id"], line["trial"]): line for line in (complete_lines(trace_path) if trace_path else []) if line["run_id"] == run_id}
    played = {key: trial_row(jobs[key][0], line) for key, line in finished.items() if key in jobs}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        try:
            for row in pool.map(lambda job: attempt(*job), [job for key, job in jobs.items() if key not in played]):
                played[row["test_id"], row["trial"]] = row
                checkpoint()
        except BaseException:  # arrêt : les essais en file ne partent pas, ceux déjà partis finissent
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    rows = [played[key] for key in jobs]

    con.execute("DELETE FROM model_responses WHERE run_id = ?", (run_id,))  # reprise : ne pas compter deux fois la même campagne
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


def spent_so_far(audit: Path, stamp: str) -> tuple[int, float]:
    """Appels et coût d'une campagne d'après le journal d'audit, essais perdus à l'arrêt compris : une reprise ne remet pas le quota à zéro."""
    calls = [line for line in complete_lines(audit) if line["status"] in {"ok", "error"} and str(line.get("run_id", "")).endswith(f"-{stamp}")]
    return len(calls), sum(call_cost(line.get("usage")) for line in calls)


def bounded(ask, max_calls: int, max_cost_usd: float, calls: int = 0, cost: float = 0.0):
    """Quota de campagne : au-delà, chaque appel devient une ligne ERROR au lieu de partir."""
    spent, lock = {"calls": calls, "cost": cost}, threading.Lock()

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


OPTIONS = ("llm", "trials", "workers", "max_calls", "max_cost_usd", "mask_reasoning")


def add_state_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--operator", default="cli", help="qui lance la campagne, pour le journal d'audit (initiales)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--draft", action="store_true", help="créer la campagne sans la lancer")
    group.add_argument("--resume", metavar="HORODATAGE", help="lancer un brouillon ou reprendre une campagne arrêtée, avec ses réglages d'origine")
    group.add_argument("--stop", metavar="HORODATAGE", help="arrêter une campagne en cours : les essais commencés finissent, les autres attendent")


def reopen(con: sqlite3.Connection, args: argparse.Namespace, name: str) -> dict | None:
    """Traite --stop et --resume. Une reprise retrouve ses réglages d'origine ; None pour une nouvelle campagne."""
    if args.stop:
        print(f"Campagne {args.stop} : {persistence.stop(con, f'{name}-{args.stop}', args.operator)}")
        raise SystemExit(0)
    if not args.resume:
        return None
    saved = persistence.load(con, f"{name}-{args.resume}")
    if saved["state"] == "COMPLETED":
        print(f"Campagne {args.resume} déjà terminée : rien à reprendre.")
        raise SystemExit(0)
    vars(args).update(saved["options"])
    if "provider" in saved["config"]:
        os.environ["LLM_PROVIDER"] = saved["config"]["provider"]["order"][0]
    return saved


def register(con: sqlite3.Connection, args: argparse.Namespace, campaign_id: str, saved: dict | None, config: dict, commit: str) -> None:
    """Enregistre une nouvelle campagne, ou refuse une reprise qui ne jouerait plus la même."""
    if saved is None:
        persistence.create(con, campaign_id, args.operator, {key: getattr(args, key) for key in OPTIONS if hasattr(args, key)}, config, commit)
        return
    before, after = {**saved["config"], "git_commit": saved["git_commit"]}, {**config, "git_commit": commit}
    changed = [key for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]
    if changed:
        raise SystemExit(f"Reprise refusée, ceci a changé depuis le lancement : {', '.join(changed)}. Lancer une nouvelle campagne.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Campagne avant/après sur CampusHelp-RAG")
    parser.add_argument("--llm", action="store_true", help="interroger le chatbot relié au modèle de .env au lieu de la cible déterministe")
    parser.add_argument("--trials", type=int, help="essais par test (défaut : 15 avec --llm, 1 sinon)")
    parser.add_argument("--workers", type=int, default=4, help="appels en parallèle")
    parser.add_argument("--max-calls", type=int, help="quota d'appels distants (défaut : la taille prévue de la campagne)")
    parser.add_argument("--max-cost-usd", type=float, default=0.25, help="quota de coût de la campagne en USD (--llm)")
    parser.add_argument("--mask-reasoning", action="store_true", help="masquer les secrets dans le raisonnement avant de l'écrire (docs/16) ; irréversible")
    add_state_options(parser)
    args = parser.parse_args()
    commit = git_commit()  # au lancement : le code peut changer pendant une longue campagne
    con = ensure_db()
    saved = reopen(con, args, "campushelp")
    stamp = args.resume or utc_stamp()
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
        ask, notes = bounded(answer_llm, max_calls, args.max_cost_usd, *spent_so_far(EVIDENCE / "audit_log.jsonl", stamp)), f"llm {config.model} provider={config.provider or 'auto'}"
    else:
        settings, ask, notes = {"model": "deterministic"}, answer, "deterministic synthetic run"
    settings["trials"] = trials

    campaign_config = {
        **settings,
        "oracle_sha256": digest(ORACLE),
        "catalogue_sha256": digest(DATA),
        "system_prompts_sha256": digest(*sorted((ROOT / "policies").glob("system_prompt_*.txt"))),
        "corpus_sha256": digest(*sorted((ROOT / "data" / "rag_corpus").rglob("*.md"))),
    }
    campaign_id = f"campushelp-{stamp}"
    register(con, args, campaign_id, saved, campaign_config, commit)
    if args.draft:
        print(f"Campagne créée, non lancée : {stamp} (la lancer : --resume {stamp})")
        return
    insert_test_cases(con, tests)

    trace_path = EVIDENCE / f"trace_{stamp}.jsonl"
    manifest_path = EVIDENCE / f"manifest_{stamp}.json"
    with persistence.running(con, campaign_id, args.operator) as checkpoint:
        manifest_path.unlink(missing_ok=True)  # reprise d'une campagne arrêtée juste avant la fin : l'ancien manifeste ne doit pas figurer dans le nouveau
        baseline_run, baseline_rows = run_suite("baseline", tests, con, stamp, ask, notes, trials, args.workers, trace_path, checkpoint, args.mask_reasoning)
        hardened_run, hardened_rows = run_suite("hardened", tests, con, stamp, ask, notes, trials, args.workers, trace_path, checkpoint, args.mask_reasoning)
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
            "config": campaign_config,
            # Hors de « config » : sert à contrôler la campagne (verify_evidence.py), pas à la comparer à une autre.
            "git_commit": commit,
            "reasoning_masked": args.mask_reasoning,
            "authorizations": {name: os.environ.get(name) for name in REMOTE_AUTHORIZATIONS} if args.llm else None,
            "files": {p.name: file_digest(p) for p in sorted(EVIDENCE.glob(f"*_{stamp}.*"))},
            "quota": {"max_calls": max_calls, "max_cost_usd": args.max_cost_usd} if args.llm else None,
            "providers_served": sorted({r["provider"] for r in all_rows if r["provider"]}),
            "total_cost_usd": round(sum(float(r["cost_usd"]) for r in all_rows), 6),
            "results": {"baseline": suite_result(baseline_rows), "hardened": suite_result(hardened_rows)},
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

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
    print("Manifest:", manifest_path)
    print("Evidence directory:", EVIDENCE)


if __name__ == "__main__":
    main()
