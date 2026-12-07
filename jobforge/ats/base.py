"""Shared ATS adapter interface and HTTP helpers."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field, asdict

import httpx

USER_AGENT = "JobForge/0.1 (local job-application assistant)"

_BREAK = re.compile(r"(?i)<\s*(br|/p|/li|/div|/h[1-6])\s*/?\s*>")
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\u00a0]+")


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    text = _BREAK.sub("\n", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text)
    text = _WS.sub(" ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def get_json(url: str, timeout: float = 30.0, headers: dict | None = None) -> dict | list:
    request_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    with httpx.Client(timeout=timeout, headers=request_headers, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def get_text(url: str, timeout: float = 30.0, headers: dict | None = None) -> str:
    request_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    with httpx.Client(timeout=timeout, headers=request_headers, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.text


def location_of(value, default: str = "") -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        parts = [
            value.get("name"),
            value.get("city"),
            value.get("region"),
            value.get("country"),
        ]
        seen: list[str] = []
        for part in parts:
            if part and part not in seen:
                seen.append(str(part))
        return ", ".join(seen)
    return default


@dataclass
class RawJob:
    source: str
    external_id: str
    title: str
    company: str
    location: str = ""
    url: str = ""
    description: str = ""
    remote: bool = False
    salary: str | None = None
    posted_at: str | None = None
    meta: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


class ATSAdapter:
    name = "base"
    login_url = ""

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        raise NotImplementedError

    def apply_url(self, job: dict) -> str:
        return job.get("url", "")
