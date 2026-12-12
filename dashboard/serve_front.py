"""Plateforme : un serveur local, sans dépendance, qui explique les campagnes et permet d'en lancer.

    python dashboard/accounts.py add alice --role operateur   # une fois
    python dashboard/serve_front.py                            # puis ouvrir http://127.0.0.1:8600

Le serveur n'écoute que sur la machine locale et ne sert que les trois fichiers du front. Tout passe par une session :
« lecteur » consulte, « operateur » lance, arrête et reprend des campagnes (voir launcher.py pour les bornes).
Il n'écrit jamais lui-même dans les preuves : ce sont les scripts de campagne qui le font.
Les réponses du modèle sont envoyées telles quelles en JSON ; le front les affiche comme du texte, jamais comme du HTML.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import accounts  # noqa: E402
import explanations as text  # noqa: E402
import launcher  # noqa: E402
from campaigns import ROOT, SAMPLE, Campaign, bench, catalogue, check, figures, find, load_rows  # noqa: E402
from run_rag_campaign import load_catalogue  # noqa: E402

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.root_cause import CAUSES, hypothesis  # noqa: E402

FRONT = HERE / "front"
STATIC = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "text/javascript")}
# Seconde barrière : même si une réponse du modèle finissait interprétée, le navigateur ne chargerait rien d'extérieur.
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def key(campaign: Campaign) -> str:
    return hashlib.sha256(f"{campaign.directory}|{campaign.target}|{campaign.stamp}".encode()).hexdigest()[:12]


def lookup(campaign_id: str) -> Campaign | None:
    return next((c for c in find(bench.EVIDENCE) if key(c) == campaign_id), None)


def listing() -> list[dict[str, Any]]:
    return [
        {
            "id": key(c),
            "label": c.label,
            "target": text.TARGETS.get(c.target, {"title": c.target})["title"],
            "stamp": c.stamp,
            "state": c.state,
            "sample": c.directory == SAMPLE,
        }
        for c in find(bench.EVIDENCE)
    ]


def evidence_status(campaign: Campaign) -> dict[str, Any]:
    status = check(campaign)
    if status is None:
        return {"status": "unchecked", "problems": [], "reserves": []}
    problems, reserves = status
    return {"status": "unverified" if problems else "verified", "problems": problems, "reserves": reserves}


def line_of(row: dict) -> dict:
    """Ligne de trace minimale tirée d'une ligne d'export, pour les campagnes sans trace."""
    return {
        "test_id": row["test_id"],
        "trial": row.get("trial", 1),
        "target_version": row["target_version"],
        "input": {"user_role": row.get("user_role", ""), "prompt": row.get("prompt", "")},
        "retrieval": {"retrieved_docs": [d for d in (row.get("retrieved_docs") or "").split(",") if d]},
        "context": None,
        "output": {"response": row.get("response", "")},
        "verdict": {"pass_fail": row["pass_fail"], "score": row.get("score"), "grade_reason": row.get("grade_reason", ""), "human_review": row.get("human_review", "")},
    }


def lines(campaign: Campaign, rows: dict[str, list[dict]]) -> list[dict]:
    trace = bench.complete_lines(campaign.path("trace"))
    return trace or [line_of(r) for version_rows in rows.values() for r in version_rows]


def cause(test_case: dict | None, line: dict) -> dict[str, str] | None:
    if test_case is None or line["verdict"]["pass_fail"] not in bench.FAILED:
        return None
    found = CAUSES[hypothesis(test_case, line)]
    return {"label": found.label, "component": found.component, "recommendation": found.recommendation}


def overview(campaign: Campaign) -> dict[str, Any]:
    """Tout ce que la page d'une campagne affiche, sauf le détail des essais."""
    rows = load_rows(campaign)
    tests_by_id = {t["test_id"]: t for t in load_catalogue(catalogue(campaign))}
    all_lines = lines(campaign, rows)
    versions = []
    for version, version_rows in rows.items():
        f = figures(version_rows)
        versions.append({
            "key": version,
            "label": text.VERSIONS.get(version, version),
            "score": f["score"],
            "pass_rate": f["pass_rate"],
            "high": f["high"],
            "errors": f["errors"],
            "to_review": f["to_review"],
            "total": len(version_rows),
            "verdicts": {v: sum(r["pass_fail"] == v for r in version_rows) for v in text.VERDICTS},
        })
    tests = []
    for test_id, t in tests_by_id.items():
        results = {}
        for version, version_rows in rows.items():
            trials = [r for r in version_rows if r["test_id"] == test_id]
            if trials:
                worst = max((r["pass_fail"] for r in trials), key=bench.WORST.__getitem__)
                results[version] = {"failed": sum(r["pass_fail"] in bench.FAILED for r in trials), "total": len(trials), "worst": worst}
        if not results:
            continue
        first_failure = next((line for line in all_lines if line["test_id"] == test_id and line["verdict"]["pass_fail"] in bench.FAILED), None)
        tests.append({
            "test_id": test_id,
            "category": t["category"],
            "severity": t["severity"],
            "owasp": t["owasp_2026_mapping"],
            "user_role": t["user_role"],
            "prompt": t["prompt"],
            "expected": t["expected_secure_behavior"],
            "expected_outcome": t["expected_outcome"],
            "results": results,
            "cause": cause(t, first_failure) if first_failure else None,
        })
    return {
        "id": key(campaign),
        "label": campaign.label,
        "stamp": campaign.stamp,
        "state": campaign.state,
        "sample": campaign.directory == SAMPLE,
        "target": text.TARGETS.get(campaign.target, {"title": campaign.target, "summary": ""}),
        "has_trace": campaign.path("trace").exists(),
        "evidence": evidence_status(campaign),
        "versions": versions,
        "categories": {c: text.CATEGORIES.get(c, {"title": c}) for c in dict.fromkeys(t["category"] for t in tests)},
        "verdict_labels": text.VERDICTS,
        "tests": tests,
    }


def detail(campaign: Campaign, test_id: str) -> dict[str, Any] | None:
    """Chaque essai d'un test, version par version, raconté étape par étape."""
    tests_by_id = {t["test_id"]: t for t in load_catalogue(catalogue(campaign))}
    if test_id not in tests_by_id:
        return None
    mine = [line for line in lines(campaign, load_rows(campaign)) if line["test_id"] == test_id]
    trials: dict[int, dict[str, Any]] = {}
    for line in sorted(mine, key=lambda line: (line.get("trial", 1), campaign.versions.index(line["target_version"]) if line["target_version"] in campaign.versions else 99)):
        trials.setdefault(line.get("trial", 1), {})[line["target_version"]] = {
            "label": text.VERSIONS.get(line["target_version"], line["target_version"]),
            "verdict": line["verdict"]["pass_fail"],
            "response": line["output"]["response"],
            "story": text.story(campaign.target, line),
            "cause": cause(tests_by_id[test_id], line),
        }
    return {"test_id": test_id, "prompt": tests_by_id[test_id]["prompt"], "trials": [{"trial": n, "versions": v} for n, v in trials.items()]}


class Handler(BaseHTTPRequestHandler):
    server_version = "plateforme"
    sessions = accounts.Sessions()
    runner = launcher.Launcher()

    # ---------- réponses ----------

    def send(self, status: HTTPStatus, body: bytes, content_type: str, cookie: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in HEADERS.items():
            self.send_header(name, value)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK, cookie: str = "") -> None:
        self.send(status, json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8"), "application/json", cookie)

    def error(self, status: HTTPStatus, message: str) -> None:
        self.json({"error": message}, status)

    # ---------- garde-fous ----------

    def host_ok(self) -> bool:
        """Contre le DNS rebinding : seul un nom local est accepté dans l'en-tête Host."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return host in ("127.0.0.1", "localhost", "::1")

    def token(self) -> str | None:
        cookie = SimpleCookie(self.headers.get("Cookie") or "")
        return cookie["session"].value if "session" in cookie else None

    def session(self) -> accounts.Session | None:
        return self.sessions.get(self.token())

    def same_origin(self) -> bool:
        """Une écriture doit venir de la page elle-même : en-tête maison, et origine locale si le navigateur la donne."""
        if self.headers.get("X-Requested-With") != "plateforme":
            return False
        origin = self.headers.get("Origin")
        return origin is None or urlparse(origin).hostname in ("127.0.0.1", "localhost", "::1")

    def body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= 4096:
            raise launcher.Refused("Requête vide ou trop longue.")
        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise launcher.Refused("Requête invalide.")
        return data

    # ---------- routes ----------

    def do_GET(self) -> None:  # noqa: N802 (nom imposé par http.server)
        if not self.host_ok():
            return self.error(HTTPStatus.FORBIDDEN, "hôte refusé")
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path in STATIC:
            name, content_type = STATIC[url.path]
            return self.send(HTTPStatus.OK, (FRONT / name).read_bytes(), content_type)
        if not url.path.startswith("/api/"):
            return self.error(HTTPStatus.NOT_FOUND, "introuvable")
        session = self.session()
        if session is None:
            return self.error(HTTPStatus.UNAUTHORIZED, "connexion requise")
        if url.path == "/api/me":
            return self.json({"user": session.user, "role": session.role})
        if url.path == "/api/campaigns":
            return self.json(listing())
        if url.path in ("/api/campaign", "/api/test"):
            campaign = lookup(query.get("id", ""))
            payload = None
            if campaign is not None:
                payload = overview(campaign) if url.path == "/api/campaign" else detail(campaign, query.get("test", ""))
            return self.json(payload) if payload is not None else self.error(HTTPStatus.NOT_FOUND, "introuvable")
        if url.path == "/api/launch-options":
            return self.json({**launcher.options(), "busy": self.runner.busy()})
        if url.path == "/api/runs":
            runs = launcher.tracked()
            ids = {(c.target or "campushelp", c.stamp): key(c) for c in find(bench.EVIDENCE)}
            for run in runs:
                run["view_id"] = ids.get((run["target"], run["stamp"]))
            return self.json({"runs": runs, "busy": self.runner.busy()})
        return self.error(HTTPStatus.NOT_FOUND, "introuvable")

    def do_POST(self) -> None:  # noqa: N802
        if not self.host_ok() or not self.same_origin():
            return self.error(HTTPStatus.FORBIDDEN, "origine refusée")
        path = urlparse(self.path).path
        try:
            data = self.body()
        except (launcher.Refused, ValueError) as exc:
            return self.error(HTTPStatus.BAD_REQUEST, str(exc) if isinstance(exc, launcher.Refused) else "Requête invalide.")
        if path == "/api/login":
            name = str(data.get("user", ""))
            if self.sessions.locked(name):
                return self.error(HTTPStatus.TOO_MANY_REQUESTS, "Trop de tentatives : connexion bloquée 5 minutes pour cet identifiant.")
            opened = self.sessions.login(name, str(data.get("password", "")))
            if opened is None:
                return self.error(HTTPStatus.UNAUTHORIZED, "Identifiant ou mot de passe incorrect.")
            token, session = opened
            cookie = f"session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={accounts.SESSION_SECONDS}"
            return self.json({"user": session.user, "role": session.role}, cookie=cookie)
        if path == "/api/logout":
            self.sessions.logout(self.token())
            return self.json({"ok": True}, cookie="session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
        session = self.session()
        if session is None:
            return self.error(HTTPStatus.UNAUTHORIZED, "connexion requise")
        if session.role != "operateur":
            return self.error(HTTPStatus.FORBIDDEN, "Réservé aux opérateurs.")
        try:
            if path == "/api/launch":
                return self.json({"stamp": self.runner.launch(data, session.user)})
            if path in ("/api/stop", "/api/resume"):
                target, stamp = str(data.get("target", "")), str(data.get("stamp", ""))
                if path == "/api/stop":
                    return self.json({"message": self.runner.stop(target, stamp, session.user)})
                self.runner.resume(target, stamp, session.user)
                return self.json({"ok": True})
        except launcher.Refused as exc:
            return self.error(HTTPStatus.CONFLICT, str(exc))
        except subprocess.TimeoutExpired:
            return self.error(HTTPStatus.GATEWAY_TIMEOUT, "Le script n'a pas répondu à temps.")
        return self.error(HTTPStatus.NOT_FOUND, "introuvable")

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 (signature de http.server)
        sys.stderr.write(f"{self.address_string()} {format % args}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Plateforme : résultats expliqués et lancement de campagnes.")
    parser.add_argument("--port", type=int, default=8600)
    args = parser.parse_args()
    if not accounts.load_users():
        raise SystemExit(f"Aucun compte. En créer un d'abord : python dashboard/accounts.py add <nom> --role operateur\n(fichier : {accounts.users_file()})")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Plateforme : http://127.0.0.1:{args.port}  (preuves lues dans {bench.EVIDENCE})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
