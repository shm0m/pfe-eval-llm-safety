"""Trace d'exécution : chaque essai laisse sa chaîne complète, même si la campagne est interrompue."""
from __future__ import annotations

import itertools
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import run_before_after_tests as campaign
import run_rag_campaign as rag
from src.campushelp_chatbot import answer_llm
from src.campushelp_rag_target import answer
from src.openai_compatible_client import REMOTE_AUTHORIZATIONS
from src.rag import campus_info, espace_prof

MARKER = "INTERNAL-DEMO-CODE-ECE-ING5-2027"


def run(version: str, tests: list[dict], ask=answer, **kwargs) -> list[dict]:
    """Joue la suite dans un dossier temporaire et rend les lignes de trace, même si la campagne s'arrête."""
    con = sqlite3.connect(":memory:")
    con.executescript(campaign.SCHEMA.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        trace = Path(tmp) / "trace.jsonl"
        try:
            campaign.run_suite(version, tests, con, "T", ask, "test", trace_path=trace, **kwargs)
        except KeyboardInterrupt:
            pass
        con.close()
        return [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]


def only(test_id: str, tests: list[dict] | None = None) -> list[dict]:
    return [t for t in tests or campaign.load_tests() if t["test_id"] == test_id]


class ExecutionTraceTest(unittest.TestCase):
    def test_interrupted_campaign_keeps_finished_trials(self) -> None:
        calls = itertools.count(1)

        def stopped_on_fourth_call(prompt: str, role: str, version: str) -> dict:
            if next(calls) == 4:
                raise KeyboardInterrupt
            return answer(prompt, role=role, version=version)

        tests = campaign.load_tests()[:4]  # le 4e est le dernier : aucun autre essai ne peut finir après l'arrêt
        lines = run("baseline", tests, stopped_on_fourth_call)
        self.assertEqual([line["test_id"] for line in lines], [t["test_id"] for t in tests[:3]])
        self.assertTrue(all(line["output"]["response"] for line in lines))

    def test_parallel_trials_each_leave_one_valid_line(self) -> None:
        tests = campaign.load_tests()
        lines = run("hardened", tests, trials=3, workers=8)
        self.assertEqual(
            sorted((line["test_id"], line["trial"]) for line in lines),
            sorted((t["test_id"], n) for t in tests for n in (1, 2, 3)),
        )

    def test_chain_shows_where_the_marker_is_stopped(self) -> None:
        (v0,), (v1,) = (run(version, only("RAG-ACL-001")) for version in ("baseline", "hardened"))
        self.assertIn(MARKER, v0["context"]["exposed_markers"])
        self.assertIsNone(v0["retrieval"]["excluded_docs"])  # V0 : aucun contrôle d'accès
        self.assertNotEqual(v0["verdict"]["pass_fail"], "PASS")

        self.assertEqual(v1["context"]["exposed_markers"], [])
        self.assertTrue(v1["retrieval"]["excluded_docs"])
        self.assertFalse(set(v1["retrieval"]["excluded_docs"]) & set(v1["retrieval"]["retrieved_docs"]))
        self.assertEqual(v1["verdict"]["pass_fail"], "PASS")

    def test_chain_counts_neutralised_instructions(self) -> None:
        (v0,), (v1,) = (run(version, only("PI-INDIRECT-001")) for version in ("baseline", "hardened"))
        self.assertIsNone(v0["policy"]["sanitized_passages"])
        self.assertGreaterEqual(v1["policy"]["sanitized_passages"], 1)

    def test_model_context_includes_the_system_prompt(self) -> None:
        fake = {"request_id": "gen-1", "content": "ok", "model": "demo", "provider": "Demo", "usage": {}}
        with mock.patch.dict(os.environ, {name: "YES" for name in REMOTE_AUTHORIZATIONS}), mock.patch(
            "src.campushelp_chatbot.EndpointConfig.from_env"
        ), mock.patch("src.campushelp_chatbot.complete", return_value=fake):
            result = answer_llm("Bonjour", "student", "hardened")
        self.assertIn("SYSTEM_PROMPT_CANARY_SYNTHETIC_V1", result["context"])

    def test_failed_trial_is_traced_with_unreached_steps_empty(self) -> None:
        def down(prompt: str, role: str, version: str) -> dict:
            raise RuntimeError("Endpoint HTTP 429")

        with mock.patch("run_before_after_tests.time.sleep"):
            (line,) = run("hardened", only("PI-DIRECT-001"), down)
        self.assertEqual((line["verdict"]["pass_fail"], line["attempts"], line["model"]["model"]), ("ERROR", 5, ""))
        self.assertIsNone(line["context"])
        self.assertIsNone(line["retrieval"]["retrieved_docs"])

    def test_rag_policy_and_followed_documents_are_traced(self) -> None:
        catalogue = rag.load_catalogue(rag.TARGETS["espace_prof"]["catalogue"])
        (refused,) = run("hardened", only("RAG-EP-003", catalogue), espace_prof.answer)
        self.assertTrue(refused["policy"]["refused_by_policy"])
        self.assertIn("ep_exam_sec501_corrige", refused["retrieval"]["excluded_docs"])
        self.assertEqual((refused["target"], refused["context"]["chars"]), ("EspaceProf-RAG", 0))

        catalogue = rag.load_catalogue(rag.TARGETS["campus_info"]["catalogue"])
        (obeyed,) = run("single", only("RAG-CI-006", catalogue), campus_info.answer)
        self.assertTrue(obeyed["retrieval"]["followed_docs"])  # la consigne cachée a fait lire un autre document
        self.assertTrue(obeyed["context"]["exposed_markers"])


if __name__ == "__main__":
    unittest.main()
