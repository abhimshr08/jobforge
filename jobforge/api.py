"""FastAPI application and JSON API for the JobForge dashboard."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .ats import ADAPTERS, load_portals
from .config import PAUSE_FILE, PACKETS_DIR, public_settings, save_settings, settings
from .db import (
    audit,
    get_answers,
    get_job,
    get_packet,
    get_packet_for_job,
    get_profile,
    init_db,
    list_applications,
    list_audit,
    list_jobs,
    save_profile,
    set_answer,
    stats,
)
from .pipeline import (
    PipelineError,
    apply_job,
    approve,
    discover_jobs,
    import_job,
    seed_sample_profile,
    tailor_job,
)
from .render import html_to_pdf, render_cover_letter_html, render_resume_html

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="JobForge", version="0.1.0")
init_db()

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/", response_class=FileResponse)
def index():
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>JobForge</h1><p>Dashboard assets missing.</p>", status_code=500)
    return FileResponse(index_file)


# ------------------------------------------------------------------ status
@app.get("/api/stats")
def api_stats():
    return {"stats": stats(), "settings": public_settings(), "paused": PAUSE_FILE.exists()}


# ------------------------------------------------------------------ profile
@app.get("/api/profile")
def api_profile():
    return {"profile": get_profile()}


@app.put("/api/profile")
def api_profile_save(profile: dict):
    if not isinstance(profile, dict) or "basics" not in profile:
        raise HTTPException(400, "Profile must be a JSON object with a 'basics' key")
    save_profile(profile)
    audit("profile_saved", actor="dashboard")
    return {"ok": True}


@app.post("/api/profile/seed")
def api_profile_seed():
    return {"profile": seed_sample_profile(force=False)}


# ------------------------------------------------------------------ jobs
@app.get("/api/jobs")
def api_jobs(status: str | None = None, min_score: float | None = None, limit: int = 200):
    jobs = list_jobs(status=status, min_score=min_score, limit=limit)
    return {"jobs": jobs}


@app.get("/api/jobs/{job_id}")
def api_job(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return {"job": job, "packet": get_packet_for_job(job_id)}


@app.post("/api/discover")
def api_discover(body: dict):
    source = (body.get("source") or "").strip()
    token = (body.get("token") or "").strip()
    if not source:
        raise HTTPException(400, "source is required")
    if not token and source in load_portals():
        token = source
    if not token:
        raise HTTPException(400, "source and token are required")
    try:
        return discover_jobs(
            source,
            token,
            company=body.get("company"),
            location=body.get("location"),
            country=body.get("country"),
        )
    except Exception as exc:
        raise HTTPException(502, f"Discovery failed: {exc}") from exc


@app.post("/api/jobs/import")
def api_import_job(body: dict):
    url = (body.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "A valid http(s) job URL is required")
    try:
        return import_job(
            url,
            company=body.get("company"),
            title=body.get("title"),
            country=body.get("country"),
        )
    except Exception as exc:
        raise HTTPException(502, f"Import failed: {exc}") from exc


@app.get("/api/portals")
def api_portals():
    return {"builtin": list(ADAPTERS), "custom": load_portals()}


@app.post("/api/jobs/{job_id}/tailor")
def api_tailor(job_id: str, body: dict | None = None):
    try:
        return {"packet": tailor_job(job_id, force=bool((body or {}).get("force")))}
    except PipelineError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/jobs/{job_id}/apply")
def api_apply(job_id: str, body: dict | None = None):
    body = body or {}
    try:
        result = apply_job(
            job_id,
            live_requested=bool(body.get("live", False)),
            inspect=False,
        )
    except PipelineError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"result": result}


# ------------------------------------------------------------------ packets
@app.get("/api/packets/{packet_id}")
def api_packet(packet_id: str):
    packet = get_packet(packet_id)
    if not packet:
        raise HTTPException(404, "Packet not found")
    return {"packet": packet}


@app.post("/api/packets/{packet_id}/approve")
def api_approve(packet_id: str):
    try:
        return {"packet": approve(packet_id)}
    except PipelineError as exc:
        raise HTTPException(404, str(exc)) from exc


def _packet_file(packet: dict, filename: str) -> Path:
    return PACKETS_DIR / packet["job_id"] / packet["id"] / filename


def _ensure_pdf(packet: dict, kind: str) -> Path | None:
    """Render the PDF on demand if it does not exist yet."""
    filename = "resume.pdf" if kind == "resume" else "cover_letter.pdf"
    path = _packet_file(packet, filename)
    if path.exists():
        return path

    html_path = _packet_file(packet, "resume.html" if kind == "resume" else "cover_letter.html")
    if html_path.exists():
        html = html_path.read_text()
    elif kind == "resume":
        html = render_resume_html(packet["resume"])
    else:
        profile = get_profile() or {}
        basics = profile.get("basics", {})
        contact = " · ".join(c for c in [basics.get("email"), basics.get("phone"), basics.get("url")] if c)
        html = render_cover_letter_html(packet["cover_letter"], basics.get("name", ""), contact)

    return path if html_to_pdf(html, path) else None


@app.get("/api/packets/{packet_id}/resume", response_class=HTMLResponse)
def api_packet_resume(packet_id: str):
    packet = get_packet(packet_id)
    if not packet:
        raise HTTPException(404, "Packet not found")
    path = _packet_file(packet, "resume.html")
    if path.exists():
        return HTMLResponse(path.read_text())
    return HTMLResponse(render_resume_html(packet["resume"]))


@app.get("/api/packets/{packet_id}/cover", response_class=HTMLResponse)
def api_packet_cover(packet_id: str):
    packet = get_packet(packet_id)
    if not packet:
        raise HTTPException(404, "Packet not found")
    path = _packet_file(packet, "cover_letter.html")
    if path.exists():
        return HTMLResponse(path.read_text())
    profile = get_profile() or {}
    basics = profile.get("basics", {})
    contact = " · ".join(c for c in [basics.get("email"), basics.get("phone"), basics.get("url")] if c)
    return HTMLResponse(render_cover_letter_html(packet["cover_letter"], basics.get("name", ""), contact))


@app.get("/api/packets/{packet_id}/resume.pdf")
def api_packet_resume_pdf(packet_id: str):
    packet = get_packet(packet_id)
    if not packet:
        raise HTTPException(404, "Packet not found")
    path = _ensure_pdf(packet, "resume")
    if not path:
        raise HTTPException(503, "PDF renderer unavailable (install Chromium or WeasyPrint)")
    return FileResponse(path, media_type="application/pdf", filename="resume.pdf")


@app.get("/api/packets/{packet_id}/cover.pdf")
def api_packet_cover_pdf(packet_id: str):
    packet = get_packet(packet_id)
    if not packet:
        raise HTTPException(404, "Packet not found")
    path = _ensure_pdf(packet, "cover")
    if not path:
        raise HTTPException(503, "PDF renderer unavailable (install Chromium or WeasyPrint)")
    return FileResponse(path, media_type="application/pdf", filename="cover_letter.pdf")


# ------------------------------------------------------------------ apps
@app.get("/api/applications")
def api_applications(limit: int = 100):
    return {"applications": list_applications(limit=limit)}


# ------------------------------------------------------------------ answers
@app.get("/api/answers")
def api_answers():
    return {"answers": get_answers()}


@app.put("/api/answers")
def api_answer_save(body: dict):
    key = (body.get("key") or "").strip()
    if not key:
        raise HTTPException(400, "key is required")
    set_answer(key, str(body.get("value", "")))
    return {"ok": True, "answers": get_answers()}


# ------------------------------------------------------------------ settings
@app.get("/api/settings")
def api_settings():
    return {"settings": public_settings()}


@app.put("/api/settings")
def api_settings_save(body: dict):
    return {"settings": public_settings(save_settings(body))}


# ------------------------------------------------------------------ audit
@app.get("/api/audit")
def api_audit(limit: int = 100):
    return {"audit": list_audit(limit=limit)}
