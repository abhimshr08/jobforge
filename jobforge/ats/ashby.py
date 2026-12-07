from __future__ import annotations

from .base import ATSAdapter, RawJob, get_json, location_of, strip_html


class AshbyAdapter(ATSAdapter):
    name = "ashby"
    login_url = "https://jobs.ashbyhq.com"

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
        data = get_json(url)
        jobs: list[RawJob] = []
        for item in data.get("jobs", []):
            description = item.get("descriptionPlain") or strip_html(
                item.get("descriptionHtml", "")
            )
            jobs.append(
                RawJob(
                    source=self.name,
                    external_id=str(item.get("id")),
                    title=item.get("title", ""),
                    company=company or token.replace("-", " ").title(),
                    location=location_of(item.get("location")),
                    url=item.get("jobUrl", ""),
                    description=description,
                    remote=bool(item.get("isRemote")),
                    salary=(item.get("compensation") or {}).get("compensationTierSummary")
                    if isinstance(item.get("compensation"), dict)
                    else None,
                    posted_at=item.get("publishedAt"),
                    meta={"board": token, "employment_type": item.get("employmentType")},
                )
            )
        return jobs
