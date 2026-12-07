"""Fact-locked resume tailoring and cover-letter generation.

Design rule: the engine may select, reorder, and rephrase only content that
exists in the profile's fact ledger. Every generated bullet keeps its source
fact id, and `validate` fails if the output references unknown facts/skills.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field, asdict

from .jd import JobDescription, parse_jd
from .llm import LLM
from .matcher import MatchResult, match, profile_skills, years_experience
from .skills import canonical, find_skills, skill_set

MAX_BULLETS_PER_ROLE = 3
MAX_ROLES = 5
MAX_PROJECTS = 3


@dataclass
class TailorResult:
    job_id: str
    resume: dict
    cover_letter: str
    jd: dict
    match: dict
    keywords: dict
    fact_ids: list[str]
    issues: list[str] = field(default_factory=list)
    match_score: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def _terms(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9+#.\-]{3,}", (text or "").lower())}


def _human_join(items: list[str], limit: int = 4) -> str:
    items = [i for i in items if i][:limit]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def _first_sentence(text: str, max_len: int = 240) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return ""
    parts = re.split(r"(?<=[.!?])\s+", text)
    sentence = parts[0] if parts else text
    if len(sentence) > max_len:
        sentence = sentence[: max_len - 3].rstrip(" ,;:") + "..."
    return sentence


def _lower_first(text: str) -> str:
    if not text:
        return text
    # Keep acronyms / proper nouns mostly intact: only lowercase a leading verb-ish word.
    first, _, rest = text.partition(" ")
    if first.isupper() or any(c.isupper() for c in first[1:]):
        return text
    return first[0].lower() + first[1:] + (" " + rest if rest else "")


def _fact_score(text: str, jd_terms: set[str], jd_skills: set[str]) -> float:
    tokens = _terms(text)
    overlap = len(tokens & jd_terms) / max(len(jd_terms), 1)
    hits = len(skill_set(text) & jd_skills)
    return overlap + 0.4 * hits


def _select_highlights(work: dict, jd_terms: set[str], jd_skills: set[str]) -> list[dict]:
    highlights = work.get("highlights", []) or []
    if not highlights:
        return []
    scored = []
    for idx, h in enumerate(highlights):
        if isinstance(h, str):
            h = {"id": f"{work.get('id', 'w')}_h{idx}", "text": h, "skills": []}
        text = h.get("text", "")
        scored.append((_fact_score(text, jd_terms, jd_skills), idx, h))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = {idx for _, idx, _ in scored[:MAX_BULLETS_PER_ROLE]}
    # Restore original (achievement) order for readability.
    return [h for idx, h in enumerate(highlights) if idx in chosen]


def _build_summary(profile: dict, jd: JobDescription, matched: list[str],
                   selected_facts: list[str], llm: LLM | None) -> str:
    basics = profile.get("basics", {})
    label = basics.get("label") or (profile.get("work") or [{}])[0].get("position", "")
    years = years_experience(profile)
    have = profile_skills(profile)
    skills = [s for s in matched if s in have][:6] or sorted(have)[:6]

    if label:
        lead = f"{label} with {years:g}+ years of experience" if years else label
    else:
        lead = f"Professional with {years:g}+ years of experience" if years else "Professional"
    sentence = f"{lead}." if not lead.endswith(".") else lead
    if skills:
        sentence += f" Core strengths include {_human_join(skills)}."
    if selected_facts:
        sentence += f" Recent impact: {_first_sentence(selected_facts[0], 200)}"
        if not sentence.endswith("."):
            sentence += "."

    if llm and llm.available and skills:
        prompt = (
            "Rewrite the resume summary in at most 3 sentences, first person implied, "
            "professional and specific. Use ONLY these skills and facts; do not invent "
            "employers, metrics, titles, or technologies.\n\n"
            f"Skills: {', '.join(skills)}\n"
            f"Facts:\n" + "\n".join(f"- {f}" for f in selected_facts[:3]) +
            f"\n\nDraft to improve:\n{sentence}"
        )
        candidate = llm.complete(
            "You are an expert resume writer. You never fabricate experience.",
            prompt,
            max_tokens=220,
        )
        if candidate and _summary_is_safe(candidate, have):
            return candidate.strip()
    return sentence


def _summary_is_safe(text: str, have: set[str]) -> bool:
    mentioned = skill_set(text)
    return mentioned.issubset(have) and len(text) <= 900


def build_resume(profile: dict, jd: JobDescription, match_result: MatchResult,
                 llm: LLM | None = None) -> tuple[dict, list[str]]:
    jd_terms = set(jd.keywords) | _terms(jd.raw)
    jd_skills = {canonical(s) for s in jd.required_skills + jd.preferred_skills}
    fact_ids: list[str] = []

    work_out = []
    for work in (profile.get("work") or [])[:MAX_ROLES]:
        chosen = _select_highlights(work, jd_terms, jd_skills)
        highlights = []
        for idx, h in enumerate(chosen):
            if isinstance(h, str):
                h = {"id": f"{work.get('id', 'w')}_h{idx}", "text": h, "skills": []}
            highlights.append(
                {
                    "id": h.get("id", f"{work.get('id', 'w')}_h{idx}"),
                    "text": h.get("text", ""),
                    "skills": list(h.get("skills", [])),
                }
            )
            if h.get("id"):
                fact_ids.append(h["id"])
        entry = copy.deepcopy(work)
        entry["highlights"] = highlights
        work_out.append(entry)

    projects_out = []
    project_scored = []
    for idx, project in enumerate(profile.get("projects") or []):
        text = " ".join(
            [project.get("name", ""), project.get("description", "")]
            + [str(h) for h in project.get("highlights", [])]
        )
        project_scored.append((_fact_score(text, jd_terms, jd_skills), idx, project))
    project_scored.sort(key=lambda item: (-item[0], item[1]))
    for _, idx, project in project_scored[:MAX_PROJECTS]:
        entry = copy.deepcopy(project)
        projects_out.append(entry)
        if project.get("id"):
            fact_ids.append(project["id"])

    have = profile_skills(profile)
    matched_skills = [s for s in match_result.matched_required + match_result.matched_preferred if s in have]
    other_skills = sorted(have - set(matched_skills))
    skills_out = [{"name": s, "matched": True} for s in matched_skills[:10]]
    skills_out += [{"name": s, "matched": False} for s in other_skills[:20]]

    selected_facts = [h["text"] for work in work_out for h in work["highlights"] if h.get("text")]
    summary = _build_summary(profile, jd, matched_skills, selected_facts, llm)

    basics = copy.deepcopy(profile.get("basics", {}))
    basics["summary"] = summary

    resume = {
        "basics": basics,
        "work": work_out,
        "projects": projects_out,
        "education": copy.deepcopy(profile.get("education", [])),
        "skills": skills_out,
        "certifications": copy.deepcopy(profile.get("certifications", [])),
        "meta": {
            "target_title": jd.title,
            "target_company": jd.company,
            "matched_keywords": matched_skills,
            "fact_ids": fact_ids,
            "generator": "jobforge-deterministic",
        },
    }
    return resume, fact_ids


def build_cover_letter(profile: dict, jd: JobDescription, match_result: MatchResult,
                       resume: dict) -> str:
    basics = profile.get("basics", {})
    name = basics.get("name", "")
    label = basics.get("label") or (profile.get("work") or [{}])[0].get("position", "")
    years = years_experience(profile)
    company = jd.company or "your team"
    role = jd.title or "the role"

    have = profile_skills(profile)
    matched = [s for s in match_result.matched_required + match_result.matched_preferred if s in have]
    facts: list[str] = []
    positions: list[str] = []
    for work in resume.get("work", []):
        for h in work.get("highlights", []):
            if h.get("text") and len(facts) < 3:
                facts.append(h["text"])
                positions.append(f"{work.get('position', '')} at {work.get('name', '')}".strip(" at"))
    recent_position = positions[0] if positions else (label or "my recent role")

    paragraphs = ["Dear Hiring Team,"]
    intro = f"I am applying for the {role} position at {company}."
    if label and years:
        intro += f" I am a {label} with {years:g}+ years of experience"
    elif label:
        intro += f" I am a {label}"
    intro += f" and I believe my background aligns closely with what you are looking for."
    paragraphs.append(intro)

    if facts:
        body = f"In my role as {recent_position}, I {_lower_first(_first_sentence(facts[0]))}"
        if not body.endswith("."):
            body += "."
        if len(facts) > 1:
            body += f" Previously, I {_lower_first(_first_sentence(facts[1]))}"
            if not body.endswith("."):
                body += "."
        paragraphs.append(body)

    if jd.required_skills:
        emphasis = _human_join(jd.required_skills, 3)
        strength = _human_join(matched, 5) if matched else "the areas above"
        paragraphs.append(
            f"Your description emphasizes {emphasis}. My hands-on experience with "
            f"{strength} maps directly to those needs, and I would welcome the chance "
            f"to go deeper on how I can contribute to {company}."
        )
    else:
        paragraphs.append(
            f"I would welcome the chance to discuss how my experience can contribute to {company}."
        )

    paragraphs.append("Thank you for your time and consideration.")
    paragraphs.append("Sincerely,")
    contact = [name, basics.get("email", ""), basics.get("phone", ""), basics.get("url", "")]
    paragraphs.append("\n".join(c for c in contact if c))
    return "\n\n".join(p for p in paragraphs if p.strip())


def _profile_fact_ids(profile: dict) -> set[str]:
    ids: set[str] = set()
    for work in profile.get("work", []):
        for h in work.get("highlights", []):
            if isinstance(h, dict) and h.get("id"):
                ids.add(h["id"])
    for p in profile.get("projects", []):
        if p.get("id"):
            ids.add(p["id"])
    return ids


def validate(profile: dict, resume: dict, cover_letter: str) -> list[str]:
    issues: list[str] = []
    known_facts = _profile_fact_ids(profile)
    have = profile_skills(profile)

    for work in resume.get("work", []):
        for h in work.get("highlights", []):
            hid = h.get("id")
            if hid and hid not in known_facts:
                issues.append(f"Unknown fact id in resume: {hid}")

    resume_skills = {canonical(s["name"]) for s in resume.get("skills", []) if s.get("name")}
    unknown = resume_skills - have
    if unknown:
        issues.append("Resume lists skills absent from profile: " + ", ".join(sorted(unknown)[:8]))

    # Job titles and employers must be untouched.
    profile_roles = {(w.get("name"), w.get("position")) for w in profile.get("work", [])}
    for work in resume.get("work", []):
        if (work.get("name"), work.get("position")) not in profile_roles:
            issues.append(f"Role changed or invented: {work.get('position')} @ {work.get('name')}")

    if len(cover_letter) < 120:
        issues.append("Cover letter looks too short")
    return issues


def build_packet(profile: dict, job: dict, llm: LLM | None = None) -> TailorResult:
    jd = parse_jd(
        job.get("description", "") or "",
        title_hint=job.get("title", ""),
        company_hint=job.get("company", ""),
    )
    match_result = match(profile, jd)
    resume, fact_ids = build_resume(profile, jd, match_result, llm=llm)
    cover_letter = build_cover_letter(profile, jd, match_result, resume)
    issues = validate(profile, resume, cover_letter)
    keywords = {
        "matched_required": match_result.matched_required,
        "missing_required": match_result.missing_required,
        "matched_preferred": match_result.matched_preferred,
        "jd_keywords": jd.keywords[:20],
    }
    return TailorResult(
        job_id=job["id"],
        resume=resume,
        cover_letter=cover_letter,
        jd=jd.to_dict(),
        match=match_result.to_dict(),
        keywords=keywords,
        fact_ids=fact_ids,
        issues=issues,
        match_score=match_result.score,
    )
