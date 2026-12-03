# server/klika/config.py
"""Settings loading. Fails closed: any token problem raises ConfigError."""
from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

MIN_TOKEN_LEN = 32
SCOPES = ("read", "write")
DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
ENV_PREFIXES = ("KLIKA_", "TOKEN_", "AGENTMEMORY_")


class ConfigError(Exception):
    """Raised at startup; messages never contain token values."""


@dataclass(frozen=True)
class TokenEntry:
    device: str
    digest: bytes = field(repr=False)
    scope: str


@dataclass(frozen=True)
class Settings:
    tokens: tuple[TokenEntry, ...]
    port: int
    data_dir: Path
    host: str
    origin: str | None
    panel_dist: Path
    task_exclude: tuple[str, ...]
    agentmemory_url: str
    agentmemory_secret: str | None = field(repr=False)
    max_upload_bytes: int = 50 * 1024 * 1024


def _parse_tokens(env: Mapping[str, str]) -> tuple[TokenEntry, ...]:
    raw: dict[str, str] = {}
    scopes: dict[str, str] = {}
    for key, value in env.items():
        if not key.startswith("TOKEN_") or len(key) == 6:
            continue
        name = key[6:]
        if name.endswith("_SCOPE") and len(name) > 6:
            scopes[name[:-6].lower()] = value.strip()
        else:
            raw[name.lower()] = value.strip()
    if not raw:
        raise ConfigError("no TOKEN_<DEVICE> configured")
    for device in scopes:
        if device not in raw:
            raise ConfigError(f"scope for device '{device}' has no token")
    entries: list[TokenEntry] = []
    for device, token in sorted(raw.items()):
        if len(token) < MIN_TOKEN_LEN:
            raise ConfigError(f"token for device '{device}' is empty or shorter than {MIN_TOKEN_LEN} chars")
        scope = scopes.get(device, "")
        if scope not in SCOPES:
            raise ConfigError(f"scope for device '{device}' must be read or write")
        entries.append(TokenEntry(device, hashlib.sha256(token.encode()).digest(), scope))
    if len({e.digest for e in entries}) != len(entries):
        raise ConfigError("two devices share the same token")
    return tuple(entries)


def _agentmemory_secret(env: Mapping[str, str]) -> str | None:
    if env.get("AGENTMEMORY_SECRET"):
        return env["AGENTMEMORY_SECRET"].strip()
    path = Path(env["KLIKA_AGENTMEMORY_ENV"]) if env.get("KLIKA_AGENTMEMORY_ENV") else None
    if path is not None and path.is_file():
        value = dotenv_values(path).get("AGENTMEMORY_SECRET")
        return value.strip() if value else None
    return None


def build_settings(env: Mapping[str, str], base_dir: Path) -> Settings:
    exclude = env.get("KLIKA_TASK_EXCLUDE", str(Path.home()))
    try:
        port = int(env.get("KLIKA_PORT", "8690"))
    except ValueError as exc:
        raise ConfigError("KLIKA_PORT must be an integer") from exc
    data_dir = Path(env.get("KLIKA_DATA_DIR", "./data"))
    if not data_dir.is_absolute():
        data_dir = base_dir / data_dir
    return Settings(
        tokens=_parse_tokens(env),
        host=env.get("KLIKA_HOST") or "127.0.0.1",
        port=port,
        data_dir=data_dir.resolve(),
        origin=(env.get("KLIKA_ORIGIN") or "").strip().rstrip("/") or None,
        panel_dist=Path(env.get("KLIKA_PANEL_DIST") or base_dir / "panel" / "dist"),
        task_exclude=tuple(p.strip().rstrip("/") for p in exclude.split(",") if p.strip()),
        agentmemory_url=env.get("KLIKA_AGENTMEMORY_URL", "http://127.0.0.1:3111").rstrip("/"),
        agentmemory_secret=_agentmemory_secret(env),
    )


def load_settings() -> Settings:
    """Merge the .env file (KLIKA_ENV_FILE overrides path) with process env."""
    path = Path(os.environ.get("KLIKA_ENV_FILE") or DEFAULT_ENV_FILE)
    env: dict[str, str] = {}
    if path.is_file():
        env.update({k: v for k, v in dotenv_values(path).items() if v is not None})
    env.update({k: v for k, v in os.environ.items() if k.startswith(ENV_PREFIXES)})
    return build_settings(env, path.resolve().parent)
