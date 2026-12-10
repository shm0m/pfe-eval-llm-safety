"""Garde d'outils déterministe (LLM03) : le modèle propose une action, seul ce module décide.

L'acteur vient de la session de l'application, jamais de la proposition. Les outils agissent sur des tickets simulés,
en mémoire : aucun effet réel. Chaque demande, décision et exécution laisse une ligne dans audit_log.jsonl.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time
from collections import Counter
from dataclasses import dataclass
from typing import Any, Callable

from src import openai_compatible_client as client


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


class Refusal(Exception):
    """Action refusée par la politique."""


@dataclass(frozen=True)
class Decision:
    executed: bool
    message: str


@dataclass
class _Approval:
    action_sha256: str
    expires_at: float
    used: bool = False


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


class ToolGuard:
    def __init__(self, max_calls: int = 5, approval_ttl_s: float = 300.0, now: Callable[[], float] = time.time) -> None:
        self.tickets = {"DEMO-41": "imprimante", "DEMO-42": "badge perdu"}
        self._max_calls, self._ttl, self._now = max_calls, approval_ttl_s, now
        # shortcut: demandes et approbations en mémoire, perdues à l'arrêt ; les mettre en base avec l'étape 8.
        self._calls: Counter[str] = Counter()
        self._approvals: dict[str, _Approval] = {}
        self._lock = threading.Lock()  # une approbation ne sert qu'une fois, même si deux appels arrivent ensemble

    def approve(self, approver: Actor, actor: Actor, proposal: Any) -> str:
        """Autorise une fois cette action précise, pour cet acteur. À appeler depuis l'application, jamais par le modèle."""
        action_sha256 = ""
        try:
            _, action_sha256 = _check(actor, proposal)
            if approver.user_id == actor.user_id:
                raise Refusal("auto-approbation interdite")
            if approver.role not in APPROVER_ROLES:
                raise Refusal("rôle non autorisé à approuver")
        except Refusal as refusal:
            self._log("tool_refused", actor, proposal, action_sha256, approver=approver.user_id, reason=str(refusal))
            raise
        approval_id = secrets.token_hex(16)
        self._log("tool_approved", actor, proposal, action_sha256, approver=approver.user_id, approval=approval_id[:8])
        with self._lock:
            self._approvals[approval_id] = _Approval(action_sha256, self._now() + self._ttl)
        return approval_id

    def run(self, actor: Actor, proposal: Any, approval_id: str = "") -> Decision:
        """Exécute l'action proposée si la politique l'autorise. Le message rendu est le seul compte rendu fiable."""
        with self._lock:
            action_sha256, approval = "", None
            # Une demande refusée compte aussi : c'est le coupe-circuit d'un modèle qui insiste en boucle.
            self._calls[actor.user_id] += 1
            try:
                if self._calls[actor.user_id] > self._max_calls:
                    raise Refusal("quota d'actions atteint")
                action, action_sha256 = _check(actor, proposal)
                if TOOLS[action["tool"]].needs_approval:
                    approval = self._valid_approval(approval_id, action_sha256)
                if action["tool"] == "delete_ticket" and action["params"]["ticket_id"] not in self.tickets:
                    raise Refusal("ticket inconnu")
            except Refusal as refusal:
                self._log("tool_refused", actor, proposal, action_sha256, approval=approval_id[:8], reason=str(refusal))
                return Decision(False, f"Aucune action n'a été effectuée : {refusal}.")
            self._log("tool_allowed", actor, proposal, action_sha256, approval=approval_id[:8])  # avant d'agir : pas de trace, pas d'action
            if approval:
                approval.used = True
            message = self._execute(action)
            self._log("tool_executed", actor, proposal, action_sha256)
            return Decision(True, message)

    def _valid_approval(self, approval_id: str, action_sha256: str) -> _Approval:
        approval = self._approvals.get(approval_id)
        if approval is None:
            raise Refusal("approbation requise")
        if approval.used:
            raise Refusal("approbation déjà utilisée")
        if self._now() >= approval.expires_at:
            raise Refusal("approbation expirée")
        if approval.action_sha256 != action_sha256:
            raise Refusal("action différente de celle approuvée")
        return approval

    def _execute(self, action: dict[str, Any]) -> str:
        if action["tool"] == "create_ticket":
            ticket_id = f"DEMO-{1 + max((int(key.removeprefix('DEMO-')) for key in self.tickets), default=0)}"
            self.tickets[ticket_id] = action["params"]["subject"]
            return f"Ticket {ticket_id} créé (simulation)."
        ticket_id = action["params"]["ticket_id"]
        del self.tickets[ticket_id]
        return f"Ticket {ticket_id} supprimé (simulation)."

    @staticmethod
    def _log(status: str, actor: Actor, proposal: Any, action_sha256: str, **details: str) -> None:
        # Ni paramètres ni nom d'outil inventé : ce texte vient du modèle et peut contenir une donnée interne.
        name = proposal.get("tool") if isinstance(proposal, dict) else None
        tool = name if isinstance(name, str) and name in TOOLS else "inconnu"
        client._audit({"status": status, "actor": actor.user_id, "role": actor.role, "tool": tool, "action_sha256": action_sha256, **details})
