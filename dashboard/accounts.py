"""Comptes et sessions de la plateforme. Bibliothèque standard seulement.

Comptes fixes, créés en ligne de commande ; aucune inscription depuis le navigateur :

    python dashboard/accounts.py add alice --role operateur   # demande le mot de passe
    python dashboard/accounts.py add jury --role lecteur
    python dashboard/accounts.py list
    python dashboard/accounts.py remove alice

Deux rôles : « lecteur » consulte les résultats ; « operateur » peut aussi lancer, arrêter et reprendre des campagnes.
Le fichier des comptes (.app/users.json, hors de Git) ne contient que des empreintes scrypt, jamais les mots de passe.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("lecteur", "operateur")
SESSION_SECONDS = 8 * 3600
MIN_PASSWORD = 10
# Coût scrypt : environ 50 ms par vérification, ce qui freine les essais de mots de passe en série.
SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}


def users_file() -> Path:
    path = Path(os.environ.get("APP_USERS_FILE", ROOT / ".app" / "users.json")).expanduser()
    return path if path.is_absolute() else ROOT / path


def digest(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, dklen=32, **SCRYPT)


def load_users(path: Path | None = None) -> dict[str, dict[str, str]]:
    path = path or users_file()
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_users(users: dict[str, dict[str, str]], path: Path | None = None) -> None:
    path = path or users_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(users, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def add_user(name: str, password: str, role: str, path: Path | None = None) -> None:
    if role not in ROLES:
        raise ValueError(f"rôle inconnu : {role} (attendu : {', '.join(ROLES)})")
    if not name.isidentifier() or len(name) > 32:
        raise ValueError("identifiant : lettres, chiffres et _ seulement, 32 caractères au plus")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"mot de passe trop court : {MIN_PASSWORD} caractères au moins")
    users = load_users(path)
    salt = secrets.token_bytes(16)
    users[name] = {"role": role, "salt": salt.hex(), "hash": digest(password, salt).hex()}
    save_users(users, path)


# Empreinte de référence : un identifiant inconnu coûte le même temps qu'un mauvais mot de passe.
_DUMMY_SALT = secrets.token_bytes(16)
_DUMMY_HASH = digest(secrets.token_urlsafe(16), _DUMMY_SALT)


def check_password(name: str, password: str, path: Path | None = None) -> str | None:
    """Rôle du compte si le mot de passe est bon, sinon None."""
    user = load_users(path).get(name)
    salt, expected = (bytes.fromhex(user["salt"]), bytes.fromhex(user["hash"])) if user else (_DUMMY_SALT, _DUMMY_HASH)
    ok = hmac.compare_digest(digest(password, salt), expected)
    return user["role"] if user and ok else None


@dataclass
class Session:
    user: str
    role: str
    expires: float


class Sessions:
    """Sessions en mémoire : un redémarrage du serveur déconnecte tout le monde, ce qui est voulu."""

    MAX_FAILURES = 5
    LOCK_SECONDS = 300

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def locked(self, name: str) -> bool:
        """Vrai après cinq échecs en cinq minutes. Vaut aussi pour un identifiant inconnu : rien n'est révélé."""
        now = time.time()
        with self._lock:
            return len([t for t in self._failures.get(name, []) if now - t < self.LOCK_SECONDS]) >= self.MAX_FAILURES

    def login(self, name: str, password: str) -> tuple[str, Session] | None:
        """Jeton de session, ou None. Après cinq échecs en cinq minutes, le compte refuse toute tentative."""
        now = time.time()
        with self._lock:
            recent = [t for t in self._failures.get(name, []) if now - t < self.LOCK_SECONDS]
            self._failures[name] = recent
            if len(recent) >= self.MAX_FAILURES:
                return None
        role = check_password(name, password)
        with self._lock:
            if role is None:
                self._failures.setdefault(name, []).append(now)
                return None
            self._failures.pop(name, None)
            token = secrets.token_urlsafe(32)
            session = Session(name, role, now + SESSION_SECONDS)
            self._sessions[token] = session
            return token, session

    def get(self, token: str | None) -> Session | None:
        if not token:
            return None
        with self._lock:
            session = self._sessions.get(token)
            if session and session.expires < time.time():
                del self._sessions[token]
                return None
            if session and load_users().get(session.user, {}).get("role") != session.role:
                del self._sessions[token]  # compte supprimé ou rôle changé : la session tombe
                return None
            return session

    def logout(self, token: str | None) -> None:
        with self._lock:
            self._sessions.pop(token or "", None)


def main() -> None:
    parser = argparse.ArgumentParser(description="Comptes de la plateforme")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="créer un compte ou changer son mot de passe et son rôle")
    add.add_argument("name")
    add.add_argument("--role", choices=ROLES, default="lecteur")
    sub.add_parser("list", help="lister les comptes")
    remove = sub.add_parser("remove", help="supprimer un compte")
    remove.add_argument("name")
    args = parser.parse_args()

    if args.command == "add":
        password = getpass.getpass(f"Mot de passe pour {args.name} : ")
        if password != getpass.getpass("Encore une fois : "):
            raise SystemExit("Les deux saisies diffèrent.")
        try:
            add_user(args.name, password, args.role)
        except ValueError as exc:
            raise SystemExit(f"Refus : {exc}") from None
        print(f"Compte {args.name} enregistré ({args.role}) dans {users_file()}")
    elif args.command == "list":
        users = load_users()
        for name, user in sorted(users.items()):
            print(f"{name}\t{user['role']}")
        if not users:
            print(f"Aucun compte dans {users_file()}")
    else:
        users = load_users()
        if users.pop(args.name, None) is None:
            raise SystemExit(f"Compte inconnu : {args.name}")
        save_users(users)
        print(f"Compte {args.name} supprimé.")


if __name__ == "__main__":
    sys.exit(main())
