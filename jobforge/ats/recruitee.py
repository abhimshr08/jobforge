"""Recruitee / Tellent public Careers Site API (popular in NL and EU)."""
from __future__ import annotations

import os

from .base import ATSAdapter, RawJob, get_json, strip_html


def _salary(item: dict) -> str | None:
    salary = item.get("salary") or {}
    if not isinstance(salary, dict):
        return None
    low, high, currency = salary.get("min"), salary.get("max"), salary.get("currency")
    if low in (None, "", 0, "0") and high in (None, "", 0, "0"):
        return None
    prefix = f"{currency} " if currency else ""
    if low and high:
        return f"{prefix}{low} - {high}"
    return f"{prefix}{low or high}"


def parse_recruitee(data: dict | list, token: str, company: str | None = None) -> list[RawJob]:
    offers = data.get("offers", []) if isinstance(data, dict) else data
    jobs: list[RawJob] = []
    for item in offers or []:
        if item.get("status") not in (None, "published"):
            continue
        city = item.get("city") or ""
        country = item.get("country") or ""
        location = item.get("location") or ", ".join(p for p in (city, country) if p)
        description = strip_html(
            "\n".join(part for part in (item.get("description"), item.get("requirements")) if part)
        )
        slug = item.get("slug") or item.get("guid") or item.get("id")
        url = item.get("careers_url") or item.get("careers_apply_url") or (
            f"https://{token}.recruitee.com/o/{slug}"
        )
        jobs.append(
            RawJob(
                source="recruitee",
                external_id=str(item.get("id") or slug),
                title=item.get("title", ""),
                company=company or item.get("company_name") or token.replace("-", " ").title(),
                location=location,
                url=url,
                description=description,
                remote=bool(item.get("remote")),
                salary=_salary(item),
                posted_at=item.get("published_at") or item.get("created_at"),
                meta={
                    "board": token,
                    "department": item.get("department"),
                    "country": item.get("country_code"),
                    "city": city,
                    "hybrid": item.get("hybrid"),
                    "employment_type": item.get("employment_type_code"),
                },
            )
        )
    return jobs


class RecruiteeAdapter(ATSAdapter):
    name = "recruitee"
    login_url = "https://www.recruitee.com"

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        headers = {}
        api_token = os.environ.get("JOBFORGE_RECRUITEE_TOKEN")
        if api_token:
            headers["X-Careers-Sites-Token"] = api_token
        data = get_json(f"https://{token}.recruitee.com/api/offers/", headers=headers)
        return parse_recruitee(data, token, company=company)
