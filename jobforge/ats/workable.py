from __future__ import annotations

from .base import ATSAdapter, RawJob, get_json, location_of, strip_html


class WorkableAdapter(ATSAdapter):
    name = "workable"
    login_url = "https://apply.workable.com"

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        url = f"https://apply.workable.com/api/v1/widget/accounts/{token}"
        data = get_json(url)
        items = data.get("jobs", []) if isinstance(data, dict) else []
        jobs: list[RawJob] = []
        for item in items:
            location = location_of(item.get("location"))
            description = strip_html(
                item.get("description")
                or item.get("requirements")
                or item.get("descriptionHtml", "")
            )
            shortcode = item.get("shortcode") or item.get("code") or item.get("id")
            jobs.append(
                RawJob(
                    source=self.name,
                    external_id=str(item.get("id") or shortcode),
                    title=item.get("title", ""),
                    company=company or token.replace("-", " ").title(),
                    location=location,
                    url=item.get("url") or f"https://apply.workable.com/{token}/j/{shortcode}/",
                    description=description,
                    remote=bool(item.get("telecommuting")) or "remote" in location.lower(),
                    posted_at=item.get("published_on") or item.get("publishedOn"),
                    meta={"board": token, "shortcode": shortcode},
                )
            )
        return jobs
