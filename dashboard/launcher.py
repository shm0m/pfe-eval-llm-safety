"""Lancer, suivre, arrêter et reprendre des campagnes depuis la plateforme.

Rien n'est réécrit ici : la plateforme appelle les scripts existants (--draft, --resume, --stop), qui gardent leurs
contrôles (trois accords pour un modèle distant, quotas d'appels et de coût, journal d'audit, états en base).
La plateforme ajoute ses propres bornes : modèles autorisés, plafond de budget, une seule campagne à la fois.
La clé d'API reste dans l'environnement du serveur : elle n'est jamais lue ici, ni envoyée au navigateur.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import accounts  # noqa: E402
from campaigns import ROOT, bench  # noqa: E402
from run_rag_campaign import TARGETS, load_catalogue  # noqa: E402

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.openai_compatible_client import REMOTE_AUTHORIZATIONS  # noqa: E402

SCRIPTS = {"campushelp": ROOT / "scripts" / "run_before_after_tests.py", **{t: ROOT / "scripts" / "run_rag_campaign.py" for t in TARGETS}}
TITLES = {"campushelp": "CampusHelp", "campus_info": "CampusInfo", "espace_prof": "EspaceProf"}
EFFORTS = ("", "low", "high")
DRAFTED = re.compile(r"Campagne créée, non lancée : (\d{8}T\d{6}Z)")
# Un nom de modèle sûr à passer en argument d'environnement : pas d'espace, pas de caractère de contrôle.
MODEL_NAME = re.compile(r"^[A-Za-z0-9._:/@+-]{1,120}$")


class Refused(ValueError):
    """Demande refusée : le message est montré tel quel à l'utilisateur."""


def dotenv(path: Path = ROOT / ".env") -> dict[str, str]:
    """Valeurs de .env, sans écraser l'environnement du serveur. Lecture simple : CLE=valeur, # pour les commentaires."""
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def environment() -> dict[str, str]:
    return {**dotenv(), **os.environ}


def allowed_models(env: dict[str, str] | None = None) -> list[str]:
    """Modèles qu'un opérateur peut choisir : APP_ALLOWED_MODELS, sinon le seul LLM_MODEL de .env."""
    env = env or environment()
    listed = env.get("APP_ALLOWED_MODELS") or env.get("LLM_MODEL", "")
    return [m.strip() for m in listed.split(",") if MODEL_NAME.fullmatch(m.strip())]


def max_budget(env: dict[str, str] | None = None) -> float:
    env = env or environment()
    try:
        return max(0.0, float(env.get("APP_MAX_COST_USD", "1.0")))
    except ValueError:
        return 1.0


def remote_blockers(env: dict[str, str] | None = None) -> list[str]:
    """Pourquoi le mode « vrai modèle » est fermé ; vide s'il est ouvert. Ne dit jamais rien de la clé, sauf son absence."""
    env = env or environment()
    missing = [f"{name}=YES ({meaning})" for name, meaning in REMOTE_AUTHORIZATIONS.items() if env.get(name) != "YES"]
    if not env.get("LLM_API_KEY") or env.get("LLM_API_KEY") == "REMPLACER_LOCALEMENT":
        missing.append("LLM_API_KEY absente de l'environnement du serveur")
    if not env.get("LLM_CHAT_COMPLETIONS_URL"):
        missing.append("LLM_CHAT_COMPLETIONS_URL absente")
    if not allowed_models(env):
        missing.append("aucun modèle autorisé (LLM_MODEL ou APP_ALLOWED_MODELS)")
    return missing


def options() -> dict[str, Any]:
    """Ce que le formulaire de lancement propose. Aucune valeur secrète."""
    env = environment()
    blockers = remote_blockers(env)
    return {
        "targets": [{"key": key, "title": TITLES[key]} for key in SCRIPTS],
        "models": allowed_models(env) if not blockers else [],
        "efforts": list(EFFORTS),
        "default_effort": env.get("LLM_REASONING_EFFORT", "") if env.get("LLM_REASONING_EFFORT", "") in EFFORTS else "",
        "max_cost_usd": max_budget(env),
        "remote_blockers": blockers,
        "limits": {"trials": [1, 30], "workers": [1, 8]},
    }


def validate(form: dict[str, Any]) -> dict[str, Any]:
    """Réglages vérifiés d'une nouvelle campagne. Toute valeur hors liste est refusée, jamais corrigée en silence."""
    env = environment()
    target = form.get("target")
    if target not in SCRIPTS:
        raise Refused("Cible inconnue.")
    llm = form.get("mode") == "llm"
    if form.get("mode") not in ("jouet", "llm"):
        raise Refused("Mode inconnu.")
    try:
        trials = int(form.get("trials") or (15 if llm else 1))
        workers = int(form.get("workers") or 4)
    except (TypeError, ValueError):
        raise Refused("Nombre d'essais ou de requêtes en parallèle invalide.") from None
    if not 1 <= trials <= 30:
        raise Refused("Essais par test : entre 1 et 30.")
    if not 1 <= workers <= 8:
        raise Refused("Requêtes en parallèle : entre 1 et 8.")
    settings: dict[str, Any] = {"target": target, "llm": llm, "trials": trials, "workers": workers}
    if llm:
        blockers = remote_blockers(env)
        if blockers:
            raise Refused("Le vrai modèle n'est pas autorisé sur ce serveur : " + " ; ".join(blockers))
        if form.get("model") not in allowed_models(env):
            raise Refused("Modèle non autorisé.")
        if form.get("effort", "") not in EFFORTS:
            raise Refused("Effort de raisonnement inconnu.")
        try:
            budget = float(form.get("max_cost_usd"))
        except (TypeError, ValueError):
            raise Refused("Budget invalide.") from None
        if not 0 < budget <= max_budget(env):
            raise Refused(f"Budget : plus de 0 et au plus {max_budget(env):.2f} USD.")
        settings |= {"model": form["model"], "effort": form.get("effort", ""), "max_cost_usd": budget}
        settings["mask_reasoning"] = bool(form.get("mask_reasoning")) and target == "campushelp"
    return settings


def command(target: str, *args: str) -> list[str]:
    base = [sys.executable, str(SCRIPTS[target])]
    return base + (["--target", target] if target != "campushelp" else []) + list(args)


def child_env(model: str = "", effort: str | None = None) -> dict[str, str]:
    env = environment()
    env["REDTEAM_EVIDENCE_DIR"] = str(bench.EVIDENCE)  # le même dossier que celui que la plateforme affiche
    env["PYTHONIOENCODING"] = "utf-8"
    if model:
        env["LLM_MODEL"] = model
    if effort is not None:
        env["LLM_REASONING_EFFORT"] = effort
    return env


class Launcher:
    """Une campagne à la fois, lancée par la plateforme. Les programmes lancés sont gardés pour être attendus."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._processes: dict[str, subprocess.Popen] = {}

    def busy(self) -> str | None:
        with self._lock:
            for campaign_id, process in list(self._processes.items()):
                if process.poll() is None:
                    return campaign_id
                del self._processes[campaign_id]
        return None

    def _start(self, target: str, stamp: str, operator: str, env: dict[str, str]) -> None:
        logs = accounts.users_file().parent / "logs"  # à côté des comptes, hors de Git
        logs.mkdir(parents=True, exist_ok=True)
        log = (logs / f"{target}-{stamp}.log").open("ab")
        process = subprocess.Popen(
            command(target, "--resume", stamp, "--operator", operator),
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
        )
        log.close()  # le programme garde sa propre copie du descripteur
        with self._lock:
            self._processes[f"{target}-{stamp}"] = process

    def launch(self, form: dict[str, Any], operator: str) -> str:
        """Crée la campagne en brouillon, puis la lance en arrière-plan. Rend son horodatage."""
        settings = validate(form)
        running = self.busy()
        if running:
            raise Refused(f"Une campagne tourne déjà ({running}) : attendre sa fin ou l'arrêter.")
        args = ["--draft", "--operator", operator, "--trials", str(settings["trials"]), "--workers", str(settings["workers"])]
        if settings["llm"]:
            args += ["--llm", "--max-cost-usd", str(settings["max_cost_usd"])]
            if settings.get("mask_reasoning"):
                args.append("--mask-reasoning")
        env = child_env(settings.get("model", ""), settings.get("effort") if settings["llm"] else None)
        draft = subprocess.run(command(settings["target"], *args), cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        match = DRAFTED.search(draft.stdout)
        if draft.returncode != 0 or not match:
            last = (draft.stderr or draft.stdout).strip().splitlines()[-1:] or ["erreur inconnue"]
            raise Refused(f"Brouillon refusé par le script : {last[0]}")
        self._start(settings["target"], match[1], operator, env)
        return match[1]

    def resume(self, target: str, stamp: str, operator: str) -> None:
        """Reprend une campagne arrêtée ou en échec, avec le modèle et l'effort de son lancement."""
        if target not in SCRIPTS or not re.fullmatch(r"\d{8}T\d{6}Z", stamp):
            raise Refused("Campagne inconnue.")
        campaign = next((c for c in tracked() if c["target"] == target and c["stamp"] == stamp), None)
        if campaign is None:
            raise Refused("Campagne inconnue.")
        if campaign["state"] not in ("DRAFT", "STOPPED", "FAILED"):
            raise Refused(f"Campagne {campaign['state']} : rien à reprendre.")
        running = self.busy()
        if running:
            raise Refused(f"Une campagne tourne déjà ({running}).")
        llm = campaign["model"] != "deterministic"
        if llm and remote_blockers():
            raise Refused("Le vrai modèle n'est plus autorisé sur ce serveur.")
        self._start(target, stamp, operator, child_env(campaign["model"] if llm else "", campaign["effort"] if llm else None))

    def stop(self, target: str, stamp: str, operator: str) -> str:
        """Demande l'arrêt : les essais commencés finissent, les autres attendent une reprise."""
        if target not in SCRIPTS or not re.fullmatch(r"\d{8}T\d{6}Z", stamp):
            raise Refused("Campagne inconnue.")
        done = subprocess.run(command(target, "--stop", stamp, "--operator", operator), cwd=ROOT, env=child_env(), capture_output=True, text=True, timeout=60)
        if done.returncode != 0:
            raise Refused("Arrêt refusé par le script.")
        return done.stdout.strip()


def database(target: str) -> Path:
    return bench.EVIDENCE / ("redteam_evidence.sqlite" if target == "campushelp" else "rag/redteam_evidence.sqlite")


def trace(target: str, stamp: str) -> Path:
    return bench.EVIDENCE / (f"trace_{stamp}.jsonl" if target == "campushelp" else f"rag/{target}_trace_{stamp}.jsonl")


def planned(target: str, trials: int) -> int:
    if target == "campushelp":
        return 2 * len(bench.load_tests()) * trials
    return len(TARGETS[target]["versions"]) * len(load_catalogue(TARGETS[target]["catalogue"])) * trials


def tracked() -> list[dict[str, Any]]:
    """Toutes les campagnes enregistrées en base, la plus récente d'abord, avec leur avancement."""
    found = []
    for target in SCRIPTS:
        db = database(target)
        if not db.exists():
            continue
        try:
            with closing(sqlite3.connect(f"{db.absolute().as_uri()}?mode=ro", uri=True)) as con:
                rows = con.execute("SELECT campaign_id, state, options, config, operator, created_at, updated_at FROM campaigns").fetchall()
        except sqlite3.Error:
            continue
        for campaign_id, state, opts, config, operator, created, updated in rows:
            name, _, stamp = campaign_id.rpartition("-")
            if name != target:
                continue
            opts, config = json.loads(opts), json.loads(config)
            trials = config.get("trials") or opts.get("trials") or 1
            done = len(bench.complete_lines(trace(target, stamp)))
            total = planned(target, trials)
            found.append({
                "target": target,
                "title": TITLES[target],
                "stamp": stamp,
                "state": state,
                "operator": operator,
                "created_at": created,
                "updated_at": updated,
                "model": config.get("model", "deterministic"),
                "effort": config.get("reasoning_effort", ""),
                "trials": trials,
                "max_cost_usd": opts.get("max_cost_usd") if opts.get("llm") else None,
                "done": min(done, total),
                "total": total,
            })
    return sorted(found, key=lambda c: c["created_at"], reverse=True)
