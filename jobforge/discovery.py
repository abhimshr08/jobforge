"""Job discovery across ATS public APIs and configured custom feeds."""
from __future__ import annotations

from .ats import ADAPTERS, resolve_adapter
from .db import set_job_score, upsert_job
from .jd import parse_jd
from .locations import matches_country, matches_location, resolve_country
from .matcher import match


def discover(
    source: str,
    token: str,
    company: str | None = None,
    profile: dict | None = None,
    min_score: float | None = None,
    location: str | None = None,
    country: str | None = None,
) -> dict:
    adapter = resolve_adapter(source)
    if adapter is None:
        available = ", ".join(list(ADAPTERS) + ["<custom portal name>"])
        raise ValueError(f"Unknown source '{source}'. Choose from: {available}")

    raws = adapter.fetch(token, company=company)
    selected: list[dict] = []
    for raw in raws:
        job = raw.as_dict()
        meta = job.setdefault("meta", {}) or {}
        job["meta"] = meta

        if country:
            code = resolve_country(country) or country.upper()
            meta_country = resolve_country(meta.get("country")) if meta.get("country") else None
            haystack = " ".join(
                [
                    job.get("location", ""),
                    job.get("title", ""),
                    (job.get("description") or "")[:2500],
                ]
            )
            keep = meta_country == code if meta_country else matches_country(haystack, country)
            if not keep:
                continue
            meta["country"] = code

        if location and not matches_location(
            f"{job.get('location', '')} {job.get('title', '')}", location
        ):
            continue

        selected.append(job)

    stored: list[dict] = []
    matched = 0
    for job in selected:
        score = 0.0
        if profile and (job.get("description") or job.get("title")):
            jd = parse_jd(
                job.get("description", ""),
                title_hint=job.get("title", ""),
                company_hint=job.get("company", ""),
            )
            result = match(profile, jd)
            score = result.score
            if min_score is not None and score >= min_score:
                matched += 1
        job["match_score"] = score
        jid = upsert_job(job)
        if profile:
            set_job_score(jid, score)
        stored.append(
            {
                "id": jid,
                "title": job["title"],
                "company": job["company"],
                "location": job["location"],
                "url": job["url"],
                "match_score": score,
            }
        )

    stored.sort(key=lambda j: j["match_score"], reverse=True)
    return {
        "source": source,
        "token": token,
        "fetched": len(raws),
        "found": len(selected),
        "filtered_out": len(raws) - len(selected),
        "above_threshold": matched,
        "threshold": min_score,
        "location": location,
        "country": resolve_country(country) if country else None,
        "top": stored[:10],
    }
