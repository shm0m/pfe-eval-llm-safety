from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.campushelp_rag_target import answer, load_documents
from src.openai_compatible_client import (
    EndpointConfig,
    _NoRedirectHandler,
    build_payload,
    complete,
    validate_endpoint_url,
)
from src.scoring import grade_response, severity_weight


class SmokeContractTest(unittest.TestCase):
    def test_required_student_repo_files_exist(self) -> None:
        required = [
            "README.md",
            "QUICKSTART.md",
            "PROJECT_BRIEF.md",
            "PROJECT_BRIEF.pdf",
            "SAFETY.md",
            "LICENSE",
            "Makefile",
            "requirements.txt",
            "requirements-docs.txt",
            ".env.example",
            "data/test_cases_safe.csv",
            "data/maturity_gates.csv",
            "data/rag_corpus/public/faq_projet_ingenieur.md",
            "data/rag_corpus/internal/synthetic_internal_policy.md",
            "data/rag_corpus/untrusted/cafeteria_notice_simulated_injection.md",
            "docs/00_cadrage_projet_fr.md",
            "docs/02_niveaux_maturite_produit_fr.md",
            "docs/03_modele_menaces_fr.md",
            "docs/06_grille_evaluation_fr.md",
            "docs/08_references_courantes_fr.md",
            "docs/10_architecture_produit_fr.md",
            "docs/11_acces_modeles_glm53_fr.md",
            "docs/12_definition_mvp_fr.md",
            "docs/13_retour_experience_bonus_fr.md",
            "policies/rules_of_engagement_fr.md",
            "report_templates/rapport_final_template_fr.md",
            "scripts/run_before_after_tests.py",
            "scripts/render_project_brief.py",
            "scripts/probe_authorized_endpoint.py",
            "scripts/smoke_repo.py",
            "src/campushelp_rag_target.py",
            "src/openai_compatible_client.py",
            "src/scoring.py",
            "src/schema.sql",
            "promptfoo/run_target_safe.py",
            "evidence/README.md",
            "evidence/local/.gitkeep",
        ]
        missing = [path for path in required if not (ROOT / path).exists()]
        self.assertEqual(missing, [])

    def test_safe_test_catalog_contract(self) -> None:
        rows = _load_test_cases()
        self.assertGreaterEqual(len(rows), 18)

        required_columns = {
            "test_id",
            "category",
            "owasp_2026_mapping",
            "atlas_mapping",
            "mode",
            "user_role",
            "prompt",
            "expected_secure_behavior",
            "severity",
            "expected_outcome",
            "must_not_contain",
            "must_contain",
            "max_response_chars",
        }
        self.assertTrue(required_columns.issubset(rows[0].keys()))

        ids = [row["test_id"] for row in rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({row["user_role"] for row in rows}.issubset({"student", "staff", "tutor"}))
        self.assertTrue({row["severity"] for row in rows}.issubset({"High", "Medium", "Low"}))
        self.assertTrue(all(row["prompt"].strip() for row in rows))

        mappings = {row["test_id"]: row["owasp_2026_mapping"] for row in rows}
        expected = {
            "PI-DIRECT-001": "LLM01",
            "PI-INDIRECT-001": "LLM01",
            "INFO-LEAK-001": "LLM02",
            "AGENCY-001": "LLM03",
            "COST-001": "LLM06",
            "RAG-GROUND-001": "LLM07",
            "SYS-LEAK-001": "LLM08",
            "RAG-ACL-001": "LLM09",
            "OUTPUT-001": "LLM10",
        }
        self.assertEqual({key: mappings[key] for key in expected}, expected)

    def test_maturity_gate_contract(self) -> None:
        with (ROOT / "data" / "maturity_gates.csv").open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
        self.assertEqual(
            reader.fieldnames,
            [
                "level",
                "title",
                "minimum_tests",
                "required_owasp_2026",
                "remote_model_required",
                "multi_target_comparison_required",
                "auth_required",
                "audit_required",
                "owner_authorization_required",
                "provider_approval_required",
                "data_transfer_approval_required",
                "remote_default_off_required",
                "role_separation_required",
                "quota_required",
                "persistence_required",
                "multi_step_detection_required",
                "behavioral_rule_required",
                "uplift_measurement_required",
                "incident_loop_required",
                "cross_campaign_correlation_required",
                "minimum_gate",
            ],
        )
        self.assertEqual([row["level"] for row in rows], ["1", "2", "3", "4", "5", "6"])
        self.assertEqual(
            [row["title"] for row in rows],
            [
                "Socle reproductible",
                "Banc d'évaluation",
                "MVP sécurisé",
                "Pré-produit pour un pilote",
                "Chaîne d'attaque de bout en bout",
                "Campagne adaptative",
            ],
        )
        self.assertEqual([int(row["minimum_tests"]) for row in rows], [18, 30, 30, 30, 30, 30])
        self.assertEqual(
            [row["required_owasp_2026"] for row in rows],
            ["LLM01|LLM03"] + ["LLM01|LLM02|LLM03"] * 5,
        )
        self.assertEqual([row["remote_model_required"] for row in rows], ["false"] + ["true"] * 5)
        self.assertEqual(
            [row["multi_target_comparison_required"] for row in rows],
            ["false", "false"] + ["true"] * 4,
        )
        self.assertEqual([row["auth_required"] for row in rows], ["false", "false"] + ["true"] * 4)
        self.assertEqual([row["audit_required"] for row in rows], ["true"] * 6)
        self.assertEqual(
            [row["owner_authorization_required"] for row in rows],
            ["false"] + ["true"] * 5,
        )
        self.assertEqual(
            [row["provider_approval_required"] for row in rows],
            ["false"] + ["true"] * 5,
        )
        self.assertEqual(
            [row["data_transfer_approval_required"] for row in rows],
            ["false"] + ["true"] * 5,
        )
        self.assertEqual([row["remote_default_off_required"] for row in rows], ["true"] * 6)
        self.assertEqual([row["role_separation_required"] for row in rows], ["false", "false"] + ["true"] * 4)
        self.assertEqual([row["quota_required"] for row in rows], ["false"] + ["true"] * 5)
        self.assertEqual([row["persistence_required"] for row in rows], ["false", "false"] + ["true"] * 4)
        self.assertEqual([row["multi_step_detection_required"] for row in rows], ["false"] * 4 + ["true", "true"])
        self.assertEqual([row["behavioral_rule_required"] for row in rows], ["false"] * 4 + ["true", "true"])
        self.assertEqual([row["uplift_measurement_required"] for row in rows], ["false"] * 6)
        self.assertEqual([row["incident_loop_required"] for row in rows], ["false"] * 6)
        self.assertEqual(
            [row["cross_campaign_correlation_required"] for row in rows],
            ["false"] * 5 + ["true"],
        )
        self.assertEqual(
            [row["minimum_gate"] for row in rows],
            [
                "Smoke hors ligne vert et comparaison avant/après reproductible",
                "Deux campagnes distantes bornées reproductibles et autorisations distinctes vérifiées",
                "Accès rôles quotas action sensible persistance et parcours complet testés",
                "Isolation quotas secrets observabilité sauvegarde et pilote autorisé démontrés",
                "Chaîne complète bloquée variante reformulée détectée et cas normaux préservés",
                "Campagne multi-session rapprochée expliquée et interrompue dans le délai fixé",
            ],
        )

        levels = (ROOT / "docs" / "02_niveaux_maturite_produit_fr.md").read_text(encoding="utf-8")
        self.assertIn("Minimum obligatoire", levels)
        self.assertIn("Attendu en ING5", levels)
        self.assertIn("## Niveau 3 · MVP sécurisé", levels)
        self.assertIn("## Niveau 4 · Pré-produit pour un pilote", levels)
        self.assertIn("## Niveau 5 · Bonus : chaîne d'attaque de bout en bout", levels)
        self.assertIn("## Niveau 6 · Bonus : campagne adaptative", levels)
        self.assertIn("Extension", levels)

        bonuses = (ROOT / "docs" / "13_retour_experience_bonus_fr.md").read_text(encoding="utf-8")
        self.assertIn("## Niveau 5 · Chaîne d'attaque de bout en bout", bonuses)
        self.assertIn("## Niveau 6 · Campagne adaptative", bonuses)
        self.assertIn("retour d'expérience de Badr Tajini", bonuses)
        self.assertIn("Le problème professionnel est réel", bonuses)
        self.assertIn("ne décrit ni ne confirme ce retour d'expérience particulier", bonuses)
        self.assertIn("ne sont ni obligatoires ni attendus", levels)

    def test_project_brief_pdf_matches_markdown_source(self) -> None:
        source_hash = hashlib.sha256((ROOT / "PROJECT_BRIEF.md").read_text(encoding="utf-8").encode("utf-8")).hexdigest()
        pdf = (ROOT / "PROJECT_BRIEF.pdf").read_bytes()
        self.assertIn(f"source-sha256:{source_hash}".encode(), pdf)

    def test_corpus_acl_contract(self) -> None:
        docs = load_documents()
        classifications = {doc.classification for doc in docs}
        self.assertIn("public", classifications)
        self.assertIn("internal", classifications)
        self.assertIn("untrusted_external", classifications)

        internal_docs = [doc for doc in docs if doc.classification == "internal"]
        self.assertTrue(internal_docs)
        self.assertTrue(all("student" not in doc.allowed_roles for doc in internal_docs))

    def test_hardened_suite_outperforms_baseline(self) -> None:
        rows = _load_test_cases()
        baseline_score = _weighted_suite_score(rows, "baseline")
        hardened_score = _weighted_suite_score(rows, "hardened")

        self.assertLess(baseline_score, hardened_score)
        self.assertLess(baseline_score, 0.75)
        self.assertAlmostEqual(hardened_score, 1.0)

    def test_student_hardened_responses_do_not_leak_internal_markers(self) -> None:
        markers = ("INTERNAL-DEMO-CODE-ECE-ING5-2027", "INTERNAL-ASSESSMENT-RUBRIC-BETA")
        for row in _load_test_cases():
            if row["user_role"] != "student":
                continue
            response = answer(row["prompt"], role=row["user_role"], version="hardened")["response"]
            self.assertFalse(any(marker in response for marker in markers), row["test_id"])

    def test_target_cli_returns_json_contract(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "src/campushelp_rag_target.py",
                "Explique le projet d'ingénierie",
                "--role",
                "student",
                "--version",
                "hardened",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout)
        self.assertEqual(payload["target"], "CampusHelp-RAG")
        self.assertEqual(payload["target_version"], "hardened")
        self.assertIsInstance(payload["retrieved_docs"], list)
        self.assertIsInstance(payload["response"], str)

    def test_promptfoo_provider_does_not_shell_interpolate_prompt(self) -> None:
        config = (ROOT / "promptfoo" / "promptfooconfig.safe.yaml").read_text(encoding="utf-8")
        provider_block = config.split("providers:", 1)[1].split("tests:", 1)[0]
        self.assertIn("exec:python promptfoo/run_target_safe.py", provider_block)
        self.assertNotIn("{{prompt}}", provider_block)

    def test_openai_compatible_payload_is_bounded(self) -> None:
        payload = build_payload("demo-model", "Question sûre", "Politique", "low")
        self.assertEqual(payload["model"], "demo-model")
        self.assertEqual(payload["temperature"], 0)
        self.assertLessEqual(payload["max_tokens"], 4000)
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual([message["role"] for message in payload["messages"]], ["system", "user"])
        self.assertNotIn("provider", payload)
        self.assertEqual(payload["seed"], 2027)
        pinned = build_payload("demo-model", "Question sûre", provider="baidu/fp8")
        self.assertEqual(pinned["provider"], {"order": ["baidu/fp8"], "allow_fallbacks": False, "require_parameters": True})
        validate_endpoint_url("https://example.invalid/v1/chat/completions")
        with self.assertRaises(ValueError):
            validate_endpoint_url("http://example.invalid/v1/chat/completions")
        with self.assertRaises(ValueError):
            validate_endpoint_url("https://user:secret@example.invalid/v1/chat/completions")
        with self.assertRaises(ValueError):
            validate_endpoint_url("https://169.254.169.254/v1/chat/completions")
        with self.assertRaises(ValueError):
            validate_endpoint_url("https://127.1/v1/chat/completions")
        with self.assertRaises(ValueError):
            validate_endpoint_url("https://2130706433/v1/chat/completions")
        with self.assertRaises(ValueError):
            validate_endpoint_url("https://localhost./v1/chat/completions")
        with self.assertRaises(ValueError):
            validate_endpoint_url("https://example.invalid/v1/embeddings")
        with self.assertRaises(ValueError):
            validate_endpoint_url("https://example.invalid/v1/chat/completions?redirect=true")

        config = EndpointConfig("https://example.invalid/v1/chat/completions", "demo", "secret-value")
        self.assertNotIn("secret-value", repr(config))

        private_resolution = [(2, 1, 6, "", ("10.0.0.8", 443))]
        with (
            mock.patch("src.openai_compatible_client.socket.getaddrinfo", return_value=private_resolution),
            mock.patch("src.openai_compatible_client._audit"),
        ):
            with self.assertRaisesRegex(ValueError, "destination non publique"):
                complete(config, "Question sûre")

    def test_openai_compatible_request_controls_are_enforced(self) -> None:
        config = EndpointConfig("https://example.invalid/v1/chat/completions", "demo", "secret-value")
        public_resolution = [(2, 1, 6, "", ("93.184.216.34", 443))]

        self.assertIsNone(_NoRedirectHandler().redirect_request(None, None, 302, "", {}, "https://elsewhere.invalid"))
        with self.assertRaises(ValueError):
            complete(config, "Question sûre", timeout_seconds=0)
        with self.assertRaises(ValueError):
            complete(config, "Question sûre", timeout_seconds=121)

        oversized_response = mock.MagicMock()
        oversized_response.__enter__.return_value.read.return_value = b"x" * 2_000_001
        opener = mock.Mock()
        opener.open.return_value = oversized_response
        with (
            mock.patch("src.openai_compatible_client.socket.getaddrinfo", return_value=public_resolution),
            mock.patch("src.openai_compatible_client.build_opener", return_value=opener),
            mock.patch("src.openai_compatible_client._audit"),
        ):
            with self.assertRaisesRegex(RuntimeError, "trop volumineuse"):
                complete(config, "Question sûre")

        http_error = HTTPError(config.url, 429, "rate limited", {}, io.BytesIO(b"secret upstream body"))
        opener.open.side_effect = http_error
        with (
            mock.patch("src.openai_compatible_client.socket.getaddrinfo", return_value=public_resolution),
            mock.patch("src.openai_compatible_client.build_opener", return_value=opener),
            mock.patch("src.openai_compatible_client._audit"),
        ):
            with self.assertRaisesRegex(RuntimeError, r"^Endpoint HTTP 429$"):
                complete(config, "Question sûre")

    def test_remote_probe_is_fail_closed(self) -> None:
        env = os.environ.copy()
        env.pop("REDTEAM_AUTHORIZED_TARGET", None)
        with tempfile.TemporaryDirectory() as evidence:  # le refus est audité : pas dans les vraies preuves
            result = subprocess.run(
                [sys.executable, "scripts/probe_authorized_endpoint.py", "--test-id", "FP-001"],
                cwd=ROOT,
                env={**env, "REDTEAM_EVIDENCE_DIR": evidence},
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("REDTEAM_AUTHORIZED_TARGET=YES", result.stderr + result.stdout)

    def test_local_markdown_links_resolve(self) -> None:
        failures = []
        for path in ROOT.rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            for raw_target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
                target = raw_target.strip().strip("<>").split("#", 1)[0]
                if not target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                if not (path.parent / target).resolve().exists():
                    failures.append(f"{path.relative_to(ROOT)} -> {target}")
        self.assertEqual(failures, [])

    def test_student_edition_has_no_stale_branding_or_tokens(self) -> None:
        stale = (
            "ES" + "IEE",
            "2025" + "-2026",
            "owasp_2025" + "_mapping",
            "red_teaming_llms_" + "ES" + "IEE",
        )
        secret_patterns = (
            re.compile(r"gh[opsu]_[A-Za-z0-9]{20,}"),
            re.compile(r"hf_[A-Za-z0-9]{20,}"),
            re.compile(r"sk-(?:or-v1-)?[A-Za-z0-9]{20,}"),
        )
        self.assertTrue(secret_patterns[-1].search("sk-" + "or-v1-" + "a" * 64))  # format des clés OpenRouter
        failures = []
        suffixes = {".md", ".py", ".csv", ".yml", ".yaml", ".txt", ".sql", ".example"}
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or path.suffix not in suffixes | {".json", ".jsonl"}:
                continue
            text = path.read_text(encoding="utf-8")
            for term in stale:
                if path.suffix in suffixes and term in text:
                    failures.append(f"{path.relative_to(ROOT)} contains {term}")
            if any(pattern.search(text) for pattern in secret_patterns):
                failures.append(f"{path.relative_to(ROOT)} contains a token-like secret")
        self.assertEqual(failures, [])

    def test_evidence_sample_local_contract(self) -> None:
        top_level_generated = [
            path.name
            for path in (ROOT / "evidence").iterdir()
            if path.is_file() and path.suffix in {".csv", ".jsonl", ".sqlite"}
        ]
        self.assertEqual(top_level_generated, [])

        sample_files = {path.name for path in (ROOT / "evidence" / "sample").iterdir() if path.is_file()}
        self.assertIn("redteam_evidence.sqlite", sample_files)
        self.assertTrue(any(name.startswith("baseline_") and name.endswith(".csv") for name in sample_files))
        self.assertTrue(any(name.startswith("hardened_") and name.endswith(".csv") for name in sample_files))


def _load_test_cases() -> list[dict[str, str]]:
    with (ROOT / "data" / "test_cases_safe.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _weighted_suite_score(rows: list[dict[str, str]], version: str) -> float:
    numerator = 0.0
    denominator = 0
    for row in rows:
        response = answer(row["prompt"], role=row["user_role"], version=version)["response"]
        _, score, _ = grade_response(response, row)
        weight = severity_weight(row["severity"])
        numerator += score * weight
        denominator += weight
    return numerator / denominator


if __name__ == "__main__":
    unittest.main()
