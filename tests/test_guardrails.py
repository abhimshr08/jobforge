from jobforge import guardrails
from jobforge.config import Settings

JOB = {
    "status": "new",
    "url": "https://boards.greenhouse.io/acme/jobs/1",
    "match_score": 80,
}
PACKET = {"match_score": 80, "approved": True}


def _cfg(**overrides):
    base = Settings(
        auto_submit=True,
        require_approval=True,
        daily_cap=5,
        min_match_score=55,
        allowed_domains=["greenhouse.io"],
    )
    for key, value in overrides.items():
        setattr(base, key, value)
    return base


def test_dry_run_when_auto_submit_disabled(tmp_path, monkeypatch):
    monkeypatch.setattr(guardrails, "PAUSE_FILE", tmp_path / "PAUSE")
    decision = guardrails.evaluate(JOB, PACKET, _cfg(auto_submit=False), 0, True)
    assert decision.mode == "dry_run"


def test_live_when_everything_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(guardrails, "PAUSE_FILE", tmp_path / "PAUSE")
    decision = guardrails.evaluate(JOB, PACKET, _cfg(), 0, True)
    assert decision.mode == "live"


def test_blocks_unapproved_packet(tmp_path, monkeypatch):
    monkeypatch.setattr(guardrails, "PAUSE_FILE", tmp_path / "PAUSE")
    decision = guardrails.evaluate(JOB, {"approved": False, "match_score": 80}, _cfg(), 0, True)
    assert decision.mode == "blocked"
    assert any("approved" in r for r in decision.reasons)


def test_blocks_daily_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(guardrails, "PAUSE_FILE", tmp_path / "PAUSE")
    decision = guardrails.evaluate(JOB, PACKET, _cfg(), 5, True)
    assert decision.mode == "blocked"


def test_blocks_off_allowlist_domain(tmp_path, monkeypatch):
    monkeypatch.setattr(guardrails, "PAUSE_FILE", tmp_path / "PAUSE")
    job = dict(JOB, url="https://evil.example.com/apply")
    decision = guardrails.evaluate(job, PACKET, _cfg(), 0, True)
    assert decision.mode == "blocked"


def test_kill_switch(tmp_path, monkeypatch):
    pause = tmp_path / "PAUSE"
    pause.write_text("paused")
    monkeypatch.setattr(guardrails, "PAUSE_FILE", pause)
    decision = guardrails.evaluate(JOB, PACKET, _cfg(), 0, True)
    assert decision.mode == "blocked"


def test_domain_allowed():
    assert guardrails.domain_allowed("https://boards.greenhouse.io/x", ["greenhouse.io"])
    assert guardrails.domain_allowed("https://jobs.lever.co/x", ["lever.co"])
    assert not guardrails.domain_allowed("https://greenhouse.io.evil.com/x", ["greenhouse.io"])
