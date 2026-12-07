import http.server
import threading
from functools import partial

from jobforge.import_url import _clean_title, _company_from_title, _company_from_url, fetch_job

HTML = """<!doctype html>
<html><head>
<title>Senior Platform Engineer | Acme</title>
<meta property="og:site_name" content="Acme">
<meta property="og:title" content="Senior Platform Engineer | Acme">
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "JobPosting",
  "title": "Senior Platform Engineer",
  "description": "<p>Build <strong>Python</strong> and Kafka systems.</p>",
  "datePosted": "2026-11-01",
  "employmentType": "FULL_TIME",
  "jobLocationType": "TELECOMMUTE",
  "hiringOrganization": {"@type": "Organization", "name": "Acme GmbH"},
  "jobLocation": {
    "@type": "Place",
    "address": {"addressLocality": "Berlin", "addressCountry": "DE"}
  },
  "baseSalary": {
    "@type": "MonetaryAmount",
    "currency": "EUR",
    "value": {"@type": "QuantitativeValue", "minValue": 90000, "maxValue": 120000, "unitText": "YEAR"}
  }
}
</script>
</head><body><h1>Senior Platform Engineer</h1></body></html>
"""


def _serve(directory):
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_fetch_job_extracts_jsonld(tmp_path):
    (tmp_path / "job.html").write_text(HTML)
    server = _serve(tmp_path)
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/job.html"
        job = fetch_job(url)
    finally:
        server.shutdown()

    assert job["title"] == "Senior Platform Engineer"
    assert job["company"] == "Acme GmbH"
    assert job["location"] == "Berlin, DE"
    assert job["meta"]["country"] == "DE"
    assert job["remote"] is True
    assert job["salary"] and "EUR" in job["salary"] and "90,000" in job["salary"]
    assert "Python" in job["description"] and "<strong>" not in job["description"]
    assert job["source"] == "import"
    assert job["url"] == url


def test_fetch_job_falls_back_to_meta_tags(tmp_path):
    (tmp_path / "plain.html").write_text(
        "<html><head><title>Data Engineer - Globex</title>"
        "<meta name='og:site_name' content='Globex'>"
        "<meta name='description' content='SQL and Python role in Paris.'>"
        "</head><body>Apply now</body></html>"
    )
    server = _serve(tmp_path)
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/plain.html"
        job = fetch_job(url)
    finally:
        server.shutdown()

    assert "Data Engineer" in job["title"]
    assert job["company"] == "Globex"
    assert "SQL and Python" in job["description"]


def test_clean_title_strips_board_boilerplate():
    assert _clean_title("Senior Engineer | Acme", "") == "Senior Engineer"
    assert _clean_title("Senior Engineer | Jobs at Acme", "Acme") == "Senior Engineer"
    assert _clean_title("(Associate) Account Manager - DACH (d/f/m) | Jobs at ", "") == (
        "(Associate) Account Manager - DACH (d/f/m)"
    )
    assert _clean_title("Data Engineer - Careers", "") == "Data Engineer"
    assert _clean_title("Senior Engineer - Backend", "") == "Senior Engineer - Backend"


def test_company_guesses_from_title_and_url():
    assert _company_from_title("Senior Engineer | Jobs at Acme GmbH") == "Acme GmbH"
    assert _company_from_title("Engineer", "Acme") == "Acme"
    assert _company_from_url("https://personio.jobs.personio.de/job/123") == "Personio"
    assert _company_from_url("https://boards.greenhouse.io/stripe/jobs/1") == "Stripe"
    assert _company_from_url("https://jobs.lever.co/figma/abc") == "Figma"
    assert _company_from_url("https://apply.workable.com/acme/j/ABC") == "Acme"
    assert _company_from_url("https://acme.com/careers/1") == "Acme"


def test_fetch_job_handles_board_title_without_site_metadata(tmp_path):
    (tmp_path / "board.html").write_text(
        "<html><head>"
        "<title>Staff Backend Engineer - Platform | Jobs at </title>"
        "<meta property='og:title' content='Staff Backend Engineer - Platform | Jobs at '>"
        "<meta name='description' content='Python and Postgres.'>"
        "</head><body>Apply</body></html>"
    )
    server = _serve(tmp_path)
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/board.html"
        job = fetch_job(url)
    finally:
        server.shutdown()

    assert job["title"] == "Staff Backend Engineer - Platform"
    # Host is 127.0.0.1, so the company falls back to the URL-derived label.
    assert job["company"] == "127.0.0.1"
