"""SQLite persistence layer. Single-user, local-first, WAL mode."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from .config import DB_PATH, ensure_home

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    data        TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id            TEXT PRIMARY KEY,
    source        TEXT NOT NULL,
    external_id   TEXT NOT NULL,
    company       TEXT,
    title         TEXT,
    location      TEXT,
    url           TEXT,
    description   TEXT,
    remote        INTEGER DEFAULT 0,
    salary        TEXT,
    posted_at     TEXT,
    discovered_at TEXT NOT NULL,
    match_score   REAL DEFAULT 0,
    status        TEXT DEFAULT 'new',
    meta          TEXT DEFAULT '{}',
    UNIQUE (source, external_id)
);

CREATE TABLE IF NOT EXISTS packets (
    id            TEXT PRIMARY KEY,
    job_id        TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    resume        TEXT NOT NULL,
    cover_letter  TEXT NOT NULL,
    keywords      TEXT DEFAULT '{}',
    match         TEXT DEFAULT '{}',
    fact_ids      TEXT DEFAULT '[]',
    match_score   REAL DEFAULT 0,
    approved      INTEGER DEFAULT 0,
    issues        TEXT DEFAULT '[]',
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    id           TEXT PRIMARY KEY,
    job_id       TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    packet_id    TEXT,
    portal       TEXT,
    status       TEXT NOT NULL,
    submitted_at TEXT,
    screenshot   TEXT,
    detail       TEXT DEFAULT '{}',
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS answers (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    source     TEXT DEFAULT 'manual',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,
    actor   TEXT NOT NULL,
    action  TEXT NOT NULL,
    job_id  TEXT,
    detail  TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(match_score DESC);
CREATE INDEX IF NOT EXISTS idx_apps_job ON applications(job_id);
"""


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    ensure_home()
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db() -> None:
    with connect() as con:
        con.executescript(SCHEMA)


def now() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _row(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def _json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


# ---------------------------------------------------------------- profile
def get_profile() -> dict | None:
    with connect() as con:
        row = con.execute("SELECT data FROM profile WHERE id = 1").fetchone()
    return _json(row["data"], None) if row else None


def save_profile(profile: dict) -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO profile (id, data, updated_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (json.dumps(profile, indent=2), now()),
        )


# ---------------------------------------------------------------- jobs
def job_id(source: str, external_id: str) -> str:
    digest = hashlib.sha1(f"{source}:{external_id}".encode()).hexdigest()[:12]
    return f"job_{digest}"


def upsert_job(job: dict) -> str:
    jid = job.get("id") or job_id(job["source"], job["external_id"])
    with connect() as con:
        con.execute(
            """INSERT INTO jobs
               (id, source, external_id, company, title, location, url, description,
                remote, salary, posted_at, discovered_at, match_score, status, meta)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 company=excluded.company, title=excluded.title, location=excluded.location,
                 url=excluded.url, description=excluded.description, remote=excluded.remote,
                 salary=excluded.salary, posted_at=excluded.posted_at,
                 match_score=excluded.match_score, meta=excluded.meta""",
            (
                jid,
                job["source"],
                job["external_id"],
                job.get("company", ""),
                job.get("title", ""),
                job.get("location", ""),
                job.get("url", ""),
                job.get("description", ""),
                1 if job.get("remote") else 0,
                job.get("salary"),
                job.get("posted_at"),
                now(),
                float(job.get("match_score", 0) or 0),
                job.get("status", "new"),
                json.dumps(job.get("meta", {})),
            ),
        )
    return jid


def get_job(jid: str) -> dict | None:
    with connect() as con:
        row = con.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
    job = _row(row)
    if job:
        job["meta"] = _json(job.get("meta"), {})
        job["remote"] = bool(job.get("remote"))
    return job


def list_jobs(status: str | None = None, limit: int = 200, min_score: float | None = None) -> list[dict]:
    sql = "SELECT * FROM jobs"
    clauses, params = [], []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if min_score is not None:
        clauses.append("match_score >= ?")
        params.append(min_score)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY match_score DESC, discovered_at DESC LIMIT ?"
    params.append(limit)
    with connect() as con:
        rows = con.execute(sql, params).fetchall()
    out = []
    for row in rows:
        job = dict(row)
        job["meta"] = _json(job.get("meta"), {})
        job["remote"] = bool(job.get("remote"))
        out.append(job)
    return out


def update_job(jid: str, **fields: Any) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    with connect() as con:
        con.execute(f"UPDATE jobs SET {cols} WHERE id = ?", (*fields.values(), jid))


def set_job_score(jid: str, score: float, status: str | None = None) -> None:
    with connect() as con:
        if status:
            con.execute("UPDATE jobs SET match_score = ?, status = ? WHERE id = ?", (score, status, jid))
        else:
            con.execute("UPDATE jobs SET match_score = ? WHERE id = ?", (score, jid))


# ---------------------------------------------------------------- packets
def save_packet(packet: dict) -> str:
    pid = packet.get("id") or new_id("pkt")
    with connect() as con:
        con.execute(
            """INSERT INTO packets
               (id, job_id, resume, cover_letter, keywords, match, fact_ids,
                match_score, approved, issues, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 resume=excluded.resume, cover_letter=excluded.cover_letter,
                 keywords=excluded.keywords, match=excluded.match,
                 fact_ids=excluded.fact_ids, match_score=excluded.match_score,
                 issues=excluded.issues""",
            (
                pid,
                packet["job_id"],
                json.dumps(packet["resume"]),
                packet["cover_letter"],
                json.dumps(packet.get("keywords", {})),
                json.dumps(packet.get("match", {})),
                json.dumps(packet.get("fact_ids", [])),
                float(packet.get("match_score", 0) or 0),
                1 if packet.get("approved") else 0,
                json.dumps(packet.get("issues", [])),
                now(),
            ),
        )
    return pid


def get_packet(pid: str) -> dict | None:
    with connect() as con:
        row = con.execute("SELECT * FROM packets WHERE id = ?", (pid,)).fetchone()
    p = _row(row)
    if not p:
        return None
    p["resume"] = _json(p.get("resume"), {})
    p["keywords"] = _json(p.get("keywords"), {})
    p["match"] = _json(p.get("match"), {})
    p["fact_ids"] = _json(p.get("fact_ids"), [])
    p["issues"] = _json(p.get("issues"), [])
    p["approved"] = bool(p.get("approved"))
    return p


def get_packet_for_job(jid: str) -> dict | None:
    with connect() as con:
        row = con.execute(
            "SELECT * FROM packets WHERE job_id = ? ORDER BY created_at DESC LIMIT 1", (jid,)
        ).fetchone()
    return get_packet(row["id"]) if row else None


def approve_packet(pid: str) -> None:
    with connect() as con:
        con.execute("UPDATE packets SET approved = 1 WHERE id = ?", (pid,))


# ---------------------------------------------------------------- applications
def save_application(app: dict) -> str:
    aid = app.get("id") or new_id("app")
    with connect() as con:
        con.execute(
            """INSERT INTO applications
               (id, job_id, packet_id, portal, status, submitted_at, screenshot, detail, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 status=excluded.status, submitted_at=excluded.submitted_at,
                 screenshot=excluded.screenshot, detail=excluded.detail""",
            (
                aid,
                app["job_id"],
                app.get("packet_id"),
                app.get("portal"),
                app["status"],
                app.get("submitted_at"),
                app.get("screenshot"),
                json.dumps(app.get("detail", {})),
                now(),
            ),
        )
    return aid


def list_applications(limit: int = 200) -> list[dict]:
    with connect() as con:
        rows = con.execute(
            "SELECT a.*, j.title, j.company, j.url FROM applications a "
            "JOIN jobs j ON j.id = a.job_id ORDER BY a.created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for row in rows:
        app = dict(row)
        app["detail"] = _json(app.get("detail"), {})
        out.append(app)
    return out


def count_applications_today() -> int:
    today = _dt.datetime.now(_dt.UTC).date().isoformat()
    with connect() as con:
        row = con.execute(
            "SELECT COUNT(*) AS n FROM applications "
            "WHERE status = 'submitted' AND substr(created_at, 1, 10) = ?",
            (today,),
        ).fetchone()
    return int(row["n"])


# ---------------------------------------------------------------- answers
def set_answer(key: str, value: str, source: str = "manual") -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO answers (key, value, source, updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, source=excluded.source, "
            "updated_at=excluded.updated_at",
            (key, value, source, now()),
        )


def get_answers() -> dict[str, str]:
    with connect() as con:
        rows = con.execute("SELECT key, value FROM answers").fetchall()
    return {r["key"]: r["value"] for r in rows}


# ---------------------------------------------------------------- audit
def audit(action: str, actor: str = "system", job_id: str | None = None, detail: Any = None) -> None:
    if not isinstance(detail, str):
        detail = json.dumps(detail, default=str)
    with connect() as con:
        con.execute(
            "INSERT INTO audit (ts, actor, action, job_id, detail) VALUES (?,?,?,?,?)",
            (now(), actor, action, job_id, detail),
        )


def list_audit(limit: int = 300) -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- stats
def stats() -> dict:
    with connect() as con:
        jobs = con.execute("SELECT status, COUNT(*) n FROM jobs GROUP BY status").fetchall()
        apps = con.execute("SELECT status, COUNT(*) n FROM applications GROUP BY status").fetchall()
        jobs_total = con.execute("SELECT COUNT(*) n FROM jobs").fetchone()["n"]
        packets_total = con.execute("SELECT COUNT(*) n FROM packets").fetchone()["n"]
    return {
        "jobs_total": jobs_total,
        "packets_total": packets_total,
        "jobs_by_status": {r["status"]: r["n"] for r in jobs},
        "applications_by_status": {r["status"]: r["n"] for r in apps},
        "applied_today": count_applications_today(),
    }
