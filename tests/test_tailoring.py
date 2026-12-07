from jobforge.sample import SAMPLE_PROFILE
from jobforge.tailoring import build_packet, validate

JOB = {
    "id": "job_demo",
    "title": "Senior Backend Engineer",
    "company": "Acme Cloud",
    "location": "Remote",
    "description": """Senior Backend Engineer (Remote)

Requirements:
- 6+ years of software engineering experience
- Strong Python and FastAPI experience
- Deep knowledge of PostgreSQL and SQL
- Experience with AWS, Docker and Kubernetes
- Familiarity with CI/CD pipelines

Preferred:
- Airflow or dbt
- TypeScript or React
- Terraform
""",
}


def test_packet_is_fact_locked_and_complete():
    packet = build_packet(SAMPLE_PROFILE, JOB)
    assert packet.match_score >= 60
    assert packet.issues == []
    assert "Acme Cloud" in packet.cover_letter
    assert "Python" in packet.resume["basics"]["summary"]

    known = {
        h["id"]
        for w in SAMPLE_PROFILE["work"]
        for h in w["highlights"]
    }
    used = {
        h["id"]
        for w in packet.resume["work"]
        for h in w["highlights"]
    }
    assert used <= known
    assert packet.fact_ids


def test_resume_keeps_titles_and_employers():
    packet = build_packet(SAMPLE_PROFILE, JOB)
    for work in packet.resume["work"]:
        assert any(
            work["name"] == original["name"] and work["position"] == original["position"]
            for original in SAMPLE_PROFILE["work"]
        )


def test_validator_catches_invented_fact():
    packet = build_packet(SAMPLE_PROFILE, JOB)
    packet.resume["work"][0]["highlights"].append(
        {"id": "invented_999", "text": "Invented achievement.", "skills": []}
    )
    issues = validate(SAMPLE_PROFILE, packet.resume, packet.cover_letter)
    assert any("Unknown fact id" in issue for issue in issues)


def test_validator_catches_invented_skill():
    packet = build_packet(SAMPLE_PROFILE, JOB)
    packet.resume["skills"].append({"name": "COBOL", "matched": False})
    issues = validate(SAMPLE_PROFILE, packet.resume, packet.cover_letter)
    assert any("absent from profile" in issue for issue in issues)


def test_highlights_are_truncated_for_relevance():
    packet = build_packet(SAMPLE_PROFILE, JOB)
    for work in packet.resume["work"]:
        assert len(work["highlights"]) <= 3
