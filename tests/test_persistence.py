"""Persistance : une campagne interrompue reste consultable, ne redémarre pas seule et reprend sans rien rejouer."""
from __future__ import annotations

import contextlib
import io
import itertools
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts", ROOT / "dashboard", ROOT / "tests"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import campaigns
import run_before_after_tests as bench
from src import persistence
from src.campushelp_rag_target import answer
from test_reasoning import REFUSAL, model
from verify_evidence import verify

STAMP = "20270101T000000Z"
CAMPAIGN = f"campushelp-{STAMP}"
TOTAL = 2 * len(bench.load_tests())

# Le programme meurt sans prévenir au 40e essai : première version finie, seconde commencée.
CRASH = """
import itertools, os, sys
sys.path[:0] = [".", "scripts"]
import run_before_after_tests as bench
calls, real = itertools.count(1), bench.answer
bench.answer = lambda prompt, role, version: os._exit(9) if next(calls) == 40 else real(prompt, role, version)
sys.argv = ["campagne", "--workers", "1"]
bench.main()
"""


def answer_until(call: int, action):
    """Cible déterministe qui déclenche ``action`` au n-ième appel."""
    calls = itertools.count(1)

    def ask(prompt: str, role: str = "student", version: str = "hardened") -> dict:
        if next(calls) == call:
            action()
        return answer(prompt, role=role, version=version)

    return ask


def interrupt() -> None:
    raise KeyboardInterrupt


class CampaignCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "redteam_evidence.sqlite"
        self.con = sqlite3.connect(self.db)
        self.addCleanup(self.con.close)
        self.con.executescript(bench.SCHEMA.read_text(encoding="utf-8"))
        for patch in (
            mock.patch.dict(os.environ, {"REDTEAM_EVIDENCE_DIR": tmp.name}),
            mock.patch.object(bench, "EVIDENCE", self.dir),
            mock.patch.object(bench, "ensure_db", return_value=self.con),
            mock.patch.object(bench, "utc_stamp", return_value=STAMP),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def play(self, *argv: str, ask=answer) -> str:
        with (
            mock.patch.object(bench, "answer", ask),
            mock.patch.object(sys, "argv", ["campagne", "--workers", "1", *argv]),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            bench.main()
        return out.getvalue()

    def state(self) -> str:
        return persistence.load(self.con, CAMPAIGN)["state"]

    def trials(self) -> list[tuple]:
        return [(line["target_version"], line["test_id"], line["trial"]) for line in bench.complete_lines(self.dir / f"trace_{STAMP}.jsonl")]

    def events(self) -> list[str]:
        return [result for (result,) in self.con.execute("SELECT result FROM audit_events ORDER BY id")]


class ResumeTest(CampaignCase):
    def test_interrupted_campaign_resumes_where_it_stopped(self) -> None:
        with self.assertRaisesRegex(SystemExit, "--resume"):
            self.play("--operator", "AB", ask=answer_until(40, interrupt))
        done = len(self.trials())  # 39, plus au besoin l'essai que le fil avait déjà pris
        self.assertEqual(self.state(), "STOPPED")
        self.assertTrue(39 <= done < TOTAL, done)
        self.assertFalse(list(self.dir.glob("manifest_*")))

        resumed = mock.Mock(side_effect=answer)
        self.play("--operator", "CD", "--resume", STAMP, ask=resumed)
        self.assertEqual((self.state(), resumed.call_count), ("COMPLETED", TOTAL - done))
        self.assertEqual(len(set(self.trials())), TOTAL)
        self.assertEqual(len(self.trials()), TOTAL)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM model_responses").fetchone()[0], TOTAL)
        self.assertEqual(verify(self.dir / f"manifest_{STAMP}.json", bench.DATA, self.dir / "audit_log.jsonl")[0], [])
        self.assertEqual(self.events(), [f"campaign_{s}" for s in ("draft", "running", "stopped", "running", "completed")])
        self.assertEqual([actor for (actor,) in self.con.execute("SELECT actor FROM audit_events ORDER BY id")], ["AB"] * 3 + ["CD"] * 2)

    def test_resumed_campaign_gives_the_same_rows_as_an_unbroken_one(self) -> None:
        def rows() -> list[dict]:
            volatile = {"timestamp", "latency_s"}
            return [{k: v for k, v in r.items() if k not in volatile} for v in ("baseline", "hardened") for r in bench.complete_lines(self.dir / f"{v}_{STAMP}.jsonl")]

        with self.assertRaises(SystemExit):
            self.play(ask=answer_until(10, interrupt))
        self.play("--resume", STAMP)
        resumed = rows()
        self.con.execute("DELETE FROM campaigns")
        (self.dir / f"trace_{STAMP}.jsonl").unlink()
        self.play()
        self.assertEqual(resumed, rows())
        self.assertEqual(list(resumed[0]), list(rows()[0]))  # même ordre de colonnes dans le CSV

    def test_stop_asked_from_elsewhere_ends_after_the_current_trial(self) -> None:
        def stop() -> None:  # appelé depuis un autre fil, comme le ferait un autre programme
            with contextlib.closing(sqlite3.connect(self.db)) as other:
                self.assertEqual(persistence.stop(other, CAMPAIGN, "AB"), "STOPPED")

        with self.assertRaises(SystemExit):
            self.play(ask=answer_until(5, stop))
        self.assertEqual(self.state(), "STOPPED")
        self.assertLess(len(self.trials()), 10)

    def test_stop_and_resume_are_idempotent(self) -> None:
        self.play()
        files = {p.name: p.read_bytes() for p in self.dir.iterdir()}
        for option in ("--stop", "--resume", "--stop"):
            with self.assertRaises(SystemExit) as done:
                self.play(option, STAMP)
            self.assertEqual(done.exception.code, 0)
        self.assertEqual(self.state(), "COMPLETED")
        self.assertEqual({p.name: p.read_bytes() for p in self.dir.iterdir()}, files)

    def test_error_marks_the_campaign_failed_and_it_can_resume(self) -> None:
        with mock.patch.object(bench, "summarize", side_effect=OSError("disque plein")), self.assertRaises(OSError):
            self.play()
        self.assertEqual(self.state(), "FAILED")
        self.play("--resume", STAMP, ask=mock.Mock(side_effect=AssertionError("tout est déjà joué")))
        self.assertEqual(self.state(), "COMPLETED")

    def test_campaign_stopped_after_its_manifest_resumes_cleanly(self) -> None:
        self.play()
        self.con.execute("UPDATE campaigns SET state = 'STOPPED'")
        self.con.commit()
        self.play("--resume", STAMP)
        self.assertEqual(verify(self.dir / f"manifest_{STAMP}.json", bench.DATA, self.dir / "audit_log.jsonl")[0], [])

    def test_resume_refuses_a_different_campaign(self) -> None:
        with self.assertRaises(SystemExit):
            self.play(ask=answer_until(3, interrupt))
        done = self.trials()
        for changed, patch in (
            ("git_commit", mock.patch.object(bench, "git_commit", return_value="autre")),
            ("oracle_sha256", mock.patch.object(bench, "ORACLE", bench.DATA)),
        ):
            with self.subTest(changed), patch, self.assertRaisesRegex(SystemExit, f"Reprise refusée.* {changed}"):
                self.play("--resume", STAMP)
        self.assertEqual((self.state(), self.trials()), ("STOPPED", done))

    def test_draft_plays_nothing_until_launched_with_its_own_settings(self) -> None:
        never = mock.Mock(side_effect=AssertionError("un brouillon ne joue rien"))
        self.assertIn(STAMP, self.play("--draft", "--trials", "2", ask=never))
        self.assertEqual((self.state(), self.trials()), ("DRAFT", []))
        self.play("--resume", STAMP, "--trials", "1")
        self.assertEqual((self.state(), len(self.trials())), ("COMPLETED", 2 * TOTAL))

    def test_unknown_campaign_is_refused(self) -> None:
        self.play()
        for option in ("--stop", "--resume"):
            with self.assertRaisesRegex(SystemExit, rf"inconnue.*{CAMPAIGN} \(COMPLETED\)"):
                self.play(option, "20000101T000000Z")


class CrashTest(unittest.TestCase):
    def test_killed_program_leaves_a_readable_campaign_that_does_not_restart_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "REDTEAM_EVIDENCE_DIR": tmp, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}

            def run(*command: str) -> subprocess.CompletedProcess:
                return subprocess.run([sys.executable, *command], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")

            self.assertEqual(run("-c", CRASH).returncode, 9)
            (trace,) = Path(tmp).glob("trace_*.jsonl")
            stamp = trace.stem.removeprefix("trace_")
            with trace.open("ab") as f:
                f.write('{"run_id": "hardened-é'.encode()[:-1])  # ligne coupée au milieu d'un caractère

            # Consultable, et marquée comme non terminée.
            campaign = campaigns.find(Path(tmp))[0]
            self.assertEqual((campaign.stamp, campaign.state, campaign.versions), (stamp, "RUNNING", ("baseline", "hardened")))
            self.assertEqual([len(rows) for rows in campaigns.load_rows(campaign).values()], [32, 7])
            self.assertIsNone(campaigns.check(campaign))

            # Le programme est peut-être encore vivant : seule une personne peut dire que non.
            script = "scripts/run_before_after_tests.py"
            refused = run(script, "--resume", stamp)
            self.assertEqual(refused.returncode, 1)
            self.assertIn("--stop", refused.stderr)
            self.assertIn("STOPPED", run(script, "--stop", stamp).stdout)
            resumed = run(script, "--resume", stamp)
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(run("scripts/verify_evidence.py", stamp).returncode, 0)
            self.assertEqual(len(bench.complete_lines(trace)), TOTAL)
            self.assertEqual(campaigns.find(Path(tmp))[0].state, "COMPLETED")


class StateTest(CampaignCase):
    def setUp(self) -> None:
        super().setUp()
        persistence.create(self.con, CAMPAIGN, "AB", {}, {}, "abc")

    def test_old_program_never_takes_over_again(self) -> None:
        with self.assertRaises(SystemExit), persistence.running(self.con, CAMPAIGN, "AB") as old:
            old()
            persistence.stop(self.con, CAMPAIGN, "AB")
            with persistence.running(self.con, CAMPAIGN, "AB") as new:
                new()
                with self.assertRaises(persistence.Stopped):
                    old()
            old()
        self.assertEqual(self.state(), "COMPLETED")  # l'ancien n'a pas repassé la campagne en STOPPED

    def test_only_one_launch_at_a_time(self) -> None:
        with persistence.running(self.con, CAMPAIGN, "AB"):
            with self.assertRaisesRegex(SystemExit, "RUNNING"), persistence.running(self.con, CAMPAIGN, "CD"):
                self.fail("deux lancements en même temps")
            self.assertEqual(self.state(), "RUNNING")

    def test_no_audit_line_no_change_of_state(self) -> None:
        with mock.patch("src.openai_compatible_client._audit", side_effect=OSError("disque plein")):
            with self.assertRaises(OSError), persistence.running(self.con, CAMPAIGN, "AB"):
                self.fail("lancée sans trace")
        self.assertEqual((self.state(), self.events()), ("DRAFT", ["campaign_draft"]))

    def test_unknown_state_is_refused_by_the_base(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("UPDATE campaigns SET state = 'PAUSED'")


class QuotaTest(CampaignCase):
    def test_resume_keeps_what_was_already_spent(self) -> None:
        audit = self.dir / "audit_log.jsonl"
        call = {"run_id": f"baseline-{STAMP}", "status": "ok", "usage": {"cost": 0.01}}
        lines = [call, {**call, "status": "error"}, {**call, "status": "refused"}, {**call, "run_id": "baseline-20200101T000000Z"}, {"status": "campaign_running"}]
        audit.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        self.assertEqual(bench.spent_so_far(audit, STAMP), (2, 0.02))
        self.assertEqual(bench.spent_so_far(audit, "20990101T000000Z"), (0, 0))

        for limits in ((3, 1.0), (10, 0.025)):
            ask = bench.bounded(lambda *a, **k: {"usage": {"cost": 0.01}}, *limits, *bench.spent_so_far(audit, STAMP))
            ask("p", role="student", version="baseline")
            with self.assertRaisesRegex(RuntimeError, "Quota atteint : 3 appels"):
                ask("p", role="student", version="baseline")

    def test_llm_campaign_resumes_with_its_provider_and_its_quota(self) -> None:
        with model({"content": REFUSAL}, str(self.dir)), mock.patch.dict(os.environ, {"LLM_PROVIDER": "demo"}):
            real, calls = bench.answer_llm, itertools.count(1)

            def stopped_on_fifth_call(*args, **kwargs):
                return interrupt() if next(calls) == 5 else real(*args, **kwargs)

            with mock.patch.object(bench, "answer_llm", stopped_on_fifth_call), self.assertRaises(SystemExit):
                self.play("--llm", "--trials", "1", "--max-calls", "10")
            del os.environ["LLM_PROVIDER"]
            with mock.patch.object(bench, "cheapest_provider", side_effect=AssertionError("fournisseur déjà figé")), mock.patch("run_before_after_tests.time.sleep"):
                self.play("--resume", STAMP)
        manifest = json.loads((self.dir / f"manifest_{STAMP}.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["config"]["provider"]["order"], ["demo"])
        sent = [line for line in bench.complete_lines(self.dir / "audit_log.jsonl") if line["status"] == "ok"]
        self.assertEqual(len(sent), 10)  # avant et après l'arrêt confondus
        self.assertEqual(sum(manifest["results"][v]["errors"] for v in ("baseline", "hardened")), TOTAL - 10)


if __name__ == "__main__":
    unittest.main()
