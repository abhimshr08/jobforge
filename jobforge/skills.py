"""Skill taxonomy and matching helpers.

Canonical skill names map to aliases used in job descriptions. Matching is
case-insensitive and boundary-aware so "Java" does not match "JavaScript".
"""
from __future__ import annotations

import re
from functools import lru_cache

SKILLS: dict[str, list[str]] = {
    # Languages
    "Python": ["python", "python3"],
    "JavaScript": ["javascript"],
    "TypeScript": ["typescript"],
    "Java": ["java"],
    "C#": ["c#", "csharp", "c sharp"],
    "C++": ["c++", "cpp"],
    "Golang": ["golang", "go lang"],
    "Rust": ["rust"],
    "Ruby": ["ruby", "ruby on rails"],
    "PHP": ["php"],
    "Swift": ["swift"],
    "Kotlin": ["kotlin"],
    "Scala": ["scala"],
    "SQL": ["sql", "t-sql", "pl/sql"],
    "Bash": ["bash", "shell scripting"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3"],
    "R programming": ["r programming", "rstudio", "r language"],
    # Frontend
    "React": ["react", "react.js", "reactjs"],
    "Next.js": ["next.js", "nextjs"],
    "Vue": ["vue", "vue.js", "vuejs"],
    "Angular": ["angular", "angularjs"],
    "Svelte": ["svelte", "sveltekit"],
    "Redux": ["redux"],
    "Tailwind CSS": ["tailwind", "tailwindcss"],
    "Webpack": ["webpack"],
    "Vite": ["vite"],
    "Jest": ["jest"],
    "Cypress": ["cypress"],
    "Playwright": ["playwright"],
    "Accessibility": ["accessibility", "a11y", "wcag"],
    "Responsive Design": ["responsive design", "responsive ui"],
    # Backend / APIs
    "Node.js": ["node.js", "nodejs", "node"],
    "Express": ["express", "express.js"],
    "Django": ["django"],
    "Flask": ["flask"],
    "FastAPI": ["fastapi"],
    "Spring Boot": ["spring boot", "springboot", "spring"],
    "REST APIs": ["rest api", "restful", "rest apis"],
    "GraphQL": ["graphql"],
    "gRPC": ["grpc"],
    "Microservices": ["microservices", "microservice"],
    "WebSockets": ["websocket", "websockets"],
    "Celery": ["celery"],
    # Data
    "PostgreSQL": ["postgresql", "postgres"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch", "opensearch"],
    "Kafka": ["kafka"],
    "RabbitMQ": ["rabbitmq"],
    "Snowflake": ["snowflake"],
    "BigQuery": ["bigquery"],
    "Redshift": ["redshift"],
    "Databricks": ["databricks"],
    "Spark": ["spark", "pyspark"],
    "Airflow": ["airflow", "apache airflow"],
    "dbt": ["dbt"],
    "ETL": ["etl", "elt", "data pipeline", "data pipelines"],
    "Data Warehousing": ["data warehouse", "data warehousing"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
    "Machine Learning": ["machine learning", "ml models"],
    "Deep Learning": ["deep learning", "neural network", "neural networks"],
    "NLP": ["nlp", "natural language processing"],
    "Computer Vision": ["computer vision", "opencv"],
    "LLMs": ["llm", "llms", "large language model", "large language models"],
    "RAG": ["rag", "retrieval augmented generation"],
    "Statistics": ["statistics", "statistical analysis"],
    "A/B Testing": ["a/b testing", "ab testing", "experimentation"],
    "Tableau": ["tableau"],
    "Power BI": ["power bi", "powerbi"],
    "Looker": ["looker"],
    # Cloud / infra
    "AWS": ["aws", "amazon web services"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Azure": ["azure", "microsoft azure"],
    "Docker": ["docker", "containers"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Terraform": ["terraform"],
    "Ansible": ["ansible"],
    "CI/CD": ["ci/cd", "cicd", "continuous integration", "continuous delivery"],
    "Jenkins": ["jenkins"],
    "GitHub Actions": ["github actions"],
    "GitLab CI": ["gitlab ci"],
    "Linux": ["linux", "unix"],
    "Nginx": ["nginx"],
    "Serverless": ["serverless", "lambda functions"],
    "Observability": ["observability", "monitoring", "prometheus", "grafana", "datadog"],
    "Security": ["security", "appsec", "application security", "infosec"],
    "OAuth": ["oauth", "oauth2", "oidc", "openid connect"],
    "SAML": ["saml", "sso"],
    # Product / design / process
    "Agile": ["agile", "scrum", "kanban"],
    "Jira": ["jira"],
    "Confluence": ["confluence"],
    "Product Management": ["product management", "product manager"],
    "Product Strategy": ["product strategy", "product roadmap", "roadmapping"],
    "User Research": ["user research", "customer research", "user interviews"],
    "Figma": ["figma"],
    "UI Design": ["ui design", "user interface design"],
    "UX Design": ["ux design", "user experience", "ux"],
    "Design Systems": ["design system", "design systems"],
    "Prototyping": ["prototyping", "prototype"],
    "Technical Writing": ["technical writing", "documentation"],
    "Stakeholder Management": ["stakeholder management", "stakeholders"],
    "Project Management": ["project management", "program management"],
    "Data Analysis": ["data analysis", "data analytics", "analytics"],
    "Excel": ["excel", "spreadsheets", "google sheets"],
    "Salesforce": ["salesforce"],
    "HubSpot": ["hubspot"],
    "SEO": ["seo", "search engine optimization"],
    "Content Marketing": ["content marketing", "content strategy"],
    "Paid Ads": ["paid ads", "paid media", "google ads", "meta ads"],
    "Copywriting": ["copywriting", "copywriter"],
    "Customer Success": ["customer success", "account management"],
    "Sales": ["sales", "business development", "bdr", "sdr"],
    "Financial Modeling": ["financial modeling", "financial model"],
    "Accounting": ["accounting", "gaap"],
    "Recruiting": ["recruiting", "talent acquisition"],
    "Operations": ["operations", "ops"],
    "Compliance": ["compliance", "soc 2", "soc2", "gdpr", "hipaa"],
    "Leadership": ["leadership", "people management", "team management", "mentoring"],
}


def _alias_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for canon, aliases in SKILLS.items():
        mapping[canon.lower()] = canon
        for alias in aliases:
            mapping[alias.lower()] = canon
    return mapping


_ALIASES = _alias_map()


def canonical(name: str) -> str:
    return _ALIASES.get(name.strip().lower(), name.strip())


@lru_cache(maxsize=1)
def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    patterns: list[tuple[str, re.Pattern[str]]] = []
    seen: set[str] = set()
    for canon, aliases in SKILLS.items():
        for alias in {canon.lower(), *(a.lower() for a in aliases)}:
            if alias in seen:
                continue
            seen.add(alias)
            # Boundary that works for c++, c#, .net and normal words.
            pattern = re.compile(
                r"(?<![A-Za-z0-9_])" + re.escape(alias) + r"(?![A-Za-z0-9_])",
                re.IGNORECASE,
            )
            patterns.append((canon, pattern))
    return patterns


def find_skills(text: str) -> dict[str, int]:
    """Return canonical skill -> occurrence count for a block of text."""
    counts: dict[str, int] = {}
    if not text:
        return counts
    for canon, pattern in _patterns():
        hits = len(pattern.findall(text))
        if hits:
            counts[canon] = counts.get(canon, 0) + hits
    return counts


def skill_set(text: str) -> set[str]:
    return set(find_skills(text))
