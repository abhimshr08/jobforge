from jobforge.jd import parse_jd
from jobforge.matcher import match, profile_skills, years_experience
from jobforge.sample import SAMPLE_PROFILE


def test_profile_facts_are_visible_in_skills():
    skills = profile_skills(SAMPLE_PROFILE)
    assert {"Python", "FastAPI", "PostgreSQL", "AWS"} <= skills
    assert years_experience(SAMPLE_PROFILE) >= 6


def test_strong_match_scores_high():
    jd = parse_jd(
        "Senior Backend Engineer. Requirements: 6+ years, Python, FastAPI, PostgreSQL, "
        "AWS, Docker, Kubernetes, CI/CD.",
        title_hint="Senior Backend Engineer",
    )
    result = match(SAMPLE_PROFILE, jd)
    assert result.score >= 65
    assert "Python" in result.matched_required


def test_unrelated_role_scores_low():
    jd = parse_jd(
        "Registered Nurse. Requirements: patient care, bedside manner, nursing license.",
        title_hint="Registered Nurse",
    )
    result = match(SAMPLE_PROFILE, jd)
    assert result.score < 40
