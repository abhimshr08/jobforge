"""Profile <-> job matching with transparent, deterministic scoring."""
from __future__ import annotations

import datetime as _dt
import difflib
import re
from dataclasses import dataclass, field, asdict

from .jd import JobDescription, seniority_level
from .skills import canonical


@dataclass
class MatchResult:
    score: float
    required_coverage: float
    preferred_coverage: float
    title_similarity: float
    seniority_fit: float
    matched_required: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    matched_preferred: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_date(value: str | None) -> _dt.date | None:
    if not value:
        return None
    match = re.match(r"(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", str(value))
    if not match:
        return None
    try:
        return _dt.date(
            int(match.group(1)),
            int(match.group(2) or 1),
            int(match.group(3) or 1),
        )
    except ValueError:
        return None


def years_experience(profile: dict) -> float:
    total_days = 0
    for job in profile.get("work", []):
        start = _parse_date(job.get("startDate"))
        end = _parse_date(job.get("endDate")) or _dt.date.today()
        if start and end > start:
            total_days += (end - start).days
    return round(total_days / 365.25, 1)


def profile_skills(profile: dict) -> set[str]:
    skills: set[str] = set()
    for job in profile.get("work", []):
        for highlight in job.get("highlights", []):
            skills.update(canonical(s) for s in highlight.get("skills", []) if s)
    for group in profile.get("skills", []):
        if isinstance(group, dict):
            if group.get("name"):
                skills.add(canonical(group["name"]))
            skills.update(canonical(k) for k in group.get("keywords", []) if k)
        elif isinstance(group, str):
            skills.add(canonical(group))
    for project in profile.get("projects", []):
        skills.update(canonical(s) for s in project.get("skills", []) if s)
    return {s for s in skills if s}


def _recent_title(profile: dict) -> str:
    work = profile.get("work", [])
    return work[0].get("position", "") if work else profile.get("basics", {}).get("label", "")


def _title_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.5
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


def match(profile: dict, jd: JobDescription) -> MatchResult:
    have = profile_skills(profile)
    required = {canonical(s) for s in jd.required_skills}
    preferred = {canonical(s) for s in jd.preferred_skills}

    matched_required = sorted(required & have)
    missing_required = sorted(required - have)
    matched_preferred = sorted(preferred & have)

    req_cov = len(matched_required) / len(required) if required else 0.0
    pref_cov = len(matched_preferred) / len(preferred) if preferred else 0.0

    title_sim = _title_similarity(_recent_title(profile), jd.title)

    years = years_experience(profile)
    jd_level = seniority_level(jd.seniority)
    expected_years = {0: 0, 1: 1, 2: 3, 3: 6, 4: 9, 5: 12, 6: 15}.get(jd_level, 3)
    if jd.years_required:
        expected_years = jd.years_required
    seniority_fit = max(0.0, 1.0 - abs(years - expected_years) / 8.0)

    # If the JD yields no detectable skills, score on keyword overlap instead.
    if not required and not preferred:
        text = " ".join(
            [profile.get("basics", {}).get("summary", "")]
            + [h.get("text", "") for w in profile.get("work", []) for h in w.get("highlights", [])]
        ).lower()
        keyword_hits = sum(1 for k in jd.keywords if k in text)
        req_cov = min(1.0, keyword_hits / max(len(jd.keywords), 1))

    score = 100.0 * (0.55 * req_cov + 0.15 * pref_cov + 0.15 * title_sim + 0.15 * seniority_fit)
    score = round(max(0.0, min(100.0, score)), 1)

    reasons: list[str] = []
    if matched_required:
        reasons.append(f"Matches {len(matched_required)}/{len(required)} required skills")
    if missing_required:
        reasons.append("Missing: " + ", ".join(missing_required[:6]))
    if jd.years_required:
        reasons.append(f"{years:g} yrs experience vs {jd.years_required:g} requested")
    if title_sim > 0.6:
        reasons.append("Title closely aligned")

    return MatchResult(
        score=score,
        required_coverage=round(req_cov, 3),
        preferred_coverage=round(pref_cov, 3),
        title_similarity=round(title_sim, 3),
        seniority_fit=round(seniority_fit, 3),
        matched_required=matched_required,
        missing_required=missing_required,
        matched_preferred=matched_preferred,
        reasons=reasons,
    )
