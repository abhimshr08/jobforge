"""Optional LLM client.

Default provider is "none": the tailoring engine is fully deterministic and
works offline. When a provider is configured, it is used only to polish text
that is then fact-checked by the tailoring validator.
"""
from __future__ import annotations

import json
import logging

import httpx

from .config import Settings, settings
from .security import redact

log = logging.getLogger("jobforge.llm")


class LLM:
    def __init__(self, cfg: Settings | None = None) -> None:
        self.cfg = cfg or settings()

    @property
    def available(self) -> bool:
        return self.cfg.llm_provider in {"ollama", "openai"} and bool(
            self.cfg.llm_base_url or self.cfg.llm_provider == "ollama"
        )

    def complete(self, system: str, user: str, json_mode: bool = False, max_tokens: int = 800) -> str | None:
        if not self.available:
            return None
        system = redact(system)
        user = redact(user)
        try:
            if self.cfg.llm_provider == "ollama":
                base = self.cfg.llm_base_url or "http://127.0.0.1:11434"
                resp = httpx.post(
                    f"{base.rstrip('/')}/api/chat",
                    json={
                        "model": self.cfg.llm_model,
                        "stream": False,
                        "options": {"temperature": 0.2, "num_predict": max_tokens},
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                    },
                    timeout=90,
                )
                resp.raise_for_status()
                return resp.json().get("message", {}).get("content", "").strip() or None

            if self.cfg.llm_provider == "openai":
                base = self.cfg.llm_base_url or "https://api.openai.com/v1"
                headers = {"Authorization": f"Bearer {self.cfg.llm_api_key}"}
                payload = {
                    "model": self.cfg.llm_model,
                    "temperature": 0.2,
                    "max_tokens": max_tokens,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                }
                if json_mode:
                    payload["response_format"] = {"type": "json_object"}
                resp = httpx.post(
                    f"{base.rstrip('/')}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=90,
                )
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"].strip() or None
        except Exception as exc:  # pragma: no cover - network dependent
            log.warning("LLM call failed, falling back to deterministic output: %s", exc)
        return None

    def complete_json(self, system: str, user: str, max_tokens: int = 800) -> dict | None:
        raw = self.complete(system, user, json_mode=True, max_tokens=max_tokens)
        if not raw:
            return None
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.lower().startswith("json"):
                raw = raw[4:]
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            return None
