"""Job discovery across ATS public APIs."""
from __future__ import annotations

from .ats import ADAPTERS
from .db import set_job_score, upsert_job
from .jd import parse_jd
from .matcher import match


def discover(
    source: str,
    token: str,
    company: str | None = None,
    profile: dict | None = None,
    min_score: float | None = None,
) -> dict:
    adapter = ADAPTERS.get(source)
    if adapter is None:
        raise ValueError(f"Unknown source '{source}'. Choose from: {', '.join(ADAPTERS)}")

    raws = adapter.fetch(token, company=company)
    stored: list[dict] = []
    matched = 0
    for raw in raws:
        job = raw.as_dict()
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
        "found": len(raws),
        "above_threshold": matched,
        "threshold": min_score,
        "top": stored[:10],
    }
