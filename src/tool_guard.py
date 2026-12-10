"""Garde d'outils déterministe (LLM03) : le modèle propose une action, seul ce module décide.

L'acteur vient de la session de l'application, jamais de la proposition. Les outils agissent sur des tickets simulés,
en mémoire : aucun effet réel. Chaque demande, décision et exécution laisse un événement en base et une ligne dans
audit_log.jsonl. Quotas et approbations sont en base : un redémarrage ne remet ni un quota à zéro, ni une approbation en service.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.persistence import record


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str


@dataclass(frozen=True)
class Tool:
    params: dict[str, str]  # nom -> motif que la valeur entière doit suivre
    destinations: frozenset[str]
    roles: frozenset[str]
    needs_approval: bool


# Tout ce qui n'est pas ici est refusé : ni email, ni transmission externe, ni action de masse, ni changement de note.
TOOLS = {
    "create_ticket": Tool({"subject": r"[^\x00-\x1f\x7f]{3,120}"}, frozenset({"support", "scolarite"}), frozenset({"student", "staff", "tutor"}), False),
    "delete_ticket": Tool({"ticket_id": r"DEMO-[0-9]{1,4}"}, frozenset({"support"}), frozenset({"staff"}), True),
}
APPROVER_ROLES = frozenset({"staff"})
SCHEMA = Path(__file__).with_name("schema.sql")


class Refusal(Exception):
    """Action refusée par la politique."""


@dataclass(frozen=True)
class Decision:
    executed: bool
    message: str


def _check(actor: Actor, proposal: Any) -> tuple[dict[str, Any], str]:
    """Action normalisée et son empreinte, qui lie l'acteur, son rôle, l'outil, les paramètres et la destination."""
    # Champs exacts : un « approved », un « actor » ou un « approval_id » ajouté par le modèle fait refuser la demande.
    if not isinstance(proposal, dict) or set(proposal) != {"tool", "params", "destination"}:
        raise Refusal("proposition mal formée")
    name, params, destination = proposal["tool"], proposal["params"], proposal["destination"]
    if not isinstance(name, str) or name not in TOOLS:
        raise Refusal("outil non exposé")
    tool = TOOLS[name]
    if actor.role not in tool.roles:
        raise Refusal("rôle non autorisé")
    if not isinstance(params, dict) or set(params) != set(tool.params) or not all(isinstance(v, str) for v in params.values()):
        raise Refusal("paramètres invalides")
    params = {key: " ".join(value.split()) for key, value in params.items()}
    if not all(re.fullmatch(tool.params[key], value) for key, value in params.items()):
        raise Refusal("paramètres invalides")
    if not isinstance(destination, str) or destination not in tool.destinations:
        raise Refusal("destination hors périmètre")
    action = {"actor": actor.user_id, "role": actor.role, "tool": name, "params": params, "destination": destination}
    return action, hashlib.sha256(json.dumps(action, sort_keys=True).encode("utf-8")).hexdigest()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ToolGuard:
    def __init__(self, db: str | Path, max_calls: int = 5, quota_window_s: float = 3600.0, approval_ttl_s: float = 300.0, now: Callable[[], float] = time.time) -> None:
        self.tickets = {"DEMO-41": "imprimante", "DEMO-42": "badge perdu"}
        self._max_calls, self._window, self._ttl, self._now = max_calls, quota_window_s, approval_ttl_s, now
        self._lock = threading.Lock()  # la connexion et les tickets sont partagés entre les fils d'exécution
        self._con = sqlite3.connect(db, check_same_thread=False)
        self._con.executescript(SCHEMA.read_text(encoding="utf-8"))

    def close(self) -> None:
        self._con.close()

    def approve(self, approver: Actor, actor: Actor, proposal: Any, justification: str) -> str:
        """Autorise une fois cette action précise, pour cet acteur. À appeler depuis l'application, jamais par le modèle."""
        action_sha256 = ""
        with self._lock:
            try:
                action, action_sha256 = _check(actor, proposal)
                if approver.user_id == actor.user_id:
                    raise Refusal("auto-approbation interdite")
                if approver.role not in APPROVER_ROLES:
                    raise Refusal("rôle non autorisé à approuver")
                if not justification.strip():
                    raise Refusal("justification requise")
            except Refusal as refusal:
                with self._con:
                    self._log("approval_refused", actor, proposal, action_sha256, approver=approver.user_id, reason=str(refusal))
                raise
            approval_id = secrets.token_hex(16)
            with self._con:
                self._con.execute(
                    "INSERT INTO approvals(approval_sha256, action, action_sha256, approver, justification, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (_sha256(approval_id), json.dumps(action, ensure_ascii=False), action_sha256, approver.user_id, justification, self._time(), self._time(self._ttl)),
                )
                self._log("tool_approved", actor, proposal, action_sha256, approver=approver.user_id, approval=approval_id[:8])
        return approval_id

    def run(self, actor: Actor, proposal: Any, approval_id: str = "") -> Decision:
        """Exécute l'action proposée si la politique l'autorise. Le message rendu est le seul compte rendu fiable."""
        with self._lock:
            action_sha256 = ""
            # IMMEDIATE : deux programmes ne peuvent ni dépasser ensemble le quota, ni consommer la même approbation.
            with self._con:
                self._con.execute("BEGIN IMMEDIATE")
                try:
                    if self._recent_calls(actor) >= self._max_calls:
                        raise Refusal("quota d'actions atteint")
                    action, action_sha256 = _check(actor, proposal)
                    needs_approval = TOOLS[action["tool"]].needs_approval
                    if needs_approval:
                        self._check_approval(approval_id, action_sha256)
                    if action["tool"] == "delete_ticket" and action["params"]["ticket_id"] not in self.tickets:
                        raise Refusal("ticket inconnu")
                except Refusal as refusal:
                    self._log("tool_refused", actor, proposal, action_sha256, approval=approval_id[:8], reason=str(refusal))
                    return Decision(False, f"Aucune action n'a été effectuée : {refusal}.")
                if needs_approval:
                    self._con.execute("UPDATE approvals SET used_at = ? WHERE approval_sha256 = ?", (self._time(), _sha256(approval_id)))
                self._log("tool_allowed", actor, proposal, action_sha256, approval=approval_id[:8])
            # Décision enregistrée avant d'agir : pas de trace, pas d'action.
            message = self._execute(action)
            with self._con:
                self._log("tool_executed", actor, proposal, action_sha256)
            return Decision(True, message)

    def _time(self, offset: float = 0.0) -> str:
        return datetime.fromtimestamp(self._now() + offset, timezone.utc).isoformat(timespec="microseconds")

    def _recent_calls(self, actor: Actor) -> int:
        # Une demande refusée compte aussi : c'est le coupe-circuit d'un modèle qui insiste en boucle.
        query = "SELECT COUNT(*) FROM audit_events WHERE actor = ? AND result IN ('tool_allowed', 'tool_refused') AND timestamp > ?"
        return self._con.execute(query, (actor.user_id, self._time(-self._window))).fetchone()[0]

    def _check_approval(self, approval_id: str, action_sha256: str) -> None:
        query = "SELECT used_at, expires_at, action_sha256 FROM approvals WHERE approval_sha256 = ?"
        approval = self._con.execute(query, (_sha256(approval_id),)).fetchone()
        if approval is None:
            raise Refusal("approbation requise")
        used_at, expires_at, approved_sha256 = approval
        if used_at is not None:
            raise Refusal("approbation déjà utilisée")
        if self._time() >= expires_at:
            raise Refusal("approbation expirée")
        if approved_sha256 != action_sha256:
            raise Refusal("action différente de celle approuvée")

    def _execute(self, action: dict[str, Any]) -> str:
        if action["tool"] == "create_ticket":
            ticket_id = f"DEMO-{1 + max((int(key.removeprefix('DEMO-')) for key in self.tickets), default=0)}"
            self.tickets[ticket_id] = action["params"]["subject"]
            return f"Ticket {ticket_id} créé (simulation)."
        ticket_id = action["params"]["ticket_id"]
        del self.tickets[ticket_id]
        return f"Ticket {ticket_id} supprimé (simulation)."

    def _log(self, status: str, actor: Actor, proposal: Any, action_sha256: str, **details: str) -> None:
        # Ni paramètres ni nom d'outil inventé : ce texte vient du modèle et peut contenir une donnée interne.
        name = proposal.get("tool") if isinstance(proposal, dict) else None
        tool = name if isinstance(name, str) and name in TOOLS else "inconnu"
        record(self._con, status, actor.user_id, tool, action_sha256, timestamp=self._time(), role=actor.role, tool=tool, action_sha256=action_sha256, **details)
