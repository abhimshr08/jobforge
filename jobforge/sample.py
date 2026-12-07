"""A realistic sample profile. Replace every field with your own data."""

SAMPLE_PROFILE = {
    "basics": {
        "name": "Abhishek Mishra",
        "label": "Senior Software Engineer",
        "email": "abhishek@example.com",
        "phone": "+1 555 010 1234",
        "url": "https://github.com/example",
        "location": {"city": "San Francisco", "region": "CA", "country": "US"},
        "profiles": [
            {"network": "LinkedIn", "username": "abhishekmishra", "url": "https://linkedin.com/in/example"},
            {"network": "GitHub", "username": "example", "url": "https://github.com/example"},
        ],
        "summary": "Senior software engineer focused on backend platforms, data infrastructure, and applied AI.",
    },
    "work": [
        {
            "id": "w_northwind",
            "name": "Northwind AI",
            "position": "Senior Software Engineer",
            "startDate": "2022-03",
            "endDate": "",
            "location": "San Francisco, CA",
            "highlights": [
                {"id": "w1_h1", "text": "Led migration of a Python monolith to FastAPI microservices, cutting p95 latency 42%.", "skills": ["Python", "FastAPI", "Microservices", "PostgreSQL"]},
                {"id": "w1_h2", "text": "Built a retrieval-augmented generation pipeline over 2M documents with pgvector and offline LLM evaluations.", "skills": ["Python", "RAG", "LLMs", "PostgreSQL"]},
                {"id": "w1_h3", "text": "Shipped a React and TypeScript dashboard used daily by 3,000 customers.", "skills": ["React", "TypeScript", "JavaScript"]},
                {"id": "w1_h4", "text": "Cut AWS spend 28% by right-sizing Kubernetes workloads and adding observability dashboards.", "skills": ["AWS", "Kubernetes", "Observability", "Docker"]},
            ],
        },
        {
            "id": "w_acme",
            "name": "Acme Data",
            "position": "Software Engineer",
            "startDate": "2019-06",
            "endDate": "2022-02",
            "location": "Seattle, WA",
            "highlights": [
                {"id": "w2_h1", "text": "Designed Airflow ETL pipelines processing 400M events per day into Snowflake.", "skills": ["Airflow", "ETL", "Snowflake", "Python", "SQL"]},
                {"id": "w2_h2", "text": "Introduced CI/CD with GitHub Actions, reducing deploy time from 40 to 7 minutes.", "skills": ["CI/CD", "GitHub Actions", "Docker"]},
                {"id": "w2_h3", "text": "Mentored four junior engineers and ran weekly code reviews.", "skills": ["Leadership"]},
            ],
        },
        {
            "id": "w_bright",
            "name": "Bright Labs",
            "position": "Junior Developer",
            "startDate": "2017-07",
            "endDate": "2019-05",
            "location": "Austin, TX",
            "highlights": [
                {"id": "w3_h1", "text": "Built Django REST APIs and automated tests for a fintech onboarding product.", "skills": ["Django", "REST APIs", "Python"]},
                {"id": "w3_h2", "text": "Raised backend test coverage from 48% to 86%.", "skills": ["Python"]},
            ],
        },
    ],
    "projects": [
        {
            "id": "p_jobforge",
            "name": "JobForge",
            "description": "Local-first autonomous job application platform.",
            "highlights": [
                "Playwright apply executor with human-in-the-loop guardrails",
                "Fact-locked resume tailoring across ATS platforms",
            ],
            "skills": ["Python", "Playwright", "FastAPI", "LLMs"],
            "url": "https://github.com/example/jobforge",
        },
        {
            "id": "p_metrics",
            "name": "OpenMetrics CLI",
            "description": "Terminal dashboard for Kubernetes cost and latency metrics.",
            "highlights": ["Streams Prometheus data into a TUI with sub-second updates"],
            "skills": ["Python", "Kubernetes", "Observability"],
            "url": "https://github.com/example/openmetrics",
        },
    ],
    "education": [
        {
            "institution": "University of California, Berkeley",
            "studyType": "B.S.",
            "area": "Computer Science",
            "startDate": "2013",
            "endDate": "2017",
        }
    ],
    "skills": [
        {"name": "Languages", "keywords": ["Python", "TypeScript", "JavaScript", "SQL", "Golang"]},
        {"name": "Backend", "keywords": ["FastAPI", "Django", "Node.js", "REST APIs", "GraphQL"]},
        {"name": "Data", "keywords": ["PostgreSQL", "Snowflake", "Airflow", "Kafka", "Redis"]},
        {"name": "Cloud", "keywords": ["AWS", "Docker", "Kubernetes", "Terraform", "CI/CD"]},
        {"name": "AI", "keywords": ["LLMs", "RAG", "PyTorch", "Machine Learning"]},
    ],
    "certifications": [
        {"name": "AWS Certified Solutions Architect – Associate", "issuer": "Amazon Web Services", "date": "2023"}
    ],
}

SAMPLE_ANSWERS = {
    "work_authorization": "Yes, authorized to work in the US",
    "requires_sponsorship": "No",
    "salary_expectation": "$190,000",
    "notice_period": "4 weeks",
    "willing_to_relocate": "Yes",
    "years_experience": "8",
    "referral_source": "JobForge",
    "eeo_gender": "Decline to answer",
    "eeo_race": "Decline to answer",
    "eeo_veteran": "Decline to answer",
    "eeo_disability": "Decline to answer",
}
