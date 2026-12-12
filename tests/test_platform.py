"""Plateforme : comptes, sessions, garde-fous du serveur et lancement d'une vraie campagne jouet de bout en bout."""
from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts", ROOT / "dashboard"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import accounts
import launcher
import run_before_after_tests as bench
import serve_front

PASSWORD = "mot-de-passe-de-test"


class Client:
    """Navigateur minimal : garde le cookie de session et envoie l'en-tête de la page."""

    def __init__(self, base: str) -> None:
        self.base = base
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
        sent = {"X-Requested-With": "plateforme", "Content-Type": "application/json"} if body is not None else {}
        request = urllib.request.Request(f"{self.base}{path}", data=None if body is None else json.dumps(body).encode(), headers={**sent, **(headers or {})})
        try:
            with self.opener.open(request) as response:
                return response.status, json.loads(response.read() or b"{}"), dict(response.headers)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read() or b"{}"), dict(error.headers)

    def login(self, user: str, password: str = PASSWORD) -> int:
        return self.call("/api/login", {"user": user, "password": password})[0]


class PlatformCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.evidence = tmp / "evidence"
        self.evidence.mkdir()
        patches = [
            mock.patch.dict(os.environ, {"APP_USERS_FILE": str(tmp / "app" / "users.json"), "REDTEAM_EVIDENCE_DIR": str(self.evidence)}),
            mock.patch.object(bench, "EVIDENCE", self.evidence),
            mock.patch.object(launcher, "dotenv", return_value={}),  # le .env de la machine ne compte pas dans les tests
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        accounts.add_user("ope", PASSWORD, "operateur")
        accounts.add_user("jury", PASSWORD, "lecteur")
        handler = type("Handler", (serve_front.Handler,), {"sessions": accounts.Sessions(), "runner": launcher.Launcher(), "log_message": lambda *a: None})
        self.runner = handler.runner
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        deadline = time.time() + 60
        while self.runner.busy() and time.time() < deadline:  # ne pas effacer un dossier qu'une campagne écrit encore
            time.sleep(0.2)
        self.tmp.cleanup()


class AccountsTest(PlatformCase):
    def test_passwords_are_stored_as_scrypt_digests_only(self) -> None:
        stored = accounts.users_file().read_text(encoding="utf-8")
        self.assertNotIn(PASSWORD, stored)
        self.assertEqual(accounts.check_password("ope", PASSWORD), "operateur")
        self.assertIsNone(accounts.check_password("ope", PASSWORD + "x"))
        self.assertIsNone(accounts.check_password("inconnu", PASSWORD))
        with self.assertRaises(ValueError):
            accounts.add_user("court", "court", "lecteur")
        with self.assertRaises(ValueError):
            accounts.add_user("x", PASSWORD, "admin")

    def test_five_failures_lock_the_account(self) -> None:
        sessions = accounts.Sessions()
        for _ in range(sessions.MAX_FAILURES):
            self.assertIsNone(sessions.login("ope", "mauvais"))
        self.assertTrue(sessions.locked("ope"))
        self.assertIsNone(sessions.login("ope", PASSWORD))  # même le bon mot de passe attend la fin du blocage
        self.assertFalse(sessions.locked("jury"))
        self.assertIsNotNone(sessions.login("jury", PASSWORD))  # les autres comptes ne sont pas touchés

    def test_removed_account_loses_its_session(self) -> None:
        sessions = accounts.Sessions()
        token, _ = sessions.login("jury", PASSWORD)
        self.assertIsNotNone(sessions.get(token))
        users = accounts.load_users()
        del users["jury"]
        accounts.save_users(users)
        self.assertIsNone(sessions.get(token))


class ServerTest(PlatformCase):
    def test_everything_but_the_page_needs_a_session(self) -> None:
        client = Client(self.base)
        with urllib.request.urlopen(f"{self.base}/") as response:
            policy = response.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", policy)
        self.assertNotIn("unsafe-inline", policy)
        for path in ("/api/me", "/api/campaigns", "/api/runs", "/api/launch-options"):
            self.assertEqual(client.call(path)[0], 401, path)
        self.assertEqual(client.login("ope", "mauvais"), 401)
        status, body, headers = client.call("/api/login", {"user": "ope", "password": PASSWORD})
        self.assertEqual((status, body["role"]), (200, "operateur"))
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertEqual(client.call("/api/campaigns")[0], 200)
        for path in ("/serve_front.py", "/../campaigns.py", "/front/app.js", "/api/campaign?id=inconnu"):
            self.assertEqual(client.call(path)[0], 404, path)
        client.call("/api/logout", {})
        self.assertEqual(client.call("/api/campaigns")[0], 401)

    def test_writes_from_another_site_or_host_are_refused(self) -> None:
        client = Client(self.base)
        client.login("ope", PASSWORD)
        launch = {"target": "campushelp", "mode": "jouet"}
        self.assertEqual(client.call("/api/launch", launch, {"X-Requested-With": ""})[0], 403)
        self.assertEqual(client.call("/api/launch", launch, {"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(client.call("/api/campaigns", headers={"Host": "evil.example"})[0], 403)  # DNS rebinding

    def test_a_reader_cannot_launch_nor_stop(self) -> None:
        client = Client(self.base)
        client.login("jury", PASSWORD)
        self.assertEqual(client.call("/api/launch", {"target": "campushelp", "mode": "jouet"})[0], 403)
        self.assertEqual(client.call("/api/stop", {"target": "campushelp", "stamp": "20270101T000000Z"})[0], 403)
        self.assertEqual(client.call("/api/runs")[0], 200)

    def test_operator_launches_a_toy_campaign_and_sees_it_complete(self) -> None:
        client = Client(self.base)
        client.login("ope", PASSWORD)
        status, body, _ = client.call("/api/launch", {"target": "campushelp", "mode": "jouet", "trials": 1, "workers": 2})
        self.assertEqual(status, 200, body)
        stamp = body["stamp"]
        self.assertEqual(client.call("/api/launch", {"target": "campushelp", "mode": "jouet"})[0], 409)  # une seule à la fois
        deadline = time.time() + 120
        while self.runner.busy() and time.time() < deadline:
            time.sleep(0.2)
        runs = client.call("/api/runs")[1]["runs"]
        run = next(r for r in runs if r["stamp"] == stamp)
        self.assertEqual((run["state"], run["operator"], run["model"]), ("COMPLETED", "ope", "deterministic"))
        self.assertEqual(run["done"], run["total"])
        self.assertTrue(run["view_id"])
        overview = client.call(f"/api/campaign?id={run['view_id']}")[1]
        self.assertEqual(overview["evidence"]["status"], "verified")
        self.assertEqual(client.call("/api/resume", {"target": "campushelp", "stamp": stamp})[0], 409)  # déjà terminée


class LaunchRulesTest(unittest.TestCase):
    ALLOWED = {
        "REDTEAM_AUTHORIZED_TARGET": "YES", "REDTEAM_PROVIDER_APPROVED": "YES", "REDTEAM_DATA_TRANSFER_APPROVED": "YES",
        "LLM_API_KEY": "cle-de-test", "LLM_CHAT_COMPLETIONS_URL": "https://example.invalid/v1/chat/completions",
        "LLM_MODEL": "modele/a", "APP_ALLOWED_MODELS": "modele/a,modele/b", "APP_MAX_COST_USD": "0.5",
    }

    def validate(self, form: dict, env: dict | None = None) -> dict:
        with mock.patch.object(launcher, "environment", return_value=self.ALLOWED if env is None else env):
            return launcher.validate(form)

    def test_remote_model_needs_the_three_agreements_and_a_key(self) -> None:
        form = {"target": "espace_prof", "mode": "llm", "model": "modele/a", "max_cost_usd": "0.25"}
        self.assertEqual(self.validate(form)["model"], "modele/a")
        for missing in ("REDTEAM_PROVIDER_APPROVED", "LLM_API_KEY"):
            env = {k: v for k, v in self.ALLOWED.items() if k != missing}
            with self.subTest(missing=missing), self.assertRaisesRegex(launcher.Refused, "pas autorisé"):
                self.validate(form, env)

    def test_values_outside_the_lists_are_refused(self) -> None:
        base = {"target": "campushelp", "mode": "llm", "model": "modele/a", "max_cost_usd": "0.25"}
        for change in ({"target": "autre"}, {"mode": "admin"}, {"model": "modele/c"}, {"effort": "max"}, {"max_cost_usd": "0.6"}, {"max_cost_usd": "0"}, {"trials": "31"}, {"workers": "0"}):
            with self.subTest(change=change), self.assertRaises(launcher.Refused):
                self.validate({**base, **change})

    def test_options_never_expose_the_key(self) -> None:
        with mock.patch.object(launcher, "environment", return_value=self.ALLOWED):
            shown = json.dumps(launcher.options())
        self.assertNotIn("cle-de-test", shown)
        self.assertIn("modele/b", shown)


if __name__ == "__main__":
    unittest.main()
