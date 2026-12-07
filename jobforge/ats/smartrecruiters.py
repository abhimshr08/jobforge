from __future__ import annotations

from .base import ATSAdapter, RawJob, get_json, location_of, strip_html


class SmartRecruitersAdapter(ATSAdapter):
    name = "smartrecruiters"
    login_url = "https://jobs.smartrecruiters.com"

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        url = f"https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=100"
        data = get_json(url)
        jobs: list[RawJob] = []
        for item in data.get("content", []):
            location = location_of(item.get("location"))
            description = ""
            try:
                detail = get_json(
                    f"https://api.smartrecruiters.com/v1/companies/{token}/postings/{item['id']}",
                    timeout=20,
                )
                sections = ((detail.get("jobAd") or {}).get("sections") or {})
                description = "\n\n".join(
                    strip_html(section.get("text", ""))
                    for section in sections.values()
                    if isinstance(section, dict)
                ).strip()
            except Exception:
                pass
            jobs.append(
                RawJob(
                    source=self.name,
                    external_id=str(item.get("id")),
                    title=item.get("name", ""),
                    company=company or ((item.get("company") or {}).get("name"))
                    or token.replace("-", " ").title(),
                    location=location,
                    url=f"https://jobs.smartrecruiters.com/{token}/{item.get('id')}",
                    description=description,
                    remote=bool(item.get("location", {}).get("remote")) if isinstance(item.get("location"), dict) else False,
                    posted_at=item.get("releasedDate"),
                    meta={"board": token},
                )
            )
        return jobs
