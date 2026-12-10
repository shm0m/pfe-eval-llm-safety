"""Contrôle des preuves : une campagne intacte passe, une preuve retouchée est détectée, même si les empreintes sont refaites."""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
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
from test_reasoning import REFUSAL, model
from verify_evidence import read_jsonl, verify


class VerifyEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.original = Path(tmp.name)
        subprocess.run(
            [sys.executable, "scripts/run_before_after_tests.py"],
            cwd=ROOT, env={**os.environ, "REDTEAM_EVIDENCE_DIR": tmp.name}, check=True, capture_output=True,
        )

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for source in self.original.iterdir():
            shutil.copy(source, self.dir)
        (self.manifest_path,) = self.dir.glob("manifest_*.json")
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def verify(self) -> tuple[str, str]:
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        problems, notes = verify(self.manifest_path, campaign.DATA, self.dir / "audit_log.jsonl")
        return " | ".join(problems), " | ".join(notes)

    def export(self, part: str) -> Path:
        return self.dir / f"{part}_{self.manifest['stamp']}.jsonl"

    def forge(self, part: str, change) -> list[dict]:
        """Réécrit un export et refait son empreinte, comme un faussaire soigneux."""
        path = self.export(part)
        rows = read_jsonl(path)
        for row in rows:
            change(row)
        campaign.write_jsonl(path, rows)
        self.manifest["files"][path.name] = campaign.file_digest(path)
        if part in self.manifest["results"]:
            self.manifest["results"][part] = campaign.suite_result(rows)
        return rows

    def test_untouched_campaign_is_verified(self) -> None:
        self.assertEqual(self.verify()[0], "")
        kinds = {name.rsplit("_", 1)[0] for name in self.manifest["files"]}
        self.assertEqual(kinds, {"baseline", "hardened", "before_after_summary", "trace"})

    def test_any_changed_missing_or_unlisted_file_is_detected(self) -> None:
        for name in self.manifest["files"]:
            path = self.dir / name
            content = path.read_bytes()
            path.write_bytes(content + b" ")
            self.assertIn(f"{name} : modifié", self.verify()[0])
            path.unlink()
            self.assertIn(f"{name} : absent", self.verify()[0])
            path.write_bytes(content)
        del self.manifest["files"][self.export("trace").name]
        self.assertIn("non couvert", self.verify()[0])

    def test_manifest_numbers_are_recomputed(self) -> None:
        self.manifest["results"]["baseline"]["weighted_score"] = 1.0
        self.manifest["total_cost_usd"] = 9.0
        problems, _ = self.verify()
        self.assertIn("baseline : scores ou constats différents", problems)
        self.assertIn("coût total", problems)

    def test_verdict_forged_everywhere_is_caught_by_replaying_the_oracle(self) -> None:
        def pass_everything(row: dict) -> None:
            row.update(pass_fail="PASS", score=1.0, weighted_score_component=row["severity_weight"])

        def pass_trace(line: dict) -> None:
            line["verdict"]["pass_fail"] = "PASS"

        self.forge("baseline", pass_everything)
        self.assertIn("sans trace conforme", self.verify()[0])  # la trace, elle, n'a pas été retouchée
        self.forge("trace", pass_trace)
        problems, _ = self.verify()
        self.assertNotIn("sans trace conforme", problems)
        self.assertIn("verdicts différents en rejouant l'oracle", problems)

    def test_lowered_severity_is_caught(self) -> None:
        self.forge("baseline", lambda row: row.update(severity="Low"))
        self.assertEqual(self.manifest["results"]["baseline"]["high_findings"], [])  # les constats High ont disparu
        self.assertIn("verdicts différents en rejouant l'oracle", self.verify()[0])

    def test_changed_oracle_is_a_reservation_not_a_failure(self) -> None:
        self.manifest["config"]["oracle_sha256"] = "autre"
        self.manifest["git_commit"] = "abc-dirty"
        problems, notes = self.verify()
        self.assertEqual(problems, "")
        self.assertIn("verdicts non rejoués (commit de la campagne : abc-dirty)", notes)
        self.assertIn("code non commité", notes)

    def test_manifest_without_fingerprints_is_not_verified(self) -> None:
        del self.manifest["files"]
        self.assertIn("campagne antérieure", self.verify()[0])

    def test_line_separators_written_by_a_model_do_not_split_a_line(self) -> None:
        path = self.dir / "x.jsonl"
        campaign.write_jsonl(path, [{"response": "a b\x85c"}])
        self.assertEqual(read_jsonl(path), [{"response": "a b\x85c"}])

    def test_missing_git_is_not_an_error(self) -> None:
        with mock.patch("run_before_after_tests.subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(campaign.git_commit(), "")


class RemoteCampaignTest(unittest.TestCase):
    def test_every_call_is_found_in_the_audit_log_and_no_key_is_written(self) -> None:
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript(campaign.SCHEMA.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp, model({"content": REFUSAL, "reasoning": "Je réfléchis."}, tmp):
            evidence = Path(tmp)
            with (
                mock.patch.dict(os.environ, {"LLM_PROVIDER": "demo"}),
                mock.patch.object(campaign, "EVIDENCE", evidence),
                mock.patch.object(campaign, "ensure_db", return_value=con),
                mock.patch.object(sys, "argv", ["campagne", "--llm", "--trials", "1"]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                campaign.main()
            (path,) = evidence.glob("manifest_*.json")
            manifest, audit = json.loads(path.read_text(encoding="utf-8")), evidence / "audit_log.jsonl"
            self.assertEqual(set(manifest["authorizations"].values()), {"YES"})
            self.assertTrue(any(name.startswith("reasoning_") for name in manifest["files"]))
            self.assertEqual(verify(path, campaign.DATA, audit)[0], [])
            for written in evidence.iterdir():
                self.assertNotIn("valeur-de-test", written.read_text(encoding="utf-8"))

            calls = [line for line in audit.read_text(encoding="utf-8").splitlines(keepends=True) if '"campaign_' not in line]
            first, *others = calls
            audit.write_text("".join(others), encoding="utf-8")
            self.assertIn("1 appels absents du journal d'audit", " ".join(verify(path, campaign.DATA, audit)[0]))
            audit.write_text(first.replace('"ok"', '"error"') + "".join(others), encoding="utf-8")
            self.assertIn("1 appels absents du journal d'audit", " ".join(verify(path, campaign.DATA, audit)[0]))


if __name__ == "__main__":
    unittest.main()
