from jobforge.jd import parse_jd

JD = """Senior Backend Engineer (Remote)

We are hiring a Senior Backend Engineer.

Requirements:
- 6+ years of professional software engineering experience
- Strong Python and FastAPI experience
- Deep knowledge of PostgreSQL and SQL
- Experience with AWS, Docker and Kubernetes
- Familiarity with CI/CD pipelines

Preferred:
- Experience with Airflow or dbt
- TypeScript or React exposure
- Terraform

What you'll do:
- Design and ship reliable microservices

Compensation: $180,000 - $220,000
"""


def test_title_seniority_years_salary_remote():
    jd = parse_jd(JD)
    assert jd.title.startswith("Senior Backend Engineer")
    assert jd.seniority == "senior"
    assert jd.years_required == 6
    assert jd.remote is True
    assert "180,000" in (jd.salary or "")


def test_required_vs_preferred_skills():
    jd = parse_jd(JD)
    required = set(jd.required_skills)
    preferred = set(jd.preferred_skills)
    assert {"Python", "FastAPI", "PostgreSQL", "AWS", "Kubernetes"} <= required
    assert {"Airflow", "TypeScript", "React"} <= preferred
    assert not required & preferred


def test_title_hint_wins():
    jd = parse_jd("Some description with Python.", title_hint="Staff Platform Engineer")
    assert jd.title == "Staff Platform Engineer"
    assert jd.seniority == "staff"


def test_empty_description_is_safe():
    jd = parse_jd("")
    assert jd.required_skills == []
    assert jd.years_required is None
