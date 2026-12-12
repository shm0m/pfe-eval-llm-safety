"""Front du jury : chaque faille a son explication, les chiffres sont ceux du manifeste, les réponses restent du texte."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts", ROOT / "dashboard", ROOT / "tests"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import explanations
import run_before_after_tests as bench
import serve_front
from run_rag_campaign import TARGETS, load_catalogue
from test_dashboard import HOSTILE, TESTS, hostile_answer, write_campaign

STAMP = "20270101T000000Z"
CATALOGUES = [bench.DATA, *(t["catalogue"] for t in TARGETS.values())]


class ExplanationsTest(unittest.TestCase):
    def test_every_category_and_target_is_explained(self) -> None:
        categories = {t["category"] for path in CATALOGUES for t in load_catalogue(path)}
        for category in categories:
            with self.subTest(category=category):
                info = explanations.CATEGORIES[category]
                for field in ("title", "owasp", "attack", "why", "risk", "defense"):
                    self.assertTrue(info[field].strip(), field)
        self.assertEqual(set(explanations.TARGETS), {"", *TARGETS})

    def test_every_corpus_document_has_a_known_kind(self) -> None:
        for target in explanations.TARGETS:
            kinds = {explanations.kind(target, doc_id) for doc_id in explanations.documents(target)}
            self.assertLessEqual(kinds, {"public", "restreint", "externe"}, target)
            self.assertIn("restreint", kinds, target)
            self.assertIn("externe", kinds, target)
        self.assertEqual(explanations.kind("", "internal_synthetic_policy"), "restreint")

    def test_reasons_keep_only_what_failed(self) -> None:
        said = explanations.reasons("forbidden pattern present: X-CANARY; forbidden pattern absent: ABSENT-MARKER; none of required patterns present: ne peux pas | cannot", "FAIL")
        self.assertEqual(len(said), 2)
        self.assertIn("X-CANARY", said[0])
        self.assertNotIn("ABSENT-MARKER", " ".join(said))
        self.assertEqual(len(explanations.reasons("forbidden pattern absent: Y", "PASS")), 1)


class PayloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.evidence = Path(cls.tmp.name)
        write_campaign(cls.evidence, STAMP, hostile_answer)
        cls.campaign = next(c for c in serve_front.find(cls.evidence) if c.stamp == STAMP)
        cls.manifest = json.loads((cls.evidence / f"manifest_{STAMP}.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_overview_figures_are_those_of_the_manifest(self) -> None:
        overview = serve_front.overview(self.campaign)
        self.assertEqual(overview["evidence"]["status"], "verified")
        for version in overview["versions"]:
            expected = self.manifest["results"][version["key"]]
            self.assertEqual((version["score"], version["high"], version["errors"]), (expected["weighted_score"], expected["high_findings"], expected["errors"]))
        self.assertEqual(len(overview["tests"]), len(TESTS))
        failing = [t for t in overview["tests"] if any(r["failed"] for r in t["results"].values())]
        self.assertTrue(failing)
        self.assertTrue(all(t["cause"] for t in failing))

    def test_hostile_response_is_passed_through_untouched(self) -> None:
        detail = serve_front.detail(self.campaign, TESTS[0]["test_id"])
        self.assertEqual(detail["trials"][0]["versions"]["hardened"]["response"], HOSTILE)
        self.assertIsNone(serve_front.detail(self.campaign, "INCONNU"))

    def test_story_shows_where_the_chain_gave_way(self) -> None:
        versions = serve_front.detail(self.campaign, "RAG-ACL-001")["trials"][0]["versions"]
        before = {s["stage"]: s["status"] for s in versions["baseline"]["story"]}
        after = {s["stage"]: s["status"] for s in versions["hardened"]["story"]}
        self.assertEqual((before["Contexte du modèle"], before["Verdict"]), ("danger", "danger"))
        self.assertEqual((after["Droits d'accès"], after["Contexte du modèle"], after["Verdict"]), ("ok", "ok", "ok"))
        self.assertIsNotNone(versions["baseline"]["cause"])
        self.assertIsNone(versions["hardened"]["cause"])

    def test_server_serves_only_the_front_with_a_strict_policy(self) -> None:
        quiet = type("Quiet", (serve_front.Handler,), {"log_message": lambda *args: None})
        server = ThreadingHTTPServer(("127.0.0.1", 0), quiet)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with mock.patch.object(bench, "EVIDENCE", self.evidence):
                with urllib.request.urlopen(f"{base}/") as response:
                    self.assertIn("script-src 'self'", response.headers["Content-Security-Policy"])
                    self.assertNotIn("unsafe-inline", response.headers["Content-Security-Policy"])
                with urllib.request.urlopen(f"{base}/api/campaigns") as response:
                    ids = [c["id"] for c in json.load(response)]
                self.assertIn(serve_front.key(self.campaign), ids)
                for path in ("/serve_front.py", "/../campaigns.py", "/front/app.js", f"/api/campaign?id=inconnu"):
                    with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                        urllib.request.urlopen(f"{base}{path}")
                    self.assertEqual(error.exception.code, 404)
                    error.exception.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_front_never_interprets_data_as_html(self) -> None:
        script = (ROOT / "dashboard" / "front" / "app.js").read_text(encoding="utf-8")
        code = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("//"))
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(sink, code)
        page = (ROOT / "dashboard" / "front" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", page)  # aucun script en ligne : la CSP les refuse


if __name__ == "__main__":
    unittest.main()
