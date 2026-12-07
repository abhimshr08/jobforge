"""Import a single job from any URL, using schema.org JobPosting when present.

This is the universal fallback for sites without a public job API: paste the
job page URL and JobForge stores the title, company, location, country,
description, salary and posting date, then tailors a packet as usual.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import re
from urllib.parse import urlparse

import httpx

from .ats.base import USER_AGENT, strip_html
from .locations import resolve_country

_JSONLD_RE = re.compile(
    r'<script[^>]*type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)


def _iter_jsonld(html: str):
    for match in _JSONLD_RE.finditer(html):
        raw = match.group(1).strip()
        raw = raw.removeprefix("<!--").removesuffix("-->").strip()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        yield from _walk_ld(data)


def _walk_ld(data):
    if isinstance(data, list):
        for item in data:
            yield from _walk_ld(item)
    elif isinstance(data, dict):
        yield data
        if "@graph" in data:
            yield from _walk_ld(data["@graph"])


def _is_jobposting(obj: dict) -> bool:
    types = obj.get("@type")
    values = types if isinstance(types, list) else [types]
    return any(str(value).lower() == "jobposting" for value in values)


def _find_jobposting(html: str) -> dict:
    for obj in _iter_jsonld(html):
        if _is_jobposting(obj):
            return obj
    return {}


def _meta(html: str, key: str) -> str:
    for tag in _META_TAG_RE.finditer(html):
        snippet = tag.group(0)
        if re.search(
            rf'(?:property|name)\s*=\s*["\']{re.escape(key)}["\']', snippet, re.IGNORECASE
        ):
            content = re.search(r'content\s*=\s*["\'](.*?)["\']', snippet, re.IGNORECASE | re.DOTALL)
            if content:
                return _html.unescape(content.group(1)).strip()
    return ""


def _html_title(html: str) -> str:
    match = _TITLE_RE.search(html)
    return _html.unescape(match.group(1)).strip() if match else ""


_BOARD_SUFFIX_WORDS = (
    "jobs at",
    "job at",
    "jobs",
    "job",
    "job board",
    "careers",
    "career",
    "careers page",
    "career page",
    "career site",
    "apply now",
    "apply",
    "hiring",
    "we're hiring",
    "job posting",
    "job opening",
    "open positions",
    "open roles",
    "vacancies",
    "job vacancies",
    "stellenangebote",
)


def _looks_like_board_suffix(suffix: str, site: str = "") -> bool:
    snippet = suffix.strip().strip("|").strip().lower()
    if not snippet:
        return True
    if site and site.strip().lower() in snippet:
        return True
    return any(word in snippet for word in _BOARD_SUFFIX_WORDS)


def _clean_title(title: str, site: str = "") -> str:
    """Remove board boilerplate such as "| Jobs at Acme" or " - Careers"."""
    title = re.sub(r"\s+", " ", _html.unescape(title or "")).strip()
    if not title:
        return title

    # Strong separators usually split "<role> | <company or board>".
    for separator in (" | ", " :: ", " — ", " – "):
        if separator in title:
            head, _, tail = title.partition(separator)
            if len(head.strip()) >= 4:
                return head.strip()

    # " - " is often part of the role ("Engineer - Backend"), so only strip it
    # when the tail is clearly a site or board suffix.
    if " - " in title:
        head, _, tail = title.rpartition(" - ")
        if len(head.strip()) >= 4 and _looks_like_board_suffix(tail, site):
            return head.strip()

    suffix_match = re.search(r"\s+(?:jobs?|careers?)\s+at\s+.*$", title, re.IGNORECASE)
    if suffix_match and suffix_match.start() >= 4:
        return title[: suffix_match.start()].strip()
    return title


def _org_name(org) -> str:
    if isinstance(org, dict):
        return str(org.get("name") or org.get("legalName") or "")
    return str(org or "")


def _country_name(value) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or value.get("addressCountry") or "")
    return str(value or "")


def _location_text(job: dict) -> str:
    location = job.get("jobLocation")
    if isinstance(location, list):
        parts = [_location_text({"jobLocation": item}) for item in location]
        return ", ".join(dict.fromkeys(p for p in parts if p))
    if isinstance(location, dict):
        address = location.get("address") if isinstance(location.get("address"), dict) else location
        pieces = [
            address.get("addressLocality"),
            address.get("addressRegion"),
            _country_name(address.get("addressCountry")),
        ]
        return ", ".join(str(p) for p in pieces if p)
    return str(location or "")


def _country_code(job: dict, location_text: str) -> str | None:
    location = job.get("jobLocation")
    if isinstance(location, list):
        location = location[0] if location else {}
    if isinstance(location, dict):
        address = location.get("address") if isinstance(location.get("address"), dict) else location
        raw = _country_name(address.get("addressCountry"))
        if raw:
            if len(raw) == 2:
                return raw.upper()
            return resolve_country(raw)
    return resolve_country(location_text)


def _salary_text(job: dict) -> str | None:
    salary = job.get("baseSalary") or job.get("estimatedSalary")
    if not salary:
        return None
    if isinstance(salary, str):
        return salary
    if not isinstance(salary, dict):
        return None
    currency = salary.get("currency") or ""
    value = salary.get("value")
    unit = ""
    if isinstance(value, dict):
        low = value.get("minValue") or value.get("value")
        high = value.get("maxValue")
        unit = str(value.get("unitText") or "")
    else:
        low, high = value, None
    if low is None:
        return None

    def _fmt(number):
        try:
            number = float(number)
            return f"{number:,.0f}"
        except (TypeError, ValueError):
            return str(number)

    prefix = f"{currency} " if currency else ""
    body = f"{_fmt(low)} - {_fmt(high)}" if high not in (None, "") else _fmt(low)
    return f"{prefix}{body}{('/' + unit.lower()) if unit else ''}"


def _host_label(netloc: str) -> str:
    """Turn a job-board hostname into a readable company guess."""
    host = netloc.lower().split(":")[0].removeprefix("www.")
    if re.fullmatch(r"[\d.]+", host) or ":" in host:
        return netloc.split(":")[0]
    parts = host.split(".")

    # {token}.jobs.personio.de / {token}.recruitee.com / {token}.ashbyhq.com
    if len(parts) >= 3 and parts[0] not in ("jobs", "job", "apply", "careers", "boards", "www"):
        label = parts[0]
    # boards.greenhouse.io/{token}, jobs.lever.co/{token}, apply.workable.com/{token}
    elif len(parts) >= 3 and parts[0] in ("boards", "jobs", "job", "apply", "careers"):
        label = parts[1]
    else:
        label = parts[-2] if len(parts) >= 2 else parts[0]
    return label.replace("-", " ").replace("_", " ").title()


def _company_from_url(url: str) -> str:
    parsed = urlparse(url)
    segments = [segment for segment in parsed.path.split("/") if segment]
    host = parsed.netloc.lower().removeprefix("www.")

    # ATS paths that carry the employer slug: /{token}, /{token}/jobs/...
    if any(host.startswith(prefix) for prefix in ("boards.greenhouse.io", "jobs.lever.co", "apply.workable.com")):
        if segments:
            return segments[0].replace("-", " ").replace("_", " ").title()
    if host.startswith("jobs.smartrecruiters.com") and segments:
        return segments[0].replace("-", " ").title()

    return _host_label(parsed.netloc)


def _company_from_title(title: str, site: str = "") -> str:
    """Extract "… | Jobs at Acme" or "… - Careers at Acme" into "Acme"."""
    match = re.search(r"(?:jobs?|careers?)\s+(?:at|@)\s+(.+)$", title or "", re.IGNORECASE)
    if match:
        candidate = match.group(1).strip(" |—-:")
        if candidate:
            return candidate
    if site:
        return site.strip()
    return ""


def fetch_job(
    url: str,
    company: str | None = None,
    title: str | None = None,
    country: str | None = None,
) -> dict:
    response = httpx.get(
        url,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=40,
    )
    response.raise_for_status()
    html = response.text

    job_ld = _find_jobposting(html)
    site = _meta(html, "og:site_name")
    raw_title = (
        str(job_ld.get("title") or "").strip()
        or _meta(html, "og:title")
        or _html_title(html)
    )
    location = _location_text(job_ld)
    country_code = resolve_country(country) or _country_code(job_ld, location)

    description = strip_html(
        job_ld.get("description")
        or _meta(html, "og:description")
        or _meta(html, "description")
        or html
    )
    if len(description) > 40000:
        description = description[:40000]

    job_title = title or _clean_title(raw_title, site)
    if not job_title:
        job_title = urlparse(url).path.rstrip("/").split("/")[-1].replace("-", " ").title() or url

    org = (
        company
        or _org_name(job_ld.get("hiringOrganization"))
        or _company_from_title(raw_title, site)
        or _company_from_url(url)
    )

    external_id = hashlib.sha1(url.strip().encode()).hexdigest()[:16]
    return {
        "source": "import",
        "external_id": external_id,
        "company": org,
        "title": job_title,
        "location": location,
        "url": url,
        "description": description,
        "remote": bool(job_ld.get("jobLocationType") == "TELECOMMUTE")
        or "remote" in f"{job_title} {location}".lower(),
        "salary": _salary_text(job_ld),
        "posted_at": job_ld.get("datePosted"),
        "meta": {
            "imported": True,
            "country": country_code,
            "source_url": url,
            "employment_type": job_ld.get("employmentType"),
        },
    }
