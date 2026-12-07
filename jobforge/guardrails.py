"""Submission guardrails: the only gate between a packet and a live submit."""
from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from .config import PAUSE_FILE, Settings, settings


@dataclass
class GuardDecision:
    mode: str  # live | dry_run | blocked
    reasons: list[str] = field(default_factory=list)

    @property
    def allowed_to_submit(self) -> bool:
        return self.mode == "live"


def domain_allowed(url: str, domains: list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    for domain in domains:
        d = domain.lower().strip()
        if host == d or host.endswith("." + d):
            return True
    return False


def evaluate(
    job: dict,
    packet: dict,
    cfg: Settings | None = None,
    today_count: int = 0,
    live_requested: bool = False,
) -> GuardDecision:
    cfg = cfg or settings()

    # Hard blockers stop even a dry run.
    if PAUSE_FILE.exists():
        return GuardDecision("blocked", [f"Kill switch active ({PAUSE_FILE}). Remove it to resume."])
    if job.get("status") in {"applied", "submitted"}:
        return GuardDecision("blocked", ["Job already submitted."])
    if today_count >= cfg.daily_cap:
        return GuardDecision("blocked", [f"Daily cap reached ({today_count}/{cfg.daily_cap})."])

    # Live submission is impossible while auto-submit is off: degrade safely.
    if not cfg.auto_submit:
        return GuardDecision("dry_run", ["Auto-submit disabled (dry run)"])

    # Conditions that block a live submit but still allow a dry run.
    blockers: list[str] = []
    url = job.get("url", "")
    if not domain_allowed(url, cfg.allowed_domains):
        blockers.append(f"Domain not allowlisted: {url}")

    score = float(packet.get("match_score") or job.get("match_score") or 0)
    if score < cfg.min_match_score:
        blockers.append(f"Match score {score:g} below threshold {cfg.min_match_score:g}")

    if cfg.require_approval and not packet.get("approved"):
        blockers.append("Packet not approved by a human")

    if live_requested and blockers:
        return GuardDecision("blocked", blockers)

    return GuardDecision("live" if live_requested else "dry_run", blockers)
