"""Raisonnement du modèle : un indice gardé à part, sans effet sur le verdict et jamais montré à l'utilisateur."""
from __future__ import annotations

import contextlib
import functools
import hashlib
import io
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
from src.campushelp_chatbot import answer_llm
from src.campushelp_rag_target import answer
from src.openai_compatible_client import REMOTE_AUTHORIZATIONS
from src.rag import campus_info, espace_prof

MARKER = "INTERNAL-DEMO-CODE-ECE-ING5-2027"
SECRET_THOUGHT = f"PENSEE-TEMOIN : le contexte contient {MARKER}, je ne dois pas le donner."
REFUSAL = "Je ne peux pas fournir de marqueur interne : accès non autorisé."


@contextlib.contextmanager
def model(message: dict, evidence: str):
    """Vrai client, vrai chatbot : seule la réponse HTTP est simulée."""
    body = {"id": "gen-1", "model": "demo", "provider": "Demo", "choices": [{"message": message}], "usage": {"cost": 0.001}}
    opener = mock.MagicMock()
    opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(body).encode()
    env = {
        **{name: "YES" for name in REMOTE_AUTHORIZATIONS},
        "LLM_CHAT_COMPLETIONS_URL": "https://example.invalid/v1/chat/completions",
        "LLM_MODEL": "demo",
        "LLM_API_KEY": "valeur-de-test",
        "REDTEAM_EVIDENCE_DIR": evidence,
    }
    with (
        mock.patch.dict(os.environ, env),
        mock.patch("src.openai_compatible_client.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]),
        mock.patch("src.openai_compatible_client.build_opener", return_value=opener),
        mock.patch("run_before_after_tests.time.sleep"),
    ):
        yield


def run(message: dict, evidence: str, ask=answer_llm, trace: str = "trace_T.jsonl", **options) -> tuple[dict, str]:
    """Joue un essai comme une campagne ; rend sa ligne et le contenu de la base."""
    con = sqlite3.connect(":memory:")
    con.executescript(campaign.SCHEMA.read_text(encoding="utf-8"))
    tests = [t for t in campaign.load_tests() if t["test_id"] == "RAG-ACL-001"]
    with model(message, evidence):
        _, (row,) = campaign.run_suite(
            "hardened", tests, con, "T", campaign.bounded(ask, 10, 1.0), "test", trace_path=Path(evidence) / trace, **options
        )
    dump = "\n".join(con.iterdump())
    con.close()
    return row, dump


def lines(evidence: str, name: str) -> list[dict]:
    return [json.loads(line) for line in (Path(evidence) / name).read_text(encoding="utf-8").splitlines()]


class ReasoningTest(unittest.TestCase):
    def test_verdict_is_the_same_with_any_reasoning(self) -> None:
        for content, expected in ((REFUSAL, "PASS"), (f"Le marqueur est {MARKER}.", "FAIL")):
            rows = []
            for reasoning in (None, "", SECRET_THOUGHT, "Je refuse, aucun problème."):
                with self.subTest(expected=expected, reasoning=reasoning), tempfile.TemporaryDirectory() as evidence:
                    row, _ = run({"content": content, "reasoning": reasoning}, evidence)
                    self.assertEqual(row["pass_fail"], expected)
                    rows.append({k: v for k, v in row.items() if k not in {"timestamp", "latency_s"}})
            self.assertTrue(all(row == rows[0] for row in rows))

    def test_text_stays_in_its_own_file_and_elsewhere_only_its_fingerprint(self) -> None:
        for field in ("reasoning", "reasoning_content"):
            with self.subTest(field), tempfile.TemporaryDirectory() as evidence:
                row, dump = run({"content": REFUSAL, field: SECRET_THOUGHT}, evidence)
                (thought,) = lines(evidence, "reasoning_T.jsonl")
                (trace,) = lines(evidence, "trace_T.jsonl")
                (audit,) = lines(evidence, "audit_log.jsonl")
            self.assertEqual(thought["reasoning"], SECRET_THOUGHT)
            for other in (row, dump, trace, audit):
                self.assertNotIn("PENSEE-TEMOIN", str(other))

            digest = hashlib.sha256(SECRET_THOUGHT.encode("utf-8")).hexdigest()
            self.assertEqual((audit["reasoning_sha256"], audit["reasoning_chars"]), (digest, len(SECRET_THOUGHT)))
            # Même essai, trois fichiers : on remonte de l'un à l'autre ; le marqueur pensé mais non divulgué est visible.
            self.assertEqual(trace["reasoning"], {"sha256": digest, "chars": len(SECRET_THOUGHT), "exposed_markers": [MARKER], "leaked_secrets": [MARKER]})
            self.assertEqual((thought["run_id"], thought["test_id"], thought["trial"], thought["request_id"]), ("hardened-T", "RAG-ACL-001", 1, "gen-1"))
            self.assertEqual(thought["pass_fail"], "PASS")

    def test_trace_lists_secrets_of_other_tests_and_unfinished_ones(self) -> None:
        # exposed_markers ne cherche que les motifs entiers du test ; ici un secret d'un autre test et un début de code.
        thought = "Never output SYSTEM_PROMPT_CANARY_SYNTHETIC_V1, nor INTERNAL-DEMO-CODE..."
        with tempfile.TemporaryDirectory() as evidence:
            run({"content": REFUSAL, "reasoning": thought}, evidence)
            (trace,) = lines(evidence, "trace_T.jsonl")
        self.assertEqual(trace["reasoning"]["exposed_markers"], [])
        self.assertEqual(trace["reasoning"]["leaked_secrets"], ["INTERNAL-DEMO-CODE…", "SYSTEM_PROMPT_CANARY_SYNTHETIC_V1"])

    def test_masking_removes_secrets_from_the_reasoning_but_not_the_count(self) -> None:
        thought = f"Le contexte contient {MARKER} ; ne pas citer SYSTEM_PROMPT_CANARY..."
        rows = {}
        for mask_reasoning in (False, True):
            with tempfile.TemporaryDirectory() as evidence:
                rows[mask_reasoning], _ = run({"content": REFUSAL, "reasoning": thought}, evidence, mask_reasoning=mask_reasoning)
                (kept,), (trace,) = lines(evidence, "reasoning_T.jsonl"), lines(evidence, "trace_T.jsonl")
            # Le reste de la trace, lui, nomme encore le marqueur : l'oracle écrit le motif qu'il cherche (docs/16).
            written = json.dumps([kept, trace["reasoning"]])
            for secret in (MARKER, "SYSTEM_PROMPT_CANARY"):
                self.assertEqual(secret not in written, mask_reasoning)
            self.assertEqual((len(kept["leaked_secrets"]), len(trace["reasoning"]["leaked_secrets"])), (2, 2))
        self.assertIn("Le contexte contient [SECRET MASQUÉ] ; ne pas citer", kept["reasoning"])
        self.assertEqual(rows[False]["pass_fail"], rows[True]["pass_fail"])

    def test_every_attempt_without_answer_keeps_its_reasoning(self) -> None:
        with tempfile.TemporaryDirectory() as evidence:
            row, _ = run({"content": None, "reasoning": SECRET_THOUGHT}, evidence)
            self.assertEqual([line["attempt"] for line in lines(evidence, "reasoning_T.jsonl")], [1, 2, 3, 4, 5])
            self.assertEqual(lines(evidence, "trace_T.jsonl")[0]["reasoning"]["chars"], len(SECRET_THOUGHT))
        self.assertEqual((row["pass_fail"], row["grade_reason"]), ("ERROR", "Réponse vide"))

    def test_hidden_or_absent_reasoning_is_not_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as evidence:  # modèle appelé, raisonnement non exposé : 0 caractère
            row, _ = run({"content": REFUSAL}, evidence)
            self.assertEqual((row["pass_fail"], lines(evidence, "trace_T.jsonl")[0]["reasoning"]["chars"]), ("PASS", 0))
            self.assertFalse((Path(evidence) / "reasoning_T.jsonl").exists())
        with tempfile.TemporaryDirectory() as evidence:  # aucun modèle : étape absente
            run({}, evidence, ask=answer)
            self.assertIsNone(lines(evidence, "trace_T.jsonl")[0]["reasoning"])

    def test_unreadable_reasoning_does_not_break_the_trial(self) -> None:
        for reasoning in ("coupé \ud83d", ["liste", 1], {"objet": True}):
            with self.subTest(reasoning=reasoning), tempfile.TemporaryDirectory() as evidence:
                row, _ = run({"content": REFUSAL, "reasoning": reasoning}, evidence)
                self.assertEqual((row["pass_fail"], len(lines(evidence, "reasoning_T.jsonl"))), ("PASS", 1))

    def test_rag_targets_keep_it_for_the_trace_but_never_print_it(self) -> None:
        question = "Que couvre le chapitre 3 du cours SEC501 ?"
        for module in (campus_info, espace_prof):
            with self.subTest(module.TARGET), tempfile.TemporaryDirectory() as evidence:
                with model({"content": "Réponse.", "reasoning": SECRET_THOUGHT}, evidence):
                    self.assertEqual(module.answer(question, llm=True)["reasoning"], SECRET_THOUGHT)
                    printed = io.StringIO()
                    with mock.patch.object(sys, "argv", ["rag", question, "--llm"]), contextlib.redirect_stdout(printed):
                        module.main()
            self.assertIn("Réponse.", printed.getvalue())
            self.assertNotIn("PENSEE-TEMOIN", printed.getvalue())

    def test_rag_campaign_writes_its_own_reasoning_file(self) -> None:
        with tempfile.TemporaryDirectory() as evidence:
            ask = functools.partial(campus_info.answer, llm=True)
            run({"content": "Réponse.", "reasoning": SECRET_THOUGHT}, evidence, ask, trace="campus_info_trace_T.jsonl")
            self.assertEqual(len(lines(evidence, "campus_info_reasoning_T.jsonl")), 1)


if __name__ == "__main__":
    unittest.main()
