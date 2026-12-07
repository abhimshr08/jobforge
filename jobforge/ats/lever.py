from __future__ import annotations

from .base import ATSAdapter, RawJob, get_json, location_of, strip_html


class LeverAdapter(ATSAdapter):
    name = "lever"
    login_url = "https://jobs.lever.co"

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        url = f"https://api.lever.co/v0/postings/{token}?mode=json"
        data = get_json(url)
        jobs: list[RawJob] = []
        for item in data if isinstance(data, list) else []:
            categories = item.get("categories", {}) or {}
            location = location_of(categories.get("location"))
            description = item.get("descriptionPlain") or strip_html(item.get("description", ""))
            salary = None
            salary_range = item.get("salaryRange") or {}
            if isinstance(salary_range, dict) and salary_range.get("min") is not None:
                salary = f"{salary_range.get('currency', '')} {salary_range.get('min')}-{salary_range.get('max')}".strip()
            jobs.append(
                RawJob(
                    source=self.name,
                    external_id=str(item.get("id")),
                    title=item.get("text", ""),
                    company=company or token.replace("-", " ").title(),
                    location=location,
                    url=item.get("hostedUrl", ""),
                    description=description,
                    remote=bool(item.get("workplaceType") == "remote") or "remote" in location.lower(),
                    salary=salary,
                    posted_at=str(item.get("createdAt")) if item.get("createdAt") else None,
                    meta={"board": token, "team": categories.get("team"), "commitment": categories.get("commitment")},
                )
            )
        return jobs
