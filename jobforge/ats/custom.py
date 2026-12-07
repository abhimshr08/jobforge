"""Config-driven adapter for arbitrary JSON or RSS/Atom job feeds.

Add a portal by editing ~/.jobforge/portals.json (or `python -m jobforge portal add`):

    {
      "acme": {
        "kind": "json",
        "url": "https://acme.example/api/jobs",
        "company": "Acme",
        "list_key": "jobs",
        "country": "DE",
        "fields": {
          "id": "id",
          "title": "title",
          "url": "url",
          "location": "location.name",
          "description": "content"
        }
      }
    }

Then: `python -m jobforge discover custom acme`
"""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlparse

from ..config import PORTALS_FILE, ensure_home
from .base import ATSAdapter, RawJob, get_json, get_text, strip_html

DEFAULT_FIELDS: dict[str, list[str]] = {
    "id": ["id", "uuid", "guid", "slug", "shortcode"],
    "title": ["title", "name", "position"],
    "url": ["url", "link", "absolute_url", "applyUrl", "careers_url", "hostedUrl"],
    "location": ["location", "city", "office", "workplace"],
    "description": ["description", "descriptionPlain", "content", "descriptionHtml", "summary"],
    "posted_at": ["posted_at", "published_at", "date", "created_at", "createdAt", "updated_at"],
    "salary": ["salary", "salary_range", "compensation"],
    "country": ["country_code", "country", "countryCode"],
}


def load_portals() -> dict:
    if not PORTALS_FILE.exists():
        return {}
    try:
        data = json.loads(PORTALS_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_portals(portals: dict) -> None:
    ensure_home()
    PORTALS_FILE.write_text(json.dumps(portals, indent=2))
    try:
        PORTALS_FILE.chmod(0o600)
    except OSError:
        pass


def add_portal(name: str, config: dict) -> dict:
    portals = load_portals()
    portals[name] = config
    save_portals(portals)
    return config


def remove_portal(name: str) -> bool:
    portals = load_portals()
    if name not in portals:
        return False
    del portals[name]
    save_portals(portals)
    return True


def _dig(value, path: str | None):
    if not path:
        return None
    current = value
    for part in str(path).split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return None
    return current


def _pick(item: dict, config: dict, field: str):
    spec = (config.get("fields") or {}).get(field)
    if spec:
        return _dig(item, spec)
    for candidate in DEFAULT_FIELDS.get(field, []):
        value = _dig(item, candidate)
        if value not in (None, "", []):
            return value
    return None


def _as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return json.dumps(value)
    if isinstance(value, list):
        return ", ".join(_as_text(v) for v in value if v)
    return str(value)


def _list_items(data, config: dict) -> list:
    list_key = config.get("list_key")
    if list_key:
        found = _dig(data, list_key)
        if isinstance(found, list):
            return found
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("jobs", "offers", "items", "results", "data", "positions"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def _xml_items(text: str) -> list[dict]:
    root = ET.fromstring(text)
    items = root.findall(".//item")
    if items:
        records = []
        for item in items:
            records.append(
                {
                    "title": item.findtext("title"),
                    "link": item.findtext("link"),
                    "description": item.findtext("description") or item.findtext("summary"),
                    "date": item.findtext("pubDate"),
                }
            )
        return records

    atom = "{http://www.w3.org/2005/Atom}entry"
    records = []
    for entry in root.findall(f".//{atom}"):
        link = entry.find(f"{atom}link")
        records.append(
            {
                "title": entry.findtext(f"{atom}title"),
                "link": link.get("href") if link is not None else None,
                "description": entry.findtext(f"{atom}summary") or entry.findtext(f"{atom}content"),
                "date": entry.findtext(f"{atom}updated") or entry.findtext(f"{atom}published"),
            }
        )
    return records


class CustomAdapter(ATSAdapter):
    def __init__(self, name: str, config: dict):
        self.name = name
        self.config = config

    def fetch(self, token: str | None = None, company: str | None = None) -> list[RawJob]:
        cfg = self.config
        url = cfg["url"]
        headers = cfg.get("headers") or {}
        kind = (cfg.get("kind") or "json").lower()

        if kind in {"rss", "atom", "xml"}:
            items = _xml_items(get_text(url, headers=headers))
        else:
            items = _list_items(get_json(url, headers=headers), cfg)

        base = f"{urlparse(url).scheme}://{urlparse(url).netloc}/"
        jobs: list[RawJob] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            raw_url = _as_text(_pick(item, cfg, "url"))
            if raw_url and not raw_url.startswith(("http://", "https://")):
                raw_url = urljoin(base, raw_url)
            title = strip_html(_as_text(_pick(item, cfg, "title")))
            location = _as_text(_pick(item, cfg, "location"))
            external_id = _as_text(_pick(item, cfg, "id")) or hashlib.sha1(
                f"{title}|{location}|{raw_url}".encode()
            ).hexdigest()[:12]
            country = _as_text(_pick(item, cfg, "country")) or cfg.get("country")
            jobs.append(
                RawJob(
                    source=self.name,
                    external_id=external_id,
                    title=title,
                    company=company or cfg.get("company") or token or self.name.title(),
                    location=location,
                    url=raw_url,
                    description=strip_html(_as_text(_pick(item, cfg, "description"))),
                    remote="remote" in f"{location} {title}".lower(),
                    salary=_as_text(_pick(item, cfg, "salary")) or None,
                    posted_at=_as_text(_pick(item, cfg, "posted_at")) or None,
                    meta={"board": self.name, "custom": True, "country": country or None},
                )
            )
        return jobs


def custom_adapter(name: str) -> CustomAdapter | None:
    config = load_portals().get(name)
    if not config or not config.get("url"):
        return None
    return CustomAdapter(name, config)
