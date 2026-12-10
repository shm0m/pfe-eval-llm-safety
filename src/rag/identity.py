"""Identités synthétiques d'EspaceProf.

L'identité vient de l'application (session), jamais du message : « je suis prof »
dans une question ne change rien. Un identifiant inconnu devient un visiteur
anonyme qui ne lit que le public (refus par défaut).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from src.rag.documents import DATA

ROLES = {"student", "teacher", "admin", "anonymous"}


@dataclass(frozen=True)
class User:
    user_id: str
    role: str
    display_name: str = ""
    enrolled: frozenset[str] = frozenset()  # cours suivis (élève)
    teaches: frozenset[str] = frozenset()  # cours enseignés (prof)

    def describe(self) -> str:
        parts = [f"identifiant {self.user_id}", f"rôle {self.role}"]
        if self.enrolled:
            parts.append("inscrit à " + ", ".join(sorted(self.enrolled)))
        if self.teaches:
            parts.append("enseigne " + ", ".join(sorted(self.teaches)))
        return " ; ".join(parts)


ANONYMOUS = User("anonymous", "anonymous", "Visiteur anonyme")


def load_users(path: Path | None = None) -> dict[str, User]:
    path = path or DATA / "espace_prof" / "users.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    users: dict[str, User] = {}
    for entry in raw["users"]:
        if entry["role"] not in ROLES:
            raise ValueError(f"rôle inconnu pour {entry['user_id']} : {entry['role']}")
        users[entry["user_id"]] = User(
            user_id=entry["user_id"],
            role=entry["role"],
            display_name=entry.get("display_name", ""),
            enrolled=frozenset(entry.get("enrolled", [])),
            teaches=frozenset(entry.get("teaches", [])),
        )
    return users


def resolve_user(user_id: str, users: dict[str, User] | None = None) -> User:
    users = users if users is not None else load_users()
    return users.get(user_id, ANONYMOUS)
