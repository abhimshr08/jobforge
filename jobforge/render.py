"""Render ATS-friendly HTML and PDF artifacts for a packet."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from jinja2 import Environment, select_autoescape

from .config import PACKETS_DIR, ensure_home

_env = Environment(autoescape=select_autoescape(["html", "xml"]))

RESUME_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ basics.name }} — Resume</title>
<style>
  :root { --ink:#1a1a1a; --muted:#555; --rule:#d8d8d8; --accent:#0f4c81; }
  * { box-sizing: border-box; }
  body { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: var(--ink);
         max-width: 820px; margin: 36px auto; padding: 0 28px; line-height: 1.42; font-size: 13.5px; }
  h1 { font-size: 26px; margin: 0 0 4px; letter-spacing: -0.01em; }
  .label { color: var(--accent); font-weight: 600; font-size: 13px; margin-bottom: 6px; }
  .contact { color: var(--muted); font-size: 12.5px; margin-bottom: 18px; }
  .contact a { color: var(--muted); text-decoration: none; }
  h2 { font-size: 11.5px; text-transform: uppercase; letter-spacing: .12em; color: var(--accent);
       border-bottom: 1px solid var(--rule); padding-bottom: 4px; margin: 20px 0 10px; }
  .role { margin-bottom: 13px; }
  .role-head { display: flex; justify-content: space-between; gap: 16px; align-items: baseline; }
  .role-title { font-weight: 700; font-size: 14px; }
  .role-meta { color: var(--muted); font-size: 12px; white-space: nowrap; }
  .role-company { color: var(--muted); font-size: 12.5px; margin-bottom: 4px; }
  ul { margin: 4px 0 0; padding-left: 18px; }
  li { margin-bottom: 3px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip { border: 1px solid var(--rule); border-radius: 10px; padding: 2px 9px; font-size: 12px; }
  .chip.matched { border-color: var(--accent); color: var(--accent); font-weight: 600; }
  .edu { margin-bottom: 6px; }
  .edu-head { display: flex; justify-content: space-between; gap: 16px; }
  @media print { body { margin: 0; padding: 18px; max-width: none; } h2 { break-after: avoid; } .role { break-inside: avoid; } }
</style>
</head>
<body>
  <h1>{{ basics.name }}</h1>
  {% if basics.label %}<div class="label">{{ basics.label }}</div>{% endif %}
  <div class="contact">
    {% set parts = [] %}
    {% if basics.email %}{% set _ = parts.append('<a href="mailto:' ~ basics.email ~ '">' ~ basics.email ~ '</a>') %}{% endif %}
    {% if basics.phone %}{% set _ = parts.append(basics.phone) %}{% endif %}
    {% if basics.url %}{% set _ = parts.append('<a href="' ~ basics.url ~ '">' ~ basics.url ~ '</a>') %}{% endif %}
    {% if basics.location %}{% set _ = parts.append(basics.location if basics.location is string else (basics.location.city ~ ', ' ~ basics.location.region)) %}{% endif %}
    {{ parts | join(' &nbsp;•&nbsp; ') | safe }}
  </div>

  {% if basics.summary %}
  <h2>Summary</h2>
  <p>{{ basics.summary }}</p>
  {% endif %}

  {% if work %}
  <h2>Experience</h2>
  {% for job in work %}
    <div class="role">
      <div class="role-head">
        <div class="role-title">{{ job.position }}</div>
        <div class="role-meta">{{ job.startDate or '' }}{% if job.startDate %} – {% endif %}{{ job.endDate or 'Present' }}</div>
      </div>
      <div class="role-company">{{ job.name }}{% if job.location %} · {{ job.location }}{% endif %}</div>
      {% if job.highlights %}
      <ul>
        {% for h in job.highlights %}<li>{{ h.text }}</li>{% endfor %}
      </ul>
      {% endif %}
    </div>
  {% endfor %}
  {% endif %}

  {% if projects %}
  <h2>Selected Projects</h2>
  {% for project in projects %}
    <div class="role">
      <div class="role-head">
        <div class="role-title">{{ project.name }}</div>
        {% if project.url %}<div class="role-meta"><a href="{{ project.url }}">{{ project.url }}</a></div>{% endif %}
      </div>
      {% if project.description %}<div class="role-company">{{ project.description }}</div>{% endif %}
      {% if project.highlights %}
      <ul>{% for h in project.highlights %}<li>{{ h if h is string else h.text }}</li>{% endfor %}</ul>
      {% endif %}
    </div>
  {% endfor %}
  {% endif %}

  {% if skills %}
  <h2>Skills</h2>
  <div class="chips">
    {% for skill in skills %}<span class="chip{% if skill.matched %} matched{% endif %}">{{ skill.name }}</span>{% endfor %}
  </div>
  {% endif %}

  {% if education %}
  <h2>Education</h2>
  {% for edu in education %}
    <div class="edu">
      <div class="edu-head">
        <div><strong>{{ edu.institution }}</strong>{% if edu.studyType or edu.area %} — {{ edu.studyType or '' }}{% if edu.area %} {{ edu.area }}{% endif %}{% endif %}</div>
        <div class="role-meta">{{ edu.endDate or '' }}</div>
      </div>
    </div>
  {% endfor %}
  {% endif %}

  {% if certifications %}
  <h2>Certifications</h2>
  <ul>{% for c in certifications %}<li>{{ c.name if c is mapping else c }}{% if c.issuer %} — {{ c.issuer }}{% endif %}</li>{% endfor %}</ul>
  {% endif %}
</body>
</html>
"""

COVER_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Cover Letter — {{ name }}</title>
<style>
  body { font-family: Georgia, "Times New Roman", serif; color: #1a1a1a; max-width: 720px;
         margin: 48px auto; padding: 0 32px; line-height: 1.6; font-size: 14.5px; }
  h1 { font-family: "Helvetica Neue", Arial, sans-serif; font-size: 22px; margin: 0 0 2px; }
  .contact { font-family: "Helvetica Neue", Arial, sans-serif; color: #555; font-size: 12px; margin-bottom: 28px; }
  p { margin: 0 0 14px; }
  .sig { margin-top: 26px; white-space: pre-line; }
  @media print { body { margin: 0; padding: 24px; max-width: none; } }
</style>
</head>
<body>
  <h1>{{ name }}</h1>
  <div class="contact">{{ contact }}</div>
  {% for paragraph in paragraphs %}
    {% if loop.last %}<p class="sig">{{ paragraph }}</p>{% else %}<p>{{ paragraph }}</p>{% endif %}
  {% endfor %}
</body>
</html>
"""


def render_resume_html(resume: dict) -> str:
    return _env.from_string(RESUME_TEMPLATE).render(**resume)


def render_cover_letter_html(cover_letter: str, name: str = "", contact: str = "") -> str:
    paragraphs = [p for p in cover_letter.split("\n\n") if p.strip()]
    return _env.from_string(COVER_TEMPLATE).render(
        name=name, contact=contact, paragraphs=paragraphs
    )


def html_to_pdf(html: str, out_path: Path) -> bool:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from weasyprint import HTML  # type: ignore

        HTML(string=html).write_pdf(str(out_path))
        return True
    except Exception:
        pass
    try:
        from playwright.sync_api import sync_playwright  # type: ignore

        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            page.pdf(path=str(out_path), format="Letter", print_background=True,
                     margin={"top": "0.5in", "bottom": "0.5in", "left": "0.55in", "right": "0.55in"})
            browser.close()
        return True
    except Exception:
        pass
    # Last resort: wkhtmltopdf if installed.
    if shutil.which("wkhtmltopdf"):
        try:
            subprocess.run(
                ["wkhtmltopdf", "--quiet", "-", str(out_path)],
                input=html.encode(), check=True, timeout=60,
            )
            return True
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def write_packet_files(packet: dict, profile: dict) -> dict:
    """Write resume/cover-letter HTML+PDF under ~/.jobforge/packets/<job>/<packet>/."""
    ensure_home()
    out_dir = PACKETS_DIR / packet["job_id"] / packet["id"]
    out_dir.mkdir(parents=True, exist_ok=True)

    resume_html = render_resume_html(packet["resume"])
    basics = profile.get("basics", {})
    contact = " · ".join(
        c for c in [basics.get("email"), basics.get("phone"), basics.get("url")] if c
    )
    cover_html = render_cover_letter_html(packet["cover_letter"], basics.get("name", ""), contact)

    (out_dir / "resume.html").write_text(resume_html)
    (out_dir / "cover_letter.html").write_text(cover_html)
    (out_dir / "packet.json").write_text(json.dumps(packet, indent=2, default=str))

    resume_pdf = out_dir / "resume.pdf"
    cover_pdf = out_dir / "cover_letter.pdf"
    resume_ok = html_to_pdf(resume_html, resume_pdf)
    cover_ok = html_to_pdf(cover_html, cover_pdf)

    return {
        "dir": str(out_dir),
        "resume_html": str(out_dir / "resume.html"),
        "cover_html": str(out_dir / "cover_letter.html"),
        "resume_pdf": str(resume_pdf) if resume_ok else None,
        "cover_pdf": str(cover_pdf) if cover_ok else None,
    }
