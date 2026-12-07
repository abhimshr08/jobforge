"""End-to-end executor smoke test against a local form (no real portal).

Usage:
    .venv/bin/python scripts/executor_smoke.py           # dry run
    .venv/bin/python scripts/executor_smoke.py --live    # submit to local form

Everything runs inside a temporary JOBFORGE_HOME, so your real data is untouched.
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("JOBFORGE_HOME", tempfile.mkdtemp(prefix="jobforge-smoke-"))
os.environ.setdefault("JOBFORGE_HEADLESS", "true")

FORM = """<!doctype html>
<html><head><meta charset="utf-8"><title>Apply</title></head>
<body>
<h1>Senior Backend Engineer — Local Test Co</h1>
<form action="/submitted.html" method="get">
  <p><label for="first_name">First Name</label><br>
     <input id="first_name" name="first_name" required></p>
  <p><label for="last_name">Last Name</label><br>
     <input id="last_name" name="last_name" required></p>
  <p><label for="email">Email</label><br>
     <input id="email" name="email" type="email" required></p>
  <p><label for="phone">Phone</label><br>
     <input id="phone" name="phone" type="tel"></p>
  <p><label for="location">Location</label><br>
     <input id="location" name="location"></p>
  <p><label for="linkedin">LinkedIn</label><br>
     <input id="linkedin" name="linkedin"></p>
  <p><label for="company">Current Company</label><br>
     <input id="company" name="current_company"></p>
  <p><label for="authorized">Are you authorized to work in the US?</label><br>
     <select id="authorized" name="authorized" required>
       <option value="">Select…</option><option>Yes</option><option>No</option>
     </select></p>
  <p><label for="resume">Resume</label><br>
     <input id="resume" name="resume" type="file" required></p>
  <p><label for="cover">Cover Letter</label><br>
     <input id="cover" name="cover" type="file"></p>
  <p><label for="why">Why do you want this role?</label><br>
     <textarea id="why" name="why"></textarea></p>
  <button type="submit">Submit application</button>
</form>
</body></html>
"""

SUBMITTED = """<!doctype html><html><body>
<h1>Thank you for applying</h1><p>We have received your application.</p>
</body></html>
"""

JD = """Senior Backend Engineer
Requirements:
- 6+ years of experience
- Python, FastAPI, PostgreSQL, AWS, Docker, Kubernetes
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="actually submit to the local form")
    args = parser.parse_args()

    workdir = Path(tempfile.mkdtemp(prefix="jobforge-form-"))
    (workdir / "form.html").write_text(FORM)
    (workdir / "submitted.html").write_text(SUBMITTED)

    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(workdir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Local form: http://127.0.0.1:{port}/form.html")

    from jobforge.db import get_answers, get_job, init_db, upsert_job
    from jobforge.executor import submit_application
    from jobforge.pipeline import seed_sample_profile, tailor_job

    init_db()
    profile = seed_sample_profile()
    jid = upsert_job(
        {
            "source": "demo",
            "external_id": f"smoke-{port}",
            "company": "Local Test Co",
            "title": "Senior Backend Engineer",
            "location": "Remote",
            "url": f"http://127.0.0.1:{port}/form.html",
            "description": JD,
            "remote": True,
        }
    )
    packet = tailor_job(jid, force=True)
    job = get_job(jid)

    result = submit_application(
        job,
        packet,
        profile,
        answers=get_answers(),
        dry_run=not args.live,
    )
    print(json.dumps(result, indent=2, default=str))

    shot = result.get("screenshot")
    if shot and Path(shot).exists():
        print(f"Screenshot: {shot} ({Path(shot).stat().st_size} bytes)")

    expected = "submitted" if args.live else "dry_run"
    ok = result.get("status") == expected
    print("PASS" if ok else f"FAIL (expected {expected})")
    server.shutdown()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
