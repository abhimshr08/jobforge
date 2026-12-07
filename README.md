# JobForge

A **local-first, guardrailed autonomous job-application assistant**. It discovers roles from ATS job boards, scores them against your profile, generates a fact-locked resume and cover letter for each JD, and can fill and submit applications through a real browser — with hard safety gates.

> **Design principle:** the system may select, reorder, and re-emphasize facts you already have. It never invents experience, employers, metrics, or skills. Every generated bullet keeps a source fact ID, and a validator rejects output that references anything outside your fact ledger.

👉 **New here? Read the complete [USER GUIDE](docs/USER-GUIDE.md)** — step-by-step, no assumed terminal knowledge. It answers: how to run it, how to create your profile (which file to upload, what format), how to provide your LinkedIn, which websites/countries work, how per-JD resume + cover letter are generated, how applying works, why login issues happen, and how to track applications.

**This app is NOT on GitHub Pages.** It runs **locally on your Mac**; the GitHub Pages link shows the UI only, with no backend.

---

## Quick answers

| Question | Short answer |
|---|---|
| **How to use this?** | `make install`, `make browsers`, `.venv/bin/python -m jobforge serve` → `http://127.0.0.1:8765` |
| **Why can't I log in?** | There is **no app login**. Portal login = `python -m jobforge login <portal>`, you log in yourself in a headed browser; session persists. GitHub Pages has no backend. |
| **How to make a profile?** | `.venv/bin/python -m jobforge profile seed > my_profile.json`, edit, `.venv/bin/python -m jobforge profile import my_profile.json`, or use the Profile tab. |
| **What file to upload?** | **JSON** (JSON Resume style + `id` on every fact). **Not** PDF/DOCX/LinkedIn export. JobForge *generates* resume PDFs; it doesn't read your uploaded resume. |
| **Can it read my LinkedIn?** | No. Add your LinkedIn **URL** in `basics.profiles`. **No LinkedIn scraping or LinkedIn applying** (ToS + ban risk); copy relevant facts in yourself. |
| **How will it open a website?** | Playwright opens the job URL in a per-portal persistent Chromium profile on your Mac. |
| **How will it apply?** | `apply <job_id>` dry run; `apply <job_id> --live`. Fills generated resume + cover PDFs + profile + answer bank; submits only if **all** guardrails pass; otherwise `dry_run` / `blocked` / `needs_human`. |
| **How will it generate a new resume based on requirements?** | JD is parsed; matcher finds what you satisfy vs miss; tailoring **reorders/selects/rephrases only your real facts** into a per-job resume + cover letter; nothing is invented; HTML + PDF output. |
| **How to track applications?** | Dashboard **Applications** + **Audit**; `python -m jobforge status`, `audit`; `/api/applications`, `/api/stats`, `/api/audit`; screenshots + packets in `~/.jobforge`. |
| **Multi-country?** | `--country DE`, `--location`, international boards (Personio, Recruitee), `add-url`, custom feeds, country-scoped answers (`key@DE`). |

---

## Why this shape

Big job boards (LinkedIn, Indeed, Workday) prohibit automated applications and will ban accounts. The platforms behind company career pages — **Greenhouse, Lever, Ashby, Workable, SmartRecruiters** — expose public job-board APIs, so discovery needs no login and carries no ban risk. JobForge therefore goes **ATS-first**, treats browser automation as a guarded last step, and keeps a human approval gate by default.

---

## Features

| Area | What it does |
|---|---|
| **Discovery** | Pulls live postings from Greenhouse, Lever, Ashby, Workable, SmartRecruiters public APIs. No credentials required. |
| **Matching** | Deterministic 0–100 score from required-skill coverage, preferred skills, title similarity, and seniority/experience fit — with a transparent breakdown. |
| **Tailoring** | Parses the JD, scores every fact in your profile, selects the strongest bullets per role, reorders skills, and writes a targeted summary. Optional LLM polish is fact-checked and rejected if it hallucinates. |
| **Cover letters** | Per-job letter built from your real achievements and matched requirements. |
| **Packets** | Versioned resume + cover letter as HTML and PDF, tied to a job ID, with matched/missing keyword analysis and validation issues. |
| **Executor** | Playwright fills the real application form, uploads your PDFs, answers custom questions from an answer bank, screenshots before/after, and submits only when guardrails allow. |
| **Guardrails** | Kill switch, daily cap, minimum match score, domain allowlist, approval requirement, duplicate protection, CAPTCHA/unknown-field detection → `needs_human`. |
| **Dashboard** | Local web UI for the pipeline, packet previews, approvals, settings, applications, and audit log. |
| **Security** | Credentials encrypted with a key held in the macOS Keychain (file fallback, `0600`); PII redacted before any LLM call; nothing leaves your machine except ATS/LLM requests you configure. |

---

## Architecture

```
Dashboard (vanilla JS) ──► FastAPI ──► Orchestrator (pipeline.py)
                                         │
        ┌────────────────────────────────┼────────────────────────────────┐
        ▼                                ▼                                ▼
  Discovery (ATS APIs)            Tailoring engine                  Executor (Playwright)
  greenhouse / lever /            JD parse → match → select         fill → screenshot →
  ashby / workable /              facts → summary → letter          guardrail → submit
  smartrecruiters                 → validate → HTML/PDF
        │                                │                                │
        └──────────────► SQLite (jobs, packets, applications, audit) ◄────┘
                                         │
                              Encrypted vault (~/.jobforge)
                     profile · answers · portal credentials · browser profiles
```

**Runtime state** lives in `~/.jobforge/`:

```
~/.jobforge/
├── data/jobforge.db        SQLite (WAL)
├── packets/<job>/<pkt>/    resume.html/pdf, cover_letter.html/pdf, packet.json
├── browser/<portal>/       isolated persistent Chromium profiles (login sessions)
├── secrets/<portal>.enc    Fernet-encrypted portal credentials
├── keys/master.key         fallback key if Keychain is unavailable
└── PAUSE                   kill switch
```

---

## Quickstart

Requirements: Python 3.11+, macOS/Linux, ~400 MB for Chromium.

```bash
cd ~/jobforge

# 1. Install
make install          # creates .venv and installs deps
make browsers         # playwright install chromium

# 2. Try it offline (seeds a sample profile + fake job)
.venv/bin/python -m jobforge demo

# 3. Run the dashboard
.venv/bin/python -m jobforge serve
# → http://127.0.0.1:8765

# 4. Import a job from any website
.venv/bin/python -m jobforge add-url "https://example.com/jobs/senior-engineer" --country DE
```

Then replace the sample profile with your own in the **Profile** tab (or `profile import`).

### Import your real profile

```bash
.venv/bin/python -m jobforge profile import ~/my_profile.json
```

Minimum shape (JSON Resume–style, plus `id` on every fact):

```json
{
  "basics": {
    "name": "Your Name",
    "label": "Senior Software Engineer",
    "email": "you@example.com",
    "phone": "+1 ...",
    "url": "https://github.com/you",
    "location": {"city": "San Francisco", "region": "CA", "country": "US"},
    "profiles": [{"network": "LinkedIn", "url": "https://linkedin.com/in/you"}]
  },
  "work": [
    {
      "id": "w1",
      "name": "Company",
      "position": "Senior Engineer",
      "startDate": "2022-01",
      "endDate": "",
      "highlights": [
        {
          "id": "w1_h1",
          "text": "Led migration of X to Y, reducing latency 42%.",
          "skills": ["Python", "FastAPI", "PostgreSQL"]
        }
      ]
    }
  ],
  "projects": [],
  "education": [],
  "skills": [{"name": "Languages", "keywords": ["Python", "TypeScript"]}],
  "certifications": []
}
```

Every `highlight.id` is a fact ID. The tailor can only emit facts that exist here. Keep bullets specific and quantified — the engine amplifies what is true.

---

## Commands

```bash
python -m jobforge init                     # DB + sample profile
python -m jobforge serve                    # dashboard on 127.0.0.1:8765
python -m jobforge demo                     # offline end-to-end demo

python -m jobforge discover greenhouse stripe
python -m jobforge discover lever netflix
python -m jobforge discover ashby ramp
python -m jobforge discover workable <token>
python -m jobforge discover smartrecruiters <token>
python -m jobforge discover personio personio --country DE
python -m jobforge discover recruitee vandebron --country NL
python -m jobforge discover greenhouse stripe --country US --location "New York,Remote"
python -m jobforge discover acme acme              # custom portal from portals.json
python -m jobforge discover personio personio --country DE
python -m jobforge discover recruitee vandebron --country NL
python -m jobforge discover greenhouse stripe --country US --location "New York,Remote"
python -m jobforge discover acme acme              # custom portal from portals.json

python -m jobforge add-url "https://example.com/jobs/senior-engineer" --country DE
python -m jobforge add-url "https://example.com/jobs/senior-engineer" --country DE
python -m jobforge portal list
python -m jobforge portal add acme --url https://acme.example/api/jobs \
  --kind json --company "Acme" --country DE
python -m jobforge portal remove acme
python -m jobforge portal path                      # ~/.jobforge/portals.json

python -m jobforge tailor <job_id>          # one packet
python -m jobforge tailor --top 5           # top scored jobs

python -m jobforge apply <job_id>           # dry run (fills form, no submit)
python -m jobforge apply <job_id> --live    # submit if guardrails pass
python -m jobforge apply <job_id> --live --inspect   # pause before closing browser
python -m jobforge auto --limit 5           # tailor + apply top matches
python -m jobforge auto --limit 5 --live

python -m jobforge login greenhouse         # one-time manual login, session persists
python -m jobforge answer set salary_expectation "$190,000"
python -m jobforge answer list
python -m jobforge status
python -m jobforge audit

### Smoke test script

There's a local end-to-end smoke test at `scripts/executor_smoke.py`:

```bash
.venv/bin/python scripts/executor_smoke.py       # dry run only (fills form, captures screenshots)
.venv/bin/python scripts/executor_smoke.py --live  # dry run then submit to live form
```
python -m jobforge pause                    # kill switch ON
python -m jobforge resume                   # kill switch OFF
```

---

## Guardrails (read this)

A live submit requires **all** of the following:

1. **Auto-submit enabled** (`JOBFORGE_AUTO_SUBMIT=true` or dashboard switch).
2. **Packet approved** when `require_approval` is on (default).
3. **Match score ≥ threshold** (default 55).
4. **Job URL on an allowlisted domain** (ATS domains by default).
5. **Under the daily cap** (default 10).
6. **No kill switch** (`~/.jobforge/PAUSE` absent).
7. **No duplicate submission** for that job.

If any check fails, the run is downgraded to a **dry run** or **blocked**, and the reason is recorded in the application log and audit trail. The executor also stops and asks for a human on:

- CAPTCHA / bot challenges
- Unanswered required fields
- Missing submit button
- Clicked submit but no confirmation detected
- Form not found

Every attempt writes a screenshot under `~/.jobforge/packets/<job>/<packet>/`.

---

## Security model

| Risk | Mitigation |
|---|---|
| Portal passwords | Never stored in SQLite and never sent to an LLM. Encrypted with `Fernet`; the master key lives in the macOS Keychain (fallback `keys/master.key`, mode `0600`). Browser sessions persist in per-portal profiles. |
| PII in prompts | `security.redact()` strips emails, phones, SSNs, and URLs before any external LLM call. |
| Prompt injection from job pages | Page content is never fed back into the executor as instructions; automation uses fixed selectors and typed actions only. |
| Runaway automation | Domain allowlist, daily cap, score threshold, duplicate check, per-portal lock, kill switch. |
| Credential sprawl | One encrypted file per portal under `~/.jobforge/secrets/`, `0600`. |
| LLM hallucination | Fact-locked generation + validator (`Unknown fact id`, `skills absent from profile`, changed titles/employers). |
| Data exfiltration | Loopback-only server (`127.0.0.1`), no telemetry, optional fully local Ollama. |

**LLM options**

- `none` (default): fully deterministic and offline.
- `ollama`: local model (e.g. `llama3.1`), nothing leaves the machine.
- `openai`-compatible: any endpoint; key via `JOBFORGE_LLM_API_KEY` only.

---

## How matching works

```
score = 100 × (0.55·required_coverage
             + 0.15·preferred_coverage
             + 0.15·title_similarity
             + 0.15·seniority_fit)
```

- Skills are canonicalized through a taxonomy with synonym and boundary handling (`Java` ≠ `JavaScript`, `C++`, `C#`, `Node.js` work).
- Required vs preferred is derived from JD section headings (`Requirements`, `Must have`, `Preferred`, `Nice to have`, …).
- If a JD has no detectable skills, keyword overlap is used instead.
- The dashboard and API expose the full breakdown and every matched/missing skill.

---

## ATS support

| Platform | Discovery | Form fill | Notes |
|---|---|---|---|
| Greenhouse | ✅ public API | ✅ best-effort | `boards-api.greenhouse.io` |
| Lever | ✅ public API | ✅ best-effort | `api.lever.co` |
| Ashby | ✅ public API | ✅ best-effort | `api.ashbyhq.com` |
| Workable | ✅ widget API | ✅ best-effort | description detail varies by board |
| SmartRecruiters | ✅ public API | ✅ best-effort | detail fetch per posting |
| LinkedIn / Indeed | — | — | intentionally unsupported (ToS + ban risk) |

Form selectors are deliberately defensive but **sites change**. Use `apply --inspect` (or the dashboard dry run) to review a new portal before enabling live submits. Adapters live in `jobforge/ats/` and the generic filler in `jobforge/executor.py`.

---

## Compliance & honesty

Automating applications may violate a site's terms of service, and some jurisdictions require disclosure of automated submissions. Use this on portals and accounts you own, keep a human in the loop, and verify every packet before it goes out. JobForge rejects fabricated experience by design; do not weaken that.

---

## Development

```bash
make test                            # 24 tests: parsing, matching, tailoring, guardrails, API
.venv/bin/python -m pytest -v
```

Layout:

```
jobforge/
├── config.py        paths + settings merge
├── db.py            SQLite schema and queries
├── security.py      Keychain/Fernet vault + PII redaction
├── llm.py           optional Ollama/OpenAI client
├── skills.py        skill taxonomy + boundary-aware matcher
├── jd.py            JD parsing (title, sections, years, salary, remote)
├── matcher.py       transparent scoring
├── tailoring.py     fact-locked resume + cover letter + validator
├── render.py        ATS-friendly HTML/PDF
├── discovery.py     ATS orchestration
├── ats/             per-platform public API adapters
├── guardrails.py    submit policy engine
├── executor.py      Playwright form filler + submitter
├── pipeline.py      discover → tailor → approve → apply
├── api.py           FastAPI + JSON API
├── cli.py           argparse CLI
└── sample.py        replaceable sample profile
```

---

## Roadmap

- PDF parse-back check (verify ATS text extraction of our own output).
- Per-portal adapter overrides for custom questions and multi-step forms.
- Follow-up email drafting and a weekly pipeline digest.
- SQLCipher / encrypted-volume option for the database.
- Multi-tenant mode (envelope encryption per user) if this becomes a hosted product.
- Chrome extension companion for portals that require a real logged-in browser.

---

Built to be boring where it matters: explicit facts, explicit scores, explicit gates, and an audit trail for every click.
