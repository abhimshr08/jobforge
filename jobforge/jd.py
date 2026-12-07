"""Job-description parsing: title, seniority, years, required/preferred skills."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

from .skills import find_skills

STOPWORDS = {
    "the", "and", "for", "with", "you", "your", "our", "are", "will", "have", "has",
    "this", "that", "from", "they", "their", "them", "who", "what", "when", "where",
    "which", "been", "being", "were", "was", "not", "but", "all", "can", "may", "also",
    "more", "most", "such", "than", "then", "there", "these", "those", "into", "over",
    "under", "about", "across", "within", "using", "use", "used", "work", "working",
    "role", "team", "teams", "company", "job", "position", "candidate", "candidates",
    "experience", "experienced", "years", "year", "including", "include", "includes",
    "ability", "able", "strong", "excellent", "great", "good", "plus", "preferred",
    "required", "requirements", "responsibilities", "qualifications", "skills",
    "help", "build", "building", "develop", "developing", "design", "designing",
}

HEADING_RE = re.compile(
    r"^\s*(?:\d+[\.\)]\s*)?"
    r"(about\s+(?:the\s+)?(?:role|team|us|company|position)|"
    r"role|responsibilities|what\s+you(?:'|’)?ll\s+do|what\s+you\s+will\s+do|"
    r"requirements|qualifications|must[\s-]?have|what\s+you(?:'|’)?ll\s+need|"
    r"what\s+we(?:'|’)?re\s+looking\s+for|preferred|nice[\s-]?to[\s-]?have|"
    r"bonus|benefits|perks|skills|experience|the\s+ideal\s+candidate)\b",
    re.IGNORECASE,
)
MUST_RE = re.compile(
    r"(requirements|qualifications|must[\s-]?have|what\s+you(?:'|’)?ll\s+need|"
    r"what\s+we(?:'|’)?re\s+looking\s+for|skills|experience|ideal\s+candidate)",
    re.IGNORECASE,
)
PREF_RE = re.compile(r"(preferred|nice[\s-]?to[\s-]?have|bonus)", re.IGNORECASE)

SENIORITY_LEVELS = {
    "intern": 0, "junior": 1, "entry": 1, "associate": 2, "mid": 2, "": 2,
    "senior": 3, "sr": 3, "staff": 4, "principal": 5, "lead": 4,
    "manager": 4, "director": 5, "head": 5, "vp": 6, "chief": 6,
}


@dataclass
class JobDescription:
    raw: str
    title: str = ""
    company: str = ""
    seniority: str = ""
    years_required: float | None = None
    required_skills: list[str] = field(default_factory=list)
    preferred_skills: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    location: str = ""
    remote: bool = False
    salary: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _clean_lines(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def _extract_title(lines: list[str], raw: str) -> str:
    for line in lines[:8]:
        m = re.match(r"^(?:job\s*)?title\s*[:\-]\s*(.+)$", line, re.IGNORECASE)
        if m:
            return m.group(1).strip()[:120]
    for line in lines[:5]:
        if 3 <= len(line) <= 90 and not HEADING_RE.match(line):
            if not re.search(r"(job description|about us|we are|we're)", line, re.IGNORECASE):
                return line.strip()
    m = re.search(r"^\s*#{1,3}\s*(.+)$", raw, re.MULTILINE)
    return m.group(1).strip()[:120] if m else ""


def _sections(lines: list[str]) -> tuple[str, str, str]:
    """Split into (must_text, preferred_text, other_text)."""
    must: list[str] = []
    pref: list[str] = []
    other: list[str] = []
    current = other
    for line in lines:
        if HEADING_RE.match(line) and len(line) <= 80:
            if PREF_RE.search(line):
                current = pref
            elif MUST_RE.search(line):
                current = must
            else:
                current = other
            continue
        current.append(line)
    must_text = "\n".join(must).strip()
    pref_text = "\n".join(pref).strip()
    other_text = "\n".join(other).strip()
    return must_text, pref_text, other_text


def _years(text: str) -> float | None:
    matches = re.findall(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:years?|yrs?)", text, re.IGNORECASE)
    nums = [float(m) for m in matches if float(m) <= 30]
    return max(nums) if nums else None


def _seniority(title: str, text: str) -> str:
    hay = f"{title} {text[:600]}".lower()
    for word in ("principal", "staff", "senior", "junior", "lead", "manager", "director", "intern", "associate"):
        if re.search(rf"\b{word}\b", hay):
            if word == "senior" and re.search(r"\bsenior(?:ity)?\s+(?:leadership|management)\b", hay):
                continue
            return word
    return ""


def _salary(text: str) -> str | None:
    m = re.search(
        r"(\$\s?\d[\d,]*(?:\.\d+)?\s?[kK]?\s*(?:-|–|—|to)\s*\$?\s?\d[\d,]*(?:\.\d+)?\s?[kK]?)",
        text,
    )
    return m.group(1).strip() if m else None


def _keywords(text: str, skills: list[str], limit: int = 30) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+#.\-]{2,}", text.lower())
    freq: dict[str, int] = {}
    for token in tokens:
        if token in STOPWORDS or len(token) < 3:
            continue
        freq[token] = freq.get(token, 0) + 1
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))
    words = [w for w, _ in ranked[:limit]]
    for skill in skills:
        if skill.lower() not in words:
            words.append(skill.lower())
    return words[:limit]


def parse_jd(text: str, title_hint: str = "", company_hint: str = "") -> JobDescription:
    lines = _clean_lines(text or "")
    title = title_hint.strip() or _extract_title(lines, text or "")

    company = company_hint.strip()
    if not company:
        for line in lines[:8]:
            m = re.match(r"^company\s*[:\-]\s*(.+)$", line, re.IGNORECASE)
            if m:
                company = m.group(1).strip()[:80]
                break

    must_text, pref_text, other_text = _sections(lines)
    full = text or ""
    if not must_text and not pref_text:
        must_text = full

    must_skills = find_skills(must_text)
    pref_skills = find_skills(pref_text)
    all_skills = find_skills(full)

    required = sorted(set(must_skills) - set(pref_skills))
    preferred = sorted(set(pref_skills) - set(required))
    if not required:
        required = sorted(set(all_skills) - set(preferred))
    if not required and not preferred:
        # No headings and no detectable skills: fall back to whole-text skills.
        required = sorted(all_skills)

    seniority = _seniority(title, full)
    return JobDescription(
        raw=full,
        title=title,
        company=company,
        seniority=seniority,
        years_required=_years(full),
        required_skills=required,
        preferred_skills=preferred,
        keywords=_keywords(full, required + preferred),
        remote=bool(re.search(r"\bremote\b", full, re.IGNORECASE))
        and not bool(re.search(r"(no|not|non)[- ]remote", full, re.IGNORECASE)),
        salary=_salary(full),
    )


def seniority_level(label: str) -> int:
    return SENIORITY_LEVELS.get((label or "").strip().lower(), 2)
