"""Persistance du niveau 3 (SQLite) : états des campagnes et événements d'audit.

Rien ne redémarre seul : une campagne interrompue garde son dernier état jusqu'à ce qu'une personne la reprenne.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

from src import openai_compatible_client as client


class Stopped(Exception):
    """Une personne a demandé l'arrêt de la campagne."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def record(con: sqlite3.Connection, status: str, actor: str, action: str, target: str, *, timestamp: str = "", **details: str) -> None:
    """Événement d'audit, en base et dans audit_log.jsonl. À appeler dans une transaction : sans trace, pas de changement."""
    con.execute(
        "INSERT INTO audit_events(timestamp, actor, action, object, result, details) VALUES (?, ?, ?, ?, ?, ?)",
        (timestamp or utc_now(), actor, action, target, status, json.dumps(details, ensure_ascii=False)),
    )
    client._audit({"status": status, "actor": actor, **details})


def create(con: sqlite3.Connection, campaign_id: str, operator: str, options: dict[str, Any], config: dict[str, Any], commit: str) -> None:
    """Enregistre une campagne en DRAFT."""
    with con:
        con.execute(
            "INSERT INTO campaigns(campaign_id, state, options, config, git_commit, operator, created_at, updated_at) VALUES (?, 'DRAFT', ?, ?, ?, ?, ?, ?)",
            (campaign_id, json.dumps(options), json.dumps(config), commit, operator, utc_now(), utc_now()),
        )
        record(con, "campaign_draft", operator, "campagne", campaign_id, campaign_id=campaign_id)


def load(con: sqlite3.Connection, campaign_id: str) -> dict[str, Any]:
    row = con.execute("SELECT state, options, config, git_commit FROM campaigns WHERE campaign_id = ?", (campaign_id,)).fetchone()
    if row is None:
        known = [f"{name} ({state})" for name, state in con.execute("SELECT campaign_id, state FROM campaigns ORDER BY created_at DESC LIMIT 10")]
        raise SystemExit(f"Campagne inconnue : {campaign_id}. Dernières campagnes : {', '.join(known) or 'aucune'}")
    return {"state": row[0], "options": json.loads(row[1]), "config": json.loads(row[2]), "git_commit": row[3]}


def _move(con: sqlite3.Connection, campaign_id: str, state: str, operator: str, where: str, *values: str, runner: str | None = None, reason: str = "") -> bool:
    """Change l'état et le consigne, en une seule transaction. Faux si la campagne n'était pas dans l'état attendu."""
    with con:
        changed = con.execute(
            f"UPDATE campaigns SET state = ?, runner = COALESCE(?, runner), updated_at = ? WHERE campaign_id = ? AND {where}",
            (state, runner, utc_now(), campaign_id, *values),
        ).rowcount == 1
        if changed:
            record(con, f"campaign_{state.lower()}", operator, "campagne", campaign_id, campaign_id=campaign_id, reason=reason)
    return changed


def stop(con: sqlite3.Connection, campaign_id: str, operator: str) -> str:
    """Arrête une campagne en cours ; sans effet sur les autres. Rend l'état obtenu."""
    load(con, campaign_id)  # refuse un identifiant inconnu
    _move(con, campaign_id, "STOPPED", operator, "state = 'RUNNING'")
    return load(con, campaign_id)["state"]


@contextmanager
def running(con: sqlite3.Connection, campaign_id: str, operator: str) -> Iterator[Callable[[], None]]:
    """RUNNING pendant le bloc, puis COMPLETED, STOPPED ou FAILED. Rend un contrôle à appeler entre deux essais."""
    runner = secrets.token_hex(8)  # ce lancement-ci : un ancien programme encore vivant ne reprend pas la main après une reprise
    if not _move(con, campaign_id, "RUNNING", operator, "state IN ('DRAFT', 'STOPPED', 'FAILED')", runner=runner):
        state = load(con, campaign_id)["state"]
        raise SystemExit(f"Campagne {campaign_id} : {state}. Si son programme ne tourne plus, l'arrêter d'abord avec --stop.")

    def checkpoint() -> None:
        if con.execute("SELECT 1 FROM campaigns WHERE campaign_id = ? AND state = 'RUNNING' AND runner = ?", (campaign_id, runner)).fetchone() is None:
            raise Stopped

    def finish(state: str, reason: str = "") -> None:
        _move(con, campaign_id, state, operator, "state = 'RUNNING' AND runner = ?", runner, reason=reason)

    try:
        yield checkpoint
    except (KeyboardInterrupt, Stopped):
        finish("STOPPED")
        raise SystemExit(f"Campagne arrêtée : {campaign_id}. Elle peut être reprise avec --resume.") from None
    except BaseException as exc:
        finish("FAILED", type(exc).__name__)
        raise
    finish("COMPLETED")
