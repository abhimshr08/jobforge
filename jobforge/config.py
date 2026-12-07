"""Configuration and filesystem layout for JobForge.

Everything lives under JOBFORGE_HOME (default ~/.jobforge):
    data/      SQLite database
    packets/   generated resume/cover-letter packets per job
    browser/   isolated persistent Playwright profiles per portal
    secrets/   encrypted portal credentials
    logs/      runtime logs
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

HOME = Path(os.environ.get("JOBFORGE_HOME", Path.home() / ".jobforge")).expanduser()
DATA_DIR = HOME / "data"
PACKETS_DIR = HOME / "packets"
BROWSER_DIR = HOME / "browser"
SECRETS_DIR = HOME / "secrets"
LOGS_DIR = HOME / "logs"
KEY_FILE = HOME / "keys" / "master.key"
DB_PATH = DATA_DIR / "jobforge.db"
SETTINGS_FILE = HOME / "settings.json"
PORTALS_FILE = HOME / "portals.json"
PAUSE_FILE = HOME / "PAUSE"


def ensure_home() -> None:
    for d in (DATA_DIR, PACKETS_DIR, BROWSER_DIR, SECRETS_DIR, LOGS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


DEFAULT_ALLOWED_DOMAINS = [
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workable.com",
    "smartrecruiters.com",
]


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8765
    auto_submit: bool = False
    require_approval: bool = True
    daily_cap: int = 10
    min_match_score: float = 55.0
    allowed_domains: list[str] = field(default_factory=lambda: list(DEFAULT_ALLOWED_DOMAINS))
    llm_provider: str = "none"  # none | ollama | openai
    llm_model: str = "llama3.1"
    llm_base_url: str = ""
    llm_api_key: str = ""
    headless: bool = False


def _from_file() -> dict:
    if not SETTINGS_FILE.exists():
        return {}
    try:
        data = json.loads(SETTINGS_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def settings() -> Settings:
    """Merge defaults <- settings.json <- environment variables."""
    s = Settings()
    for key, value in _from_file().items():
        if hasattr(s, key) and value is not None:
            setattr(s, key, value)

    s.host = os.environ.get("JOBFORGE_HOST", s.host)
    s.port = int(os.environ.get("JOBFORGE_PORT", s.port))
    s.auto_submit = _bool("JOBFORGE_AUTO_SUBMIT", s.auto_submit)
    s.require_approval = _bool("JOBFORGE_REQUIRE_APPROVAL", s.require_approval)
    s.daily_cap = int(os.environ.get("JOBFORGE_DAILY_CAP", s.daily_cap))
    s.min_match_score = float(os.environ.get("JOBFORGE_MIN_MATCH", s.min_match_score))
    s.llm_provider = os.environ.get("JOBFORGE_LLM_PROVIDER", s.llm_provider)
    s.llm_model = os.environ.get("JOBFORGE_LLM_MODEL", s.llm_model)
    s.llm_base_url = os.environ.get("JOBFORGE_LLM_BASE_URL", s.llm_base_url)
    s.llm_api_key = os.environ.get("JOBFORGE_LLM_API_KEY", s.llm_api_key)
    s.headless = _bool("JOBFORGE_HEADLESS", s.headless)

    domains = os.environ.get("JOBFORGE_ALLOWED_DOMAINS")
    if domains:
        s.allowed_domains = [d.strip().lower() for d in domains.split(",") if d.strip()]
    return s


def save_settings(updates: dict) -> Settings:
    current = _from_file()
    allowed = {f for f in Settings.__dataclass_fields__}
    for key, value in updates.items():
        if key in allowed and key != "llm_api_key":
            current[key] = value
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(current, indent=2))
    try:
        SETTINGS_FILE.chmod(0o600)
    except OSError:
        pass
    return settings()


def public_settings(s: Settings | None = None) -> dict:
    """Settings safe to render in the dashboard (no secrets)."""
    s = s or settings()
    return {
        "host": s.host,
        "port": s.port,
        "auto_submit": s.auto_submit,
        "require_approval": s.require_approval,
        "daily_cap": s.daily_cap,
        "min_match_score": s.min_match_score,
        "allowed_domains": s.allowed_domains,
        "llm_provider": s.llm_provider,
        "llm_model": s.llm_model,
        "llm_configured": bool(s.llm_api_key or s.llm_provider == "ollama"),
        "headless": s.headless,
    }
