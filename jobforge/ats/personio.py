"""Personio public XML feed (common across Germany / EU)."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from .base import ATSAdapter, RawJob, get_text, strip_html


def parse_personio_xml(text: str, token: str, company: str | None = None) -> list[RawJob]:
    root = ET.fromstring(text)
    jobs: list[RawJob] = []

    for position in root.iter("position"):
        def text_of(tag: str) -> str:
            node = position.find(tag)
            return (node.text or "").strip() if node is not None else ""

        pid = text_of("id")
        if not pid:
            continue

        offices = [(node.text or "").strip() for node in position.findall("office") if node.text]
        extra = position.find("additionalOffices")
        if extra is not None:
            offices += [(node.text or "").strip() for node in extra.findall("office") if node.text]
        location = ", ".join(dict.fromkeys(o for o in offices if o))

        descriptions: list[str] = []
        descriptions_node = position.find("jobDescriptions")
        if descriptions_node is not None:
            for description in descriptions_node.findall("jobDescription"):
                value = description.find("value")
                if value is not None and value.text:
                    descriptions.append(strip_html(value.text))

        apply_url = text_of("applyUrl") or f"https://{token}.jobs.personio.de/job/{pid}"
        jobs.append(
            RawJob(
                source="personio",
                external_id=pid,
                title=text_of("name"),
                company=company or text_of("subcompany") or token.replace("-", " ").title(),
                location=location,
                url=apply_url,
                description="\n\n".join(descriptions),
                remote="remote" in location.lower(),
                posted_at=text_of("createdAt") or None,
                meta={
                    "board": token,
                    "department": text_of("department"),
                    "employment_type": text_of("employmentType"),
                    "seniority": text_of("seniority"),
                },
            )
        )
    return jobs


class PersonioAdapter(ATSAdapter):
    name = "personio"
    login_url = "https://www.personio.com"

    def fetch(self, token: str, company: str | None = None) -> list[RawJob]:
        last_error: Exception | None = None
        for domain in ("jobs.personio.de", "jobs.personio.com"):
            try:
                text = get_text(f"https://{token}.{domain}/xml")
                return parse_personio_xml(text, token, company=company)
            except Exception as exc:  # try the other TLD
                last_error = exc
        raise last_error or RuntimeError(f"Could not fetch Personio board '{token}'")
