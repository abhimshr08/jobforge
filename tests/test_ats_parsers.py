import json

from jobforge.ats import custom as custom_mod
from jobforge.ats.custom import CustomAdapter
from jobforge.ats.personio import parse_personio_xml
from jobforge.ats.recruitee import parse_recruitee

PERSONIO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<workzag-jobs>
  <position>
    <id>2919711</id>
    <subcompany>Personio SE &amp; Co. KG</subcompany>
    <office>Berlin</office>
    <additionalOffices><office>Munich</office></additionalOffices>
    <name>Senior Backend Engineer (d/f/m)</name>
    <jobDescriptions>
      <jobDescription>
        <name>About the role</name>
        <value><![CDATA[<p>Build <strong>Python</strong> services.</p>]]></value>
      </jobDescription>
    </jobDescriptions>
    <createdAt>2026-12-03T10:48:56+00:00</createdAt>
    <applyUrl>https://personio.jobs.personio.de/job/2919711</applyUrl>
  </position>
</workzag-jobs>
"""


def test_personio_xml_parsing():
    jobs = parse_personio_xml(PERSONIO_XML, "personio")
    assert len(jobs) == 1
    job = jobs[0]
    assert job.external_id == "2919711"
    assert job.title == "Senior Backend Engineer (d/f/m)"
    assert "Berlin" in job.location and "Munich" in job.location
    assert job.company.startswith("Personio")
    assert job.url.endswith("/job/2919711")
    assert "Python" in job.description


RECRUITEE = {
    "offers": [
        {
            "id": 2833977,
            "slug": "senior-platform-engineer",
            "title": "Senior Platform Engineer",
            "status": "published",
            "location": "Amsterdam, Netherlands",
            "city": "Amsterdam",
            "country": "Netherlands",
            "country_code": "NL",
            "remote": False,
            "description": "<p>Build platforms.</p>",
            "requirements": "<ul><li>Python</li></ul>",
            "careers_url": "https://vandebron.recruitee.com/o/senior-platform-engineer",
            "salary": {"min": "90000", "max": "120000", "currency": "EUR"},
            "published_at": "2026-12-01 12:41:27 UTC",
        }
    ]
}


def test_recruitee_json_parsing():
    jobs = parse_recruitee(RECRUITEE, "vandebron")
    assert len(jobs) == 1
    job = jobs[0]
    assert job.title == "Senior Platform Engineer"
    assert job.location == "Amsterdam, Netherlands"
    assert job.meta["country"] == "NL"
    assert "Python" in job.description and "<li>" not in job.description
    assert job.salary and "90,000" not in job.salary  # raw values preserved
    assert job.salary.startswith("EUR")


def test_custom_adapter_json_fields(monkeypatch):
    payload = {
        "positions": [
            {
                "uuid": "abc-1",
                "name": "Staff Data Engineer",
                "link": "/jobs/abc-1",
                "city": {"name": "Ghent"},
                "body": "<p>Kafka and Python</p>",
            }
        ]
    }
    monkeypatch.setattr(custom_mod, "get_json", lambda url, headers=None: payload)
    config = {
        "kind": "json",
        "url": "https://acme.be/api/jobs",
        "company": "Acme",
        "list_key": "positions",
        "fields": {
            "id": "uuid",
            "title": "name",
            "url": "link",
            "location": "city.name",
            "description": "body",
        },
    }
    jobs = CustomAdapter("acme", config).fetch()
    assert len(jobs) == 1
    job = jobs[0]
    assert job.title == "Staff Data Engineer"
    assert job.location == "Ghent"
    assert job.url == "https://acme.be/jobs/abc-1"
    assert "Kafka" in job.description


def test_custom_adapter_rss(monkeypatch):
    rss = """<?xml version="1.0"?><rss><channel><item>
      <title>Backend Engineer</title>
      <link>https://acme.com/jobs/1</link>
      <description>Python role</description>
      <pubDate>Mon, 01 Dec 2026</pubDate>
    </item></channel></rss>"""
    monkeypatch.setattr(custom_mod, "get_text", lambda url, headers=None: rss)
    jobs = CustomAdapter("acme", {"kind": "rss", "url": "https://acme.com/feed"}).fetch()
    assert len(jobs) == 1
    assert jobs[0].title == "Backend Engineer"
    assert jobs[0].url == "https://acme.com/jobs/1"
    assert "Python" in jobs[0].description
