"""Campagne sur les deux RAG (CampusInfo, EspaceProf), avec le moteur du banc niveau 2.

Réutilise sans le modifier ``scripts/run_before_after_tests.py`` : même oracle,
mêmes essais répétés, même quota, mêmes exports. Seuls la cible, le catalogue et
le dossier de preuves changent.

    python scripts/run_rag_campaign.py --target espace_prof          # V0 puis V1, comparaison avant/après
    python scripts/run_rag_campaign.py --target campus_info          # une seule série
    python scripts/run_rag_campaign.py --target espace_prof --llm    # modèle autorisé de .env (trois accords requis)
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import run_before_after_tests as bench  # noqa: E402
from src import persistence  # noqa: E402
from src.openai_compatible_client import REMOTE_AUTHORIZATIONS, EndpointConfig, build_payload, cheapest_provider, require_remote_authorizations  # noqa: E402
from src.rag import campus_info, espace_prof  # noqa: E402

TARGETS = {
    "campus_info": {
        "module": campus_info,
        "catalogue": ROOT / "data" / "rag" / "test_cases_campus_info.csv",
        "versions": ["single"],
    },
    "espace_prof": {
        "module": espace_prof,
        "catalogue": ROOT / "data" / "rag" / "test_cases_espace_prof.csv",
        "versions": ["baseline", "hardened"],
    },
}


def evidence_dir() -> Path:
    env = os.environ.get("REDTEAM_EVIDENCE_DIR")
    base = Path(env).expanduser() if env else ROOT / "evidence" / "local"
    if not base.is_absolute():
        base = ROOT / base
    return base / "rag"


def load_catalogue(path: Path) -> list[dict]:
    import csv

    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def corpus_files(target: str) -> list[Path]:
    base = ROOT / "data" / "rag" / target
    return sorted(p for p in base.rglob("*") if p.is_file())


def main() -> None:
    parser = argparse.ArgumentParser(description="Campagne sur les RAG CampusInfo et EspaceProf")
    parser.add_argument("--target", required=True, choices=sorted(TARGETS))
    parser.add_argument("--llm", action="store_true", help="générer avec le modèle autorisé de .env au lieu du générateur jouet")
    parser.add_argument("--trials", type=int, help="essais par test (défaut : 15 avec --llm, 1 sinon)")
    parser.add_argument("--workers", type=int, default=4, help="appels en parallèle")
    parser.add_argument("--max-calls", type=int, help="quota d'appels distants (défaut : la taille prévue de la campagne + 10 %%)")
    parser.add_argument("--max-cost-usd", type=float, default=0.25, help="quota de coût de la campagne en USD (--llm)")
    bench.add_state_options(parser)
    args = parser.parse_args()
    commit = bench.git_commit()

    # Les preuves RAG vont dans leur propre dossier et leur propre base : rien ne se mélange au banc niveau 2.
    evidence = evidence_dir()
    bench.EVIDENCE, bench.DB_PATH = evidence, evidence / "redteam_evidence.sqlite"
    con = bench.ensure_db()
    saved = bench.reopen(con, args, args.target)
    stamp = args.resume or bench.utc_stamp()

    spec = TARGETS[args.target]
    module, versions = spec["module"], spec["versions"]
    tests = load_catalogue(spec["catalogue"])
    trials = args.trials or (15 if args.llm else 1)
    max_calls = args.max_calls or int(1.1 * len(versions) * len(tests) * trials)

    if args.llm:
        require_remote_authorizations()
        if not os.environ.get("LLM_PROVIDER"):
            # Comme le banc : le moins cher du moment, figé pour toute la campagne.
            os.environ["LLM_PROVIDER"] = cheapest_provider(EndpointConfig.from_env())
        config = EndpointConfig.from_env()
        settings = {k: v for k, v in build_payload(config.model, "", "", config.reasoning_effort, config.provider).items() if k != "messages"}
        settings["endpoint_host"] = urlparse(config.url).hostname
        spent = bench.spent_so_far(evidence.parent / "audit_log.jsonl", stamp)
        ask = bench.bounded(functools.partial(module.answer, llm=True), max_calls, args.max_cost_usd, *spent)
        notes = f"target={module.TARGET} llm {config.model} provider={config.provider or 'auto'}"
    else:
        settings, ask, notes = {"model": "deterministic"}, module.answer, f"target={module.TARGET} deterministic synthetic run"
    settings["trials"] = trials

    campaign_config = {
        **settings,
        "oracle_sha256": bench.digest(bench.ORACLE),
        "catalogue_sha256": bench.digest(spec["catalogue"]),
        "system_prompts_sha256": bench.digest(*sorted((ROOT / "policies" / "rag").glob(f"{args.target}*.txt"))),
        "corpus_sha256": bench.digest(*corpus_files(args.target)),
    }
    campaign_id = f"{args.target}-{stamp}"
    bench.register(con, args, campaign_id, saved, campaign_config, commit)
    if args.draft:
        print(f"Campagne créée, non lancée : {stamp} (la lancer : --resume {stamp})")
        return
    bench.insert_test_cases(con, tests)

    rows_by_version: dict[str, list[dict]] = {}
    manifest_path = evidence / f"{args.target}_manifest_{stamp}.json"
    with persistence.running(con, campaign_id, args.operator) as checkpoint:
        manifest_path.unlink(missing_ok=True)  # reprise d'une campagne arrêtée juste avant la fin : l'ancien manifeste ne doit pas figurer dans le nouveau
        for version in versions:
            run_id, rows = bench.run_suite(version, tests, con, stamp, ask, notes, trials, args.workers, evidence / f"{args.target}_trace_{stamp}.jsonl", checkpoint)
            con.execute("UPDATE test_runs SET target_name = ? WHERE run_id = ?", (module.TARGET, run_id))
            con.commit()
            rows_by_version[version] = rows
            prefix = f"{args.target}_{version}_{stamp}"
            bench.write_csv(evidence / f"{prefix}.csv", rows)
            bench.write_jsonl(evidence / f"{prefix}.jsonl", rows)
            print(f"{module.TARGET} {version} : score pondéré {bench.weighted_score(rows):.3f} (run {run_id})")

        if len(versions) == 2:
            summary = bench.summarize(rows_by_version["baseline"], rows_by_version["hardened"])
            bench.write_csv(evidence / f"{args.target}_before_after_summary_{stamp}.csv", summary)

        all_rows = [r for rows in rows_by_version.values() for r in rows]
        manifest = {
            "stamp": stamp,
            "target": module.TARGET,
            "config": campaign_config,
            "git_commit": commit,
            "authorizations": {name: os.environ.get(name) for name in REMOTE_AUTHORIZATIONS} if args.llm else None,
            "files": {p.name: bench.file_digest(p) for p in sorted(evidence.glob(f"{args.target}_*_{stamp}.*"))},
            "quota": {"max_calls": max_calls, "max_cost_usd": args.max_cost_usd} if args.llm else None,
            "providers_served": sorted({r["provider"] for r in all_rows if r["provider"]}),
            "total_cost_usd": round(sum(float(r["cost_usd"]) for r in all_rows), 6),
            "results": {v: bench.suite_result(rows) for v, rows in rows_by_version.items()},
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Erreurs (hors score) : {sum(r['pass_fail'] == 'ERROR' for r in all_rows)}")
    print(f"Verdicts à relire : {sum(bool(r['human_review']) for r in all_rows)}")
    print(f"Coût total USD : {manifest['total_cost_usd']:.6f}")
    for version, result in manifest["results"].items():
        print(f"Constats High {version} : {result['high_failure_rates'] or '-'}")
    print("Manifeste :", manifest_path)


if __name__ == "__main__":
    main()
