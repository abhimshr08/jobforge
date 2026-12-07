"""Command-line interface: python -m jobforge <command>."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .ats import ADAPTERS, add_portal, load_portals, remove_portal
from .config import PAUSE_FILE, PORTALS_FILE, public_settings, settings
from .db import (
    audit,
    get_profile,
    init_db,
    list_applications,
    list_audit,
    list_jobs,
    save_profile,
    set_answer,
    get_answers,
    stats,
    upsert_job,
)
from .pipeline import (
    apply_job,
    auto_run,
    discover_jobs,
    import_job,
    seed_sample_profile,
    tailor_job,
)


def _print_jobs(jobs: list[dict]) -> None:
    if not jobs:
        print("No jobs. Run `discover` first.")
        return
    print(f"{'SCORE':>6}  {'STATUS':<10} {'SOURCE':<15} {'TITLE':<42} {'COMPANY':<20} ID")
    for job in jobs:
        print(
            f"{job['match_score']:>6.1f}  {job['status']:<10} {job['source']:<15} "
            f"{(job['title'] or '')[:42]:<42} {(job['company'] or '')[:20]:<20} {job['id']}"
        )


def _print_packet(packet: dict) -> None:
    print(f"\nPacket {packet['id']}  score={packet['match_score']:.1f}  approved={packet.get('approved')}")
    if packet.get("issues"):
        print("ISSUES:", "; ".join(packet["issues"]))
    summary = packet.get("resume", {}).get("basics", {}).get("summary", "")
    print("\nSUMMARY\n" + summary)
    matched = packet.get("keywords", {}).get("matched_required", [])
    missing = packet.get("keywords", {}).get("missing_required", [])
    print("\nMATCHED:", ", ".join(matched) or "-")
    print("MISSING:", ", ".join(missing) or "-")
    print("\nCOVER LETTER\n" + packet.get("cover_letter", ""))
    files = packet.get("files", {})
    if files:
        print("\nFILES\n" + json.dumps(files, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jobforge", description="Local-first job application assistant")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize the database and sample profile")
    p_init.add_argument("--no-seed", action="store_true")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing profile with sample")

    sub.add_parser("serve", help="Run the web dashboard")

    p_discover = sub.add_parser("discover", help="Fetch jobs from an ATS board or custom portal")
    p_discover.add_argument(
        "source",
        help="greenhouse | lever | ashby | workable | smartrecruiters | personio | recruitee | <custom name>",
    )
    p_discover.add_argument("token", nargs="?", help="Board token, e.g. 'stripe', 'vandebron', 'personio'")
    p_discover.add_argument("--company", default=None)
    p_discover.add_argument("--location", default=None, help="Filter by location text, e.g. 'Berlin,Munich'")
    p_discover.add_argument("--country", default=None, help="Filter by country name or ISO code, e.g. DE, NL, GB")

    p_import = sub.add_parser("add-url", help="Import a single job from any website URL")
    p_import.add_argument("url")
    p_import.add_argument("--company", default=None)
    p_import.add_argument("--title", default=None)
    p_import.add_argument("--country", default=None)

    p_portal = sub.add_parser("portal", help="Manage custom JSON/RSS job feeds")
    p_portal.add_argument("action", choices=["list", "add", "remove", "path"])
    p_portal.add_argument("name", nargs="?")
    p_portal.add_argument("--url", default=None)
    p_portal.add_argument("--kind", default="json", choices=["json", "rss", "atom"])
    p_portal.add_argument("--company", default=None)
    p_portal.add_argument("--list-key", default=None)
    p_portal.add_argument("--country", default=None)
    p_portal.add_argument("--fields", default=None, help='JSON mapping, e.g. {"title":"name"}')

    p_tailor = sub.add_parser("tailor", help="Generate a tailored packet")
    p_tailor.add_argument("job_id", nargs="?")
    p_tailor.add_argument("--top", type=int, default=0, help="Tailor top N scored jobs")
    p_tailor.add_argument("--force", action="store_true")

    p_apply = sub.add_parser("apply", help="Fill/submit an application")
    p_apply.add_argument("job_id")
    p_apply.add_argument("--live", action="store_true", help="Actually submit (guardrails permitting)")
    p_apply.add_argument("--inspect", action="store_true", help="Pause before closing the browser")

    p_auto = sub.add_parser("auto", help="Tailor + apply top matching jobs")
    p_auto.add_argument("--limit", type=int, default=5)
    p_auto.add_argument("--live", action="store_true")

    p_login = sub.add_parser("login", help="Open a browser to log into a portal once")
    p_login.add_argument("portal")
    p_login.add_argument("--url", default=None)

    p_profile = sub.add_parser("profile", help="Manage the master profile")
    p_profile.add_argument("action", choices=["show", "import", "seed"])
    p_profile.add_argument("path", nargs="?")

    p_answer = sub.add_parser("answer", help="Manage the reusable answer bank")
    p_answer.add_argument("action", choices=["list", "set"])
    p_answer.add_argument("key", nargs="?")
    p_answer.add_argument("value", nargs="?")

    sub.add_parser("status", help="Show dashboard stats")
    sub.add_parser("audit", help="Show recent audit log")
    sub.add_parser("pause", help="Activate the kill switch")
    sub.add_parser("resume", help="Deactivate the kill switch")
    sub.add_parser("settings", help="Print effective settings")
    sub.add_parser("demo", help="Offline demo: seed profile, tailor a sample job")

    args = parser.parse_args(argv)
    init_db()

    if args.command == "init":
        profile = seed_sample_profile(force=args.force) if not args.no_seed else get_profile()
        print(f"Database ready at ~/.jobforge/data/jobforge.db")
        print("Profile:", "loaded" if profile else "none (import one)")
        print("Next: python -m jobforge serve")
        return 0

    if args.command == "serve":
        try:
            import uvicorn
        except ImportError:
            print("Install the server deps: pip install fastapi uvicorn python-multipart", file=sys.stderr)
            return 1
        cfg = settings()
        print(f"JobForge dashboard → http://{cfg.host}:{cfg.port}")
        uvicorn.run("jobforge.api:app", host=cfg.host, port=cfg.port, reload=False)
        return 0

    if args.command == "discover":
        token = args.token
        if token is None:
            if args.source in load_portals():
                token = args.source
            else:
                print(f"discover {args.source} requires a board token", file=sys.stderr)
                return 1
        try:
            result = discover_jobs(
                args.source,
                token,
                company=args.company,
                location=args.location,
                country=args.country,
            )
        except Exception as exc:
            print(f"Discovery failed: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "add-url":
        try:
            result = import_job(
                args.url,
                company=args.company,
                title=args.title,
                country=args.country,
            )
        except Exception as exc:
            print(f"Import failed: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2, default=str))
        return 0

    if args.command == "portal":
        if args.action == "path":
            print(PORTALS_FILE)
            return 0
        if args.action == "list":
            custom = load_portals()
            print("Built-in:", ", ".join(ADAPTERS))
            print("Custom:", json.dumps(custom, indent=2) if custom else "(none)")
            return 0
        if args.action == "remove":
            if not args.name:
                print("portal remove requires NAME", file=sys.stderr)
                return 1
            print("Removed." if remove_portal(args.name) else "Not found.")
            return 0
        if not args.name or not args.url:
            print("portal add requires NAME --url URL", file=sys.stderr)
            return 1
        config: dict = {"kind": args.kind, "url": args.url}
        if args.company:
            config["company"] = args.company
        if args.list_key:
            config["list_key"] = args.list_key
        if args.country:
            config["country"] = args.country
        if args.fields:
            try:
                config["fields"] = json.loads(args.fields)
            except json.JSONDecodeError as exc:
                print(f"--fields must be valid JSON: {exc}", file=sys.stderr)
                return 1
        add_portal(args.name, config)
        print(f"Saved custom portal '{args.name}' to {PORTALS_FILE}")
        print(f"Try: python -m jobforge discover {args.name} {args.name}")
        return 0

    if args.command == "tailor":
        if args.job_id:
            packet = tailor_job(args.job_id, force=args.force)
            _print_packet(packet)
            return 0
        top = args.top or 5
        jobs = list_jobs(limit=top)
        for job in jobs:
            packet = tailor_job(job["id"], force=args.force)
            print(f"\n=== {job['title']} @ {job['company']} — score {packet['match_score']:.1f}")
            print(packet.get("resume", {}).get("basics", {}).get("summary", ""))
        return 0

    if args.command == "apply":
        result = apply_job(args.job_id, live_requested=args.live, inspect=args.inspect)
        print(json.dumps(result, indent=2, default=str))
        return 0

    if args.command == "auto":
        result = auto_run(limit=args.limit, live=args.live)
        print(json.dumps(result, indent=2, default=str))
        return 0

    if args.command == "login":
        from .executor import login

        login(args.portal, args.url)
        return 0

    if args.command == "profile":
        if args.action == "show":
            print(json.dumps(get_profile(), indent=2))
            return 0
        if args.action == "seed":
            print(json.dumps(seed_sample_profile(force=True), indent=2))
            return 0
        if not args.path:
            print("profile import requires a JSON path", file=sys.stderr)
            return 1
        data = json.loads(Path(args.path).read_text())
        save_profile(data)
        audit("profile_imported", actor="cli", detail={"path": args.path})
        print("Profile imported.")
        return 0

    if args.command == "answer":
        if args.action == "list":
            print(json.dumps(get_answers(), indent=2))
            return 0
        if not args.key or args.value is None:
            print("answer set requires KEY VALUE", file=sys.stderr)
            return 1
        set_answer(args.key, args.value)
        print(f"Saved answer '{args.key}'")
        return 0

    if args.command == "status":
        print(json.dumps(stats(), indent=2))
        apps = list_applications(limit=10)
        if apps:
            print("\nRecent applications:")
            for app in apps:
                print(f"  {app['created_at']}  {app['status']:<12} {app['title']} @ {app['company']}")
        return 0

    if args.command == "audit":
        for row in list_audit(limit=50):
            print(f"{row['ts']}  {row['actor']:<8} {row['action']:<18} {row['job_id'] or '-'}")
        return 0

    if args.command == "pause":
        PAUSE_FILE.write_text("paused")
        print(f"Kill switch on: {PAUSE_FILE}")
        return 0

    if args.command == "resume":
        if PAUSE_FILE.exists():
            PAUSE_FILE.unlink()
        print("Kill switch off.")
        return 0

    if args.command == "settings":
        print(json.dumps(public_settings(), indent=2))
        return 0

    if args.command == "demo":
        return _demo()

    return 1


JOB_DESCRIPTION = """Senior Backend Engineer (Remote)

We are hiring a Senior Backend Engineer to build the next generation of our data platform.

Requirements:
- 6+ years of professional software engineering experience
- Strong Python and FastAPI experience
- Deep knowledge of PostgreSQL and SQL
- Experience with AWS, Docker and Kubernetes
- Familiarity with CI/CD pipelines
- Experience building LLM or RAG powered features is a plus

Preferred:
- Experience with Airflow or dbt
- TypeScript or React exposure
- Terraform

What you'll do:
- Design and ship reliable microservices
- Partner with product and data teams
- Improve observability and developer experience

Compensation: $180,000 - $220,000
"""


def _demo() -> int:
    seed_sample_profile()
    job = {
        "source": "demo",
        "external_id": "demo-1",
        "company": "Acme Cloud",
        "title": "Senior Backend Engineer",
        "location": "Remote (US)",
        "url": "https://boards.greenhouse.io/demo/jobs/1",
        "description": JOB_DESCRIPTION,
        "remote": True,
        "salary": "$180,000 - $220,000",
    }
    jid = upsert_job(job)
    packet = tailor_job(jid, force=True)
    _print_packet(packet)
    print("\nDemo complete. To try the executor dry run:")
    print(f"  python -m jobforge apply {jid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
