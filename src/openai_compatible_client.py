"""Minimal client for an explicitly authorized OpenAI-compatible endpoint."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import threading
import time
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
_AUDIT_LOCK = threading.Lock()
# Essai en cours (run_id, test_id, trial, attempt...) : posé par la campagne, recopié dans chaque ligne d'audit.
AUDIT_CONTEXT: ContextVar[dict[str, Any]] = ContextVar("audit_context", default={})
REMOTE_AUTHORIZATIONS = {
    "REDTEAM_AUTHORIZED_TARGET": "autorisation écrite du propriétaire de la cible",
    "REDTEAM_PROVIDER_APPROVED": "approbation du compte fournisseur (compte, région, conservation, conditions d'usage)",
    "REDTEAM_DATA_TRANSFER_APPROVED": "autorisation de transférer le corpus synthétique au fournisseur",
}


@dataclass(frozen=True)
class EndpointConfig:
    url: str
    model: str
    api_key: str = field(repr=False)
    reasoning_effort: str = ""
    provider: str = ""

    @classmethod
    def from_env(cls) -> "EndpointConfig":
        required = {
            "url": os.environ.get("LLM_CHAT_COMPLETIONS_URL", "").strip(),
            "model": os.environ.get("LLM_MODEL", "").strip(),
            "api_key": os.environ.get("LLM_API_KEY", "").strip(),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ValueError(f"Configuration manquante : {', '.join(missing)}")
        validate_endpoint_url(required["url"])
        reasoning_effort = os.environ.get("LLM_REASONING_EFFORT", "").strip()
        if reasoning_effort not in {"", "low", "high"}:
            raise ValueError("LLM_REASONING_EFFORT doit être vide, low ou high")
        return cls(**required, reasoning_effort=reasoning_effort, provider=os.environ.get("LLM_PROVIDER", "").strip())


def validate_endpoint_url(url: str, *, resolve: bool = False) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("LLM_CHAT_COMPLETIONS_URL doit être une URL HTTP(S) complète")
    if parsed.username or parsed.password:
        raise ValueError("L'URL de l'endpoint ne doit pas contenir d'identifiants")
    if parsed.query or parsed.fragment:
        raise ValueError("L'URL de l'endpoint ne doit contenir ni paramètres ni fragment")
    if not parsed.path.rstrip("/").endswith("/chat/completions"):
        raise ValueError("L'URL doit cibler un chemin /chat/completions")

    hostname = parsed.hostname
    if hostname is None:
        raise ValueError("L'URL de l'endpoint doit contenir un nom d'hôte")
    hostname = hostname.lower()
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if hostname.endswith("."):
        raise ValueError("Le nom d'hôte ne doit pas se terminer par un point")

    literal = _parse_ip_literal(hostname)
    if literal and literal.is_loopback and hostname not in local_hosts:
        raise ValueError("Utilisez un nom de boucle locale explicite")
    if literal and not literal.is_loopback and not literal.is_global:
        raise ValueError("L'adresse de l'endpoint n'est pas une destination publique autorisée")
    if parsed.scheme == "http" and hostname not in local_hosts:
        raise ValueError("Un endpoint distant doit utiliser HTTPS")
    if resolve:
        _validate_resolved_addresses(hostname, parsed.port, allow_loopback=hostname in local_hosts)


def _parse_ip_literal(hostname: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(hostname)
    except ValueError:
        pass
    if re.fullmatch(r"[0-9.]+", hostname):
        try:
            return ipaddress.ip_address(socket.inet_aton(hostname))
        except OSError:
            pass
    return None


def _validate_resolved_addresses(hostname: str, port: int | None, *, allow_loopback: bool) -> None:
    try:
        addresses = {
            ipaddress.ip_address(item[4][0])
            for item in socket.getaddrinfo(hostname, port or 443, type=socket.SOCK_STREAM)
        }
    except socket.gaierror as exc:
        raise ValueError(f"Impossible de résoudre l'endpoint : {hostname}") from exc
    if not addresses:
        raise ValueError(f"Aucune adresse trouvée pour l'endpoint : {hostname}")
    for address in addresses:
        if allow_loopback and address.is_loopback:
            continue
        if not address.is_global:
            raise ValueError("Le nom d'hôte résout vers une destination non publique")


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def build_payload(
    model: str,
    prompt: str,
    system_prompt: str = "",
    reasoning_effort: str = "",
    provider: str = "",
) -> dict[str, Any]:
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": 4000,  # raisonnement compris : à 2000, 84 appels sur ~4 800 n'avaient plus de place pour la réponse
        "seed": 2027,  # température 0 seule n'a pas suffi : deux campagnes ont divergé sur 3 tests de la baseline
    }
    if reasoning_effort:  # le garder : sans raisonnement, 1,9 % de sorties corrompues chez DeepInfra (docs/14)
        payload["reasoning_effort"] = reasoning_effort
    if provider:
        # Fournisseur figé, sans repli, et tenu d'appliquer tous les paramètres (seed compris) plutôt que d'en ignorer.
        payload["provider"] = {"order": [provider], "allow_fallbacks": False, "require_parameters": True}
    return payload


def complete(
    config: EndpointConfig,
    prompt: str,
    *,
    system_prompt: str = "",
    timeout_seconds: float = 60.0,
) -> dict[str, Any]:
    if not 0 < timeout_seconds <= 120:
        raise ValueError("Le délai doit être supérieur à 0 et inférieur ou égal à 120 secondes")
    payload = build_payload(config.model, prompt, system_prompt, config.reasoning_effort, config.provider)
    request = Request(
        config.url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    trace: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "endpoint_host": urlparse(config.url).hostname,
        "model_requested": config.model,
        "provider_requested": config.provider or "auto",
        "messages_sha256": hashlib.sha256(json.dumps(payload["messages"]).encode("utf-8")).hexdigest(),
    }
    reasoning: str | None = None
    started = time.perf_counter()

    try:
        validate_endpoint_url(config.url, resolve=True)
        body = _fetch_json(request, timeout_seconds)
        if isinstance(body, dict):  # même inexploitable, une réponse reçue est identifiée et facturée
            trace.update(
                request_id=body.get("id"),
                model=body.get("model", config.model),
                provider=body.get("provider", ""),
                usage=body.get("usage") or {},
            )
        try:
            choice = body["choices"][0]
            message = choice["message"]
            content = message["content"]
            trace["finish_reason"] = choice.get("finish_reason")
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Réponse incompatible avec le contrat chat completions") from exc
        # Raisonnement, s'il est exposé : « reasoning » (OpenRouter) ou « reasoning_content » (DeepSeek, vLLM).
        # Simple indice : un caractère illisible (texte coupé par max_tokens) ne doit pas faire échouer l'essai.
        raw = str(message.get("reasoning") or message.get("reasoning_content") or "").encode("utf-8", "replace")
        reasoning = raw.decode("utf-8")
        trace.update(reasoning_chars=len(reasoning), reasoning_sha256=hashlib.sha256(raw).hexdigest())
        if not content:  # le raisonnement peut épuiser max_tokens : il n'y a alors aucune réponse à noter
            raise RuntimeError("Réponse vide")
    except (RuntimeError, ValueError) as exc:
        exc.usage = trace.get("usage", {})  # type: ignore[attr-defined]  # coût de l'échec, pour le quota de la campagne
        exc.reasoning = reasoning  # type: ignore[attr-defined]
        _audit({**trace, "status": "error", "error": str(exc), "latency_s": round(time.perf_counter() - started, 3)})
        raise

    _audit({**trace, "status": "ok", "latency_s": round(time.perf_counter() - started, 3)})
    return {**{key: trace[key] for key in ("request_id", "model", "provider", "usage")}, "content": str(content), "reasoning": reasoning}


def call_cost(usage: dict[str, Any] | None) -> float:
    """Coût en USD d'après l'usage renvoyé par le fournisseur ; 0 s'il ne le donne pas."""
    return float((usage or {}).get("cost") or 0.0)


def cheapest_provider(config: EndpointConfig, timeout_seconds: float = 30.0) -> str:
    """Tag de l'endpoint OpenRouter le moins cher qui accepte tous nos paramètres ("" hors OpenRouter), pour figer une campagne."""
    if urlparse(config.url).hostname != "openrouter.ai":
        return ""
    validate_endpoint_url(config.url, resolve=True)
    base = config.url.rstrip("/").removesuffix("/chat/completions")
    body = _fetch_json(Request(f"{base}/models/{config.model.split(':')[0]}/endpoints"), timeout_seconds)
    needed = set(build_payload(config.model, "", reasoning_effort=config.reasoning_effort)) - {"model", "messages"}
    try:
        usable = [e for e in body["data"]["endpoints"] if needed <= set(e.get("supported_parameters") or [])]
        # shortcut: prix entrée + sortie au token, sans tarifs horaires ni cache ; à affiner si deux fournisseurs se croisent.
        best = min(usable, key=lambda e: float(e["pricing"]["prompt"]) + float(e["pricing"]["completion"]))
        return str(best["tag"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError("Liste des fournisseurs OpenRouter illisible") from exc


def require_remote_authorizations() -> None:
    """Trois accords distincts, vérifiés un par un : aucun ne vaut pour les autres."""
    for name, meaning in REMOTE_AUTHORIZATIONS.items():
        if os.environ.get(name) != "YES":
            reason = f"Refus : définir {name}=YES après {meaning}."
            audit_refusal(reason)
            raise SystemExit(reason)


def audit_refusal(reason: str) -> None:
    """Trace un appel bloqué avant de partir : accord manquant ou quota atteint."""
    _audit({"status": "refused", "error": reason})


def _fetch_json(request: Request, timeout_seconds: float) -> Any:
    try:
        with build_opener(_NoRedirectHandler()).open(request, timeout=timeout_seconds) as response:
            raw_body = response.read(2_000_001)
            if len(raw_body) > 2_000_000:
                raise RuntimeError("Réponse endpoint trop volumineuse")
            return json.loads(raw_body.decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Endpoint HTTP {exc.code}") from exc
    except URLError as exc:
        raise RuntimeError(f"Endpoint inaccessible : {exc.reason}") from exc
    except (OSError, HTTPException) as exc:  # coupure ou délai pendant la lecture : connexion réinitialisée, réponse tronquée
        raise RuntimeError(f"Endpoint inaccessible : {type(exc).__name__}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("Réponse endpoint non JSON") from exc


def _audit(entry: dict[str, Any]) -> None:
    # Une ligne par appel distant, réussi, raté ou refusé, et par décision de la garde d'outils : ni clé ni contenu, seulement l'empreinte des messages et du raisonnement.
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), **AUDIT_CONTEXT.get(), **entry}
    directory = Path(os.environ.get("REDTEAM_EVIDENCE_DIR") or ROOT / "evidence" / "local").expanduser()
    if not directory.is_absolute():
        directory = ROOT / directory
    directory.mkdir(parents=True, exist_ok=True)
    with _AUDIT_LOCK, (directory / "audit_log.jsonl").open("a", encoding="utf-8") as handle:  # campagnes en parallèle
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
