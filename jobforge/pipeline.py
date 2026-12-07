"""High-level orchestration: discover → tailor → guardrail → apply."""
from __future__ import annotations

import time

from .config import settings
from .db import (
    approve_packet as db_approve_packet,
    audit,
    count_applications_today,
    get_answers,
    get_job,
    get_packet,
    get_packet_for_job,
    get_profile,
    list_jobs,
    new_id,
    now,
    save_application,
    save_packet,
    save_profile,
    set_job_score,
    update_job,
    upsert_job,
)
from .discovery import discover as _discover
from .executor import ExecutorError, submit_application
from .guardrails import evaluate
from .jd import parse_jd
from .llm import LLM
from .matcher import match
from .render import write_packet_files
from .sample import SAMPLE_PROFILE, SAMPLE_ANSWERS
from .tailoring import build_packet


class PipelineError(RuntimeError):
    pass


def require_profile() -> dict:
    profile = get_profile()
    if not profile:
        raise PipelineError("No profile found. Import one or run `python -m jobforge init`.")
    return profile


def seed_sample_profile(force: bool = False) -> dict:
    if get_profile() and not force:
        return get_profile() or {}
    save_profile(SAMPLE_PROFILE)
    from .db import set_answer

    for key, value in SAMPLE_ANSWERS.items():
        set_answer(key, str(value), source="seed")
    audit("profile_seeded", actor="cli")
    return SAMPLE_PROFILE


def discover_jobs(
    source: str,
    token: str,
    company: str | None = None,
    location: str | None = None,
    country: str | None = None,
) -> dict:
    profile = require_profile()
    cfg = settings()
    result = _discover(
        source,
        token,
        company=company,
        profile=profile,
        min_score=cfg.min_match_score,
        location=location,
        country=country,
    )
    audit("discover", detail=result)
    return result


def import_job(
    url: str,
    company: str | None = None,
    title: str | None = None,
    country: str | None = None,
) -> dict:
    from .import_url import fetch_job

    profile = require_profile()
    job = fetch_job(url, company=company, title=title, country=country)
    jid = upsert_job(job)
    score = 0.0
    if job.get("description") or job.get("title"):
        jd = parse_jd(
            job.get("description", ""),
            title_hint=job.get("title", ""),
            company_hint=job.get("company", ""),
        )
        score = match(profile, jd).score
        set_job_score(jid, score, status="new")
    stored = get_job(jid)
    audit("import_url", job_id=jid, detail={"url": url, "score": score})
    return {"job": stored, "match_score": score}


def tailor_job(job_id: str, force: bool = False) -> dict:
    job = get_job(job_id)
    if not job:
        raise PipelineError(f"Unknown job: {job_id}")
    if not force:
        existing = get_packet_for_job(job_id)
        if existing:
            return existing

    profile = require_profile()
    result = build_packet(profile, job, llm=LLM())
    packet = {
        "id": new_id("pkt"),
        "job_id": job_id,
        "resume": result.resume,
        "cover_letter": result.cover_letter,
        "keywords": result.keywords,
        "match": result.match,
        "fact_ids": result.fact_ids,
        "match_score": result.match_score,
        "issues": result.issues,
        "approved": False,
    }
    save_packet(packet)
    files = write_packet_files(packet, profile)
    update_job(job_id, status="tailored", match_score=result.match_score)
    audit("tailor", job_id=job_id, detail={"packet_id": packet["id"], "score": result.match_score,
                                          "issues": result.issues, "files": files})
    packet["files"] = files
    packet["jd"] = result.jd
    return packet


def approve(pid: str) -> dict:
    packet = get_packet(pid)
    if not packet:
        raise PipelineError(f"Unknown packet: {pid}")
    db_approve_packet(pid)
    audit("approve", job_id=packet["job_id"], detail={"packet_id": pid})
    packet["approved"] = True
    return packet


def apply_job(job_id: str, live_requested: bool = False, inspect: bool = False) -> dict:
    job = get_job(job_id)
    if not job:
        raise PipelineError(f"Unknown job: {job_id}")
    packet = get_packet_for_job(job_id) or tailor_job(job_id)
    profile = require_profile()
    cfg = settings()

    decision = evaluate(
        job,
        packet,
        cfg=cfg,
        today_count=count_applications_today(),
        live_requested=live_requested,
    )
    if decision.mode == "blocked":
        result = {"status": "blocked", "notes": decision.reasons, "guard": decision.mode}
        save_application(
            {"job_id": job_id, "packet_id": packet["id"], "portal": job.get("source"),
             "status": "blocked", "detail": result}
        )
        audit("apply_blocked", job_id=job_id, detail=result)
        return result

    try:
        result = submit_application(
            job,
            packet,
            profile,
            answers=get_answers(),
            dry_run=decision.mode != "live",
            inspect=inspect,
        )
    except ExecutorError as exc:
        result = {"status": "error", "notes": [str(exc)], "guard": decision.mode}
        audit("executor_error", job_id=job_id, detail=str(exc))
    result["guard"] = decision.mode

    app = {
        "job_id": job_id,
        "packet_id": packet["id"],
        "portal": job.get("source"),
        "status": result.get("status", "unknown"),
        "screenshot": result.get("screenshot"),
        "detail": result,
        "submitted_at": now() if result.get("status") == "submitted" else None,
    }
    save_application(app)
    if result.get("status") == "submitted":
        update_job(job_id, status="applied")
    audit("apply", job_id=job_id, detail=result)
    return result


def auto_run(limit: int = 5, live: bool = False) -> dict:
    cfg = settings()
    jobs = list_jobs(limit=500, min_score=cfg.min_match_score)
    candidates = [
        j for j in jobs
        if j.get("status") not in {"applied", "submitted", "archived"}
    ][:limit]

    processed = []
    for job in candidates:
        try:
            tailor_job(job["id"])
            result = apply_job(job["id"], live_requested=live)
            processed.append({"job_id": job["id"], "title": job.get("title"),
                              "company": job.get("company"), "result": result.get("status"),
                              "notes": result.get("notes", [])[:3]})
        except Exception as exc:  # keep the batch alive
            processed.append({"job_id": job["id"], "title": job.get("title"),
                              "company": job.get("company"), "result": "error",
                              "notes": [str(exc)]})
        time.sleep(2)
    audit("auto_run", detail={"limit": limit, "live": live, "processed": processed})
    return {"live": live, "processed": processed}
