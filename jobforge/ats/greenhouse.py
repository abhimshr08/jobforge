from __future__ import annotations

from .base import ATSAdapter, RawJob, get_json, location_of, strip_html


class GreenhouseAdapter(ATSAdapter):
    name = "greenhouse"
    login_url = "https://boards.greenhouse.io"

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
        data = get_json(url)
        jobs: list[RawJob] = []
        for item in data.get("jobs", []):
            location = location_of(item.get("location"))
            text = strip_html(item.get("content", ""))
            jobs.append(
                RawJob(
                    source=self.name,
                    external_id=str(item["id"]),
                    title=item.get("title", ""),
                    company=company or token.replace("-", " ").title(),
                    location=location,
                    url=item.get("absolute_url", ""),
                    description=text,
                    remote="remote" in location.lower(),
                    posted_at=item.get("updated_at"),
                    meta={"board": token},
                )
            )
        return jobs
