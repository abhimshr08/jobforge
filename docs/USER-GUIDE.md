# JobForge User Guide — Start to Finish

> **Read this first.** JobForge is **not a public website**. It is a **local macOS application**.
> The GitHub Pages link shows the dashboard UI styling only; it has **no backend** behind it and cannot log you in,
> discover jobs, or submit applications. Everything real runs **on your own Mac**.

---

## 1. What you actually have

| Thing | What it is |
|---|---|
| **Repo** | `https://github.com/abhimshr08/jobforge` (your source code + README + this guide) |
| **GitHub Pages** | `https://abhimshr08.github.io/jobforge/` — **static preview of the UI** only; buttons won't work there |
| **Real app** | **Local dashboard** at `http://127.0.0.1:8765` once you run the Python server on your Mac |
| **Data** | `~/.jobforge/` on your Mac (SQLite DB, secrets, packets, browser profiles, screenshots) — **nothing is hosted anywhere** |

---

## 2. Launch it on your Mac (every time)

```bash
cd ~/jobforge                     # or wherever you cloned it

# --- one-time setup ---
make install                      # creates .venv, installs Python deps
make browsers                     # installs Playwright Chromium
.venv/bin/python -m jobforge init # creates DB + sample profile

# --- run it (every time) ---
.venv/bin/python -m jobforge serve
# → open http://127.0.0.1:8765 in Chrome/Safari/Firefox on your Mac
```

If `make` isn't available, run `pip install -e .`, `python -m playwright install`, then `python -m jobforge serve`.

You must leave that terminal process running while you use the dashboard.

---

## 3. Creating your profile — which file to upload

### Accepted format
You upload **one JSON file** in **JSON Resume** style, plus an `id` on **every fact**.
**Not** a PDF. **Not** a DOCX. **Not** a LinkedIn PDF export. **Not** a plain-text resume.
No uploaded *resume* file is read; instead you upload *facts*. JobForge itself **generates** per-job resume PDFs.

```bash
.venv/bin/python -m jobforge profile seed > my_profile.json   # prints a full working example
# edit my_profile.json with your real facts…
.venv/bin/python -m jobforge profile import ~/my_profile.json # load it
```
Or use the **Profile** tab in the dashboard. Or `PUT /api/profile`.

### What's inside

```json
{
  "basics": {
    "name": "Your Name",
    "label": "Senior Backend Engineer",
    "email": "you@example.com",
    "phone": "+1-555-0100",
    "url": "https://github.com/you",
    "location": {"city": "Berlin", "region": "BE", "country": "DE"},
    "profiles": [
      {"network": "LinkedIn", "username": "you", "url": "https://linkedin.com/in/you"},
      {"network": "GitHub", "username": "you", "url": "https://github.com/you"}
    ],
    "summary": "Your real one-paragraph summary."
  },
  "work": [
    {"id": "w1", "name": "Acme GmbH", "position": "Senior Engineer",
     "startDate": "2022-01", "endDate": "", "location": "Berlin, DE",
     "highlights": [
        {"id": "w1_h1",
         "text": "Led migration of a monolith to microservices, cutting p95 latency 42%.",
         "skills": ["Python", "FastAPI", "PostgreSQL"]}
     ]}
  ],
  "projects": [],
  "education": [],
  "skills": [{"name": "Languages", "keywords": ["Python", "Go", "TypeScript"]}],
  "certifications": []
}
```

### The golden rule
Every `id` (`w1`, `w1_h1`, …) is a **fact ID**. Generated resumes **can only use facts that exist here**.
- It may **reorder**, **re-emphasize**, **rephrase**, **select** real content.
- It may **never invent** experience, employers, titles, dates, metrics, or skills.
- If a JD asks for something you don't have, it shows up under **missing keywords**, not fabricated bullets.
- **Better profile = better output.** Specific, quantified, true bullets win. Keep bullets short, concrete, and tagged with real `skills`.

### Your LinkedIn profile
- Add your LinkedIn URL in `basics.profiles`, network `"LinkedIn"`. That's all JobForge needs from it.
- **JobForge cannot scrape, read, or log into LinkedIn.** LinkedIn automation (both reading profile data and
  applying to LinkedIn jobs) is **intentionally unsupported** because it violates LinkedIn's terms and risks your account being banned.
- The app will **not** fill gaps from your LinkedIn page. Copy relevant experience, skills, and achievements into the
  profile facts yourself. If you want, export your data from LinkedIn (LinkedIn → Settings → Data Privacy → Get a copy
  of your data) and convert it into the JSON shape above, then `profile import`. There is **no built-in LinkedIn parser**.

---

## 4. Finding jobs — which websites work

JobForge goes **ATS-first**: it uses **public** APIs on company career boards; no login, no ban risk.

### Built-in discovery sources

| Source | Flag name | What you give it | Notes |
|---|---|---|---|
| Greenhouse | `greenhouse` | board token (e.g. `stripe`, `figma`) | `boards-api.greenhouse.io` |
| Lever | `lever` | board token (e.g. `netflix`) | `api.lever.co` |
| Ashby | `ashby` | board token (e.g. `ramp`) | `api.ashbyhq.com` |
| Workable | `workable` | board token | widget API; detail varies |
| SmartRecruiters | `smartrecruiters` | company ID/token | per-posting detail fetch |
| Personio | `personio` | board token (e.g. `personio`) | public XML; Germany/DACH |
| Recruitee | `recruitee` | company subdomain (e.g. `vandebron`) | `/api/offers`, EU-heavy |

```bash
python -m jobforge discover greenhouse stripe
python -m jobforge discover personio personio --country DE
python -m jobforge discover recruitee vandebron --country NL
python -m jobforge discover greenhouse stripe --country US --location "New York,Remote"
```
Same options exist in the dashboard **Discover** panel (source, token, company, location, country).

### Filters
- `--country DE`, `NL`, `GB`, `US`, `FR`, `ES`, `CA`, `AU`, `IN`, `SG`, `AE`, … (ISO code or country name)
- `--location "Berlin,Remote"` (comma-separated match against location/title text)
- Location and country filters run **before** scoring; `filtered_out` tells you what got removed.

### Import a job from any website
```bash
python -m jobforge add-url "https://example.com/jobs/senior-engineer" --country DE
```
**Import URL** in the dashboard does the same. The scraper tries:
1. Schema.org `JobPosting` JSON-LD,
2. `og:title` / `og:site_name` / `description` meta tags,
3. HTML `<title>`, and sensible title cleanup (strips `| Jobs at Acme`, `- Careers`, etc.),
4. Sensible `company` extraction from page title, hiring org, or hostname,
5. Location/country detection when present in `jobLocation`; `--country` overrides.

**What will NOT work:**
- LinkedIn, Indeed, Glassdoor, ZipRecruiter job pages (ToS + ban risk; no scraping).
- Pages that require login, CAPTCHA, or render content only after complex interaction.
- Workday/iCIMS/Oracle/Taleo style enterprise portals unless you add a **custom feed** (below).
- "Any website" means **attempt** extraction; if no JD text is found, output is sparse, and matching/tailoring quality drops.
- **Scraped job pages are only reading**, which doesn't mean *applying* will work on that portal.

### Custom portals (add your own website/feed)
If a site has a public JSON or RSS/Atom feed, wire it up:

```bash
python -m jobforge portal list
python -m jobforge portal add acme \
  --url https://acme.example/api/jobs \
  --kind json \
  --company "Acme" \
  --country DE
python -m jobforge discover acme acme --country DE
```

Custom portals are stored in `~/.jobforge/portals.json`. For field mapping, edit that file (or the `portal add`
`--fields '{"title":"name","url":"link","location":"city.name"}'` JSON flag) to map your feed's keys.
`kind` can be `json`, `rss`, or `atom`. `list_key` can point to a nested list (`data.jobs`).
No scraping behind login walls; no arbitrary page scraping — `add-url` handles single pages, `portal` handles feeds.

---

## 5. How matching and per-job tailoring work

### What's extracted from a JD
- Title, company, location, remote flag, employment type, salary if present,
- **Required** skills, **preferred** skills (from section headings like Requirements / Must have / Preferred / Nice to have…),
- Canonicalized skills (aliases/synonyms; `Java` ≠ `JavaScript`; `C++`, `C#`, `Node.js` handled),
- Seniority + years-of-experience hints, keywords.

### Score (0–100)
```
score = 100 × (0.55 · required_coverage
             + 0.15 · preferred_coverage
             + 0.15 · title_similarity
             + 0.15 · seniority_fit)
```
Full breakdown + matched/missing skills shown. Default `min_match_score` is 55 (guardrails); you can filter the pipeline.

### Generate a tailored packet
```bash
python -m jobforge tailor <job_id>      # one job
python -m jobforge tailor --top 5       # top scored jobs
```
Per job you get a **versioned packet**:

| Output | What it is |
|---|---|
| **Fact-locked resume** | Reorders/selects your facts, rewrites `basics.summary`, reorders `skills`, picks strongest bullets per role; every bullet retains `fact_id` back to your profile |
| **Cover letter** | Per-job letter from your real achievements + matched requirements |
| **Match analysis** | Required/preferred matched + missing keywords |
| **Validation issues** | Anything the validator would reject (unknown fact ids, changed titles/employers, skills absent from profile…); must be empty before submission |
| **Formats** | HTML + **PDF** (Chromium rendering), ATS-friendly |

Downloads (local server):
```
/api/packets/{packet_id}/resume        HTML
/api/packets/{packet_id}/cover         HTML
/api/packets/{packet_id}/resume.pdf    PDF
/api/packets/{packet_id}/cover.pdf     PDF
```
Dashboard drawer has **Resume PDF** / **Cover PDF** buttons. Re-tailor with `force=true`.

**What "rephrase" does NOT mean:** it can't sharpen a weak fact into a stronger claim than your `text`, can't add a
metric that isn't in your facts, can't move skills into yours if absent. Real discovery → tailoring accuracy comes from
filling your profile with **specific, quantified, true** achievements.

---

## 6. Applying — exactly what happens

### Modes
```bash
python -m jobforge apply <job_id>            # DRY RUN: fills the form, uploads PDFs, screenshots; DOES NOT submit
python -m jobforge apply <job_id> --live     # tries real submit IF guardrails allow
python -m jobforge apply <job_id> --live --inspect   # pause before closing browser for inspection
python -m jobforge auto --limit 5            # tailor + dry-run top matches
python -m jobforge auto --limit 5 --live     # tailor + submit top matches IF guardrails allow
```
Dashboard drawer has **Dry-run apply** / **Live apply**.

### What the executor does (Playwright + Chromium)
1. Loads per-portal persistent browser profile `~/.jobforge/browser/<portal>/`.
2. Opens the job/application URL.
3. Finds the form (clicks "Apply"/"Greenhouse Apply"/similar when present).
4. Fills contact basics: first/last name, email, phone, location, LinkedIn, GitHub/portfolio/website.
5. Uploads generated **resume.pdf** + **cover_letter.pdf**.
6. Answers custom questions from your **answer bank** (`answers`):
   `python -m jobforge answer set work_authorization "Citizen, no sponsorship"`, `answer list`.
   Country-specific answers like `work_authorization@DE` override generic `work_authorization` when `job.meta.country == DE`.
7. Screenshots under `~/.jobforge/packets/<job>/<packet>/`: `pre_submit.png`, `post_submit.png`,
   `form_missing.png`, `captcha.png`, `error.png`.
8. On `--live`, clicks **submit** only when guardrails return `mode="live"`, then waits for confirmation;
   otherwise result is `dry_run`, `blocked`, `needs_human`, or `error` with notes.

### Hard guardrails for live submission (ALL required)

1. `live_requested=true` for `apply` (or `auto`), **and**
2. **Auto-submit** enabled (`JOBFORGE_AUTO_SUBMIT=true` or dashboard/`auto_submit`); if off → **dry run**.

**Conditions that block a live submit but still allow a dry run** (checked for `live_requested`; `blocked` if live, else `dry_run`):

3. **Packet approved** when `require_approval` (default) — approve in dashboard or `POST /api/packets/{id}/approve`.
4. **Match score ≥ threshold** (default 55; `min_match_score`).
5. **Job URL on allowlisted domain** — ATS domains by default; custom portals need domain added; `allowed_domains`.

**Hard blockers — stop *any* run, including dry run** (`mode=blocked`):

6. **Kill switch off** (`~/.jobforge/PAUSE` absent; `python -m jobforge pause`; `resume` restarts).
7. **No duplicate** application for that job (job `applied`/`submitted`; `apply` returns `blocked: Job already submitted.`).
8. **Under daily cap** (`daily_cap`, default ~10; `applied_today` counts `submitted` applications today; dashboard may
   show a different saved value like 8 in demo settings).

**Executor-level stops** (form reached but can't proceed safely; `needs_human` unless `error`):

9. **No CAPTCHA / bot challenge**, no unanswered required fields, no missing submit button, login wall, session expired,
   uncertain confirmation, unknown portal/form structure. Results `needs_human`; `error` for hard failures; `blocked`
   for guardrail `blocked`. All reasons recorded in `applications` + `audit`.

Stop anything: `python -m jobforge pause`.

### What it will NOT do
- Invent facts; it only uses your profile + answer bank.
- Bypass CAPTCHA, bot checks, login walls, or account creation; it **stops for you**.
- Apply to LinkedIn, Indeed, Workday/iCIMS login-wall portals, or arbitrary form pages on disallowlisted domains.
- Click "submit" when uncertain; it prefers `needs_human`.
- Guarantee portal form selectors; **sites change**. Always **dry-run a new portal**; inspect screenshots; add
  selectors / per-portal logic if needed; check `apply --inspect`.

### Why is it not allowing me to log in?

**Short answer: there is no JobForge login.** It's local, single-user. The GitHub Pages page has no backend, so
nothing there can log in. What's actually happening:

1. **App login** — none required; open `http://127.0.0.1:8799` on your Mac (or `8765`) after `python -m jobforge serve`.
2. **Portal login** — `python -m jobforge login greenhouse` (or `lever`, `ashby`, `workable`, `smartrecruiters`,
   any name, `--url https://…`) opens a **headed browser** at the portal's login page; **you** log in manually once;
   session cookies persist in `~/.jobforge/browser/<portal>/`. Next runs reuse it. Press Enter in terminal when done.
3. **Stored portal passwords** — security model supports **Fernet-encrypted** `~/.jobforge/secrets/<portal>.enc`
   (`store_credential()` / `load_credential()` in `jobforge/security.py`); master key in **macOS Keychain**
   (`service=jobforge`, `account=master-key`, fallback `~/.jobforge/keys/master.key` `0600`); never in SQLite; never sent
   to any LLM. **However**, no CLI command populates it, and the executor **does not auto-fill** logins from vault in the
   current MVP; use `login` + persistent browser session instead.
4. **PII** — `security.redact()` strips emails, phones, SSNs, URLs before any external LLM call; provider defaults to `none`.
5. **Site rejected your login** — perhaps 2FA, CAPTCHA, account creation, session expiry; complete it manually in the
   headed browser via `python -m jobforge login <portal>`, then retry `apply`. Unknown required fields → `needs_human`.
6. **Site blocks automation** — `needs_human`. No workaround in JobForge; apply manually or build a custom adapter.

---

## 7. Tracking applications

### Dashboard
- **Jobs** view: pipeline table, match score, role, company, location, status; click any row → drawer with packet
  (resume + cover preview, match analysis, validation issues, PDFs, screenshots, Apply / Re-tailor / Approve).
- **Applications** view: attempt history + status + notes + screenshots + packet links.
- **Profile** view: edit your master profile.
- **Settings**: `require_approval`, `auto_submit`, `min_match_score`, `daily_cap`, `allowed_domains`, kill switch status,
  LLM provider (`none`/`ollama`/OpenAI-compatible); `llm_model`; etc.
- **Audit**: recent `audit` log (`profile_saved`, `discover`, `import_url`, `apply_*`, `apply_blocked`, `executor_error`, …).

### CLI
```bash
python -m jobforge status      # counts: jobs, packets, applied today vs cap, applications by status, kill switch
python -m jobforge audit       # recent audit log
python -m jobforge profile show
python -m jobforge answer list
python -m jobforge pause / resume
```

### API
```
GET  /api/stats          totals, applications_by_status, applied_today, daily cap, paused, settings
GET  /api/jobs           pipeline jobs + match scores + status
GET  /api/jobs/{id}      job + packet
GET  /api/applications   attempts + status + screenshots + detail
GET  /api/audit          audit trail
GET  /api/packets/{pid}  packet
POST /api/packets/{pid}/approve
GET  /api/packets/{pid}/resume.pdf  /cover.pdf
```

### On disk (`~/.jobforge`)
```
data/jobforge.db         SQLite (WAL): profile, jobs, packets, applications, answers, audit, settings
packets/<job>/<pkt>/     resume.html/pdf, cover_letter.html/pdf, screenshots pre_submit/post_submit/form_missing/captcha/error...
secrets/<portal>.enc     Fernet-encrypted portal credentials
browser/<portal>/        persistent Playwright profile + login sessions
keys/master.key          fallback master key if Keychain unavailable (0600)
logs/  PAUSE             kill switch file
portals.json             custom JSON/RSS feeds
```

### What "tracked" means
Every `apply` attempt writes an `applications` row + `audit` event + screenshots + packet ID + job ID + portal +
result + notes. 

- **Job status**: `new → tailored → applied`. (`applied` is set when executor returns `submitted`. `apply` saves an
  `applications` row with `blocked`; executor `applications.status` holds `dry_run` / `submitted` / `needs_human` / `error`.)
- **Packet status**: `approved` flag on the packet (set by `approve`); not a separate job status. Versions per re-tailor.
- **Duplicate check** consults prior applications + job status (`applied`/`submitted`); **applied_today** counts
  `applications` with `status=submitted` created today; `applied_today` + `daily_cap` throttle; hard `blocked` returns
  still write `applications` + audit. Screenshots per attempt; packets versioned per re-tailor.

---

## 8. Fastest honest first session

1. `cd ~/jobforge && make install && make browsers`
2. `.venv/bin/python -m jobforge profile seed > my_profile.json`
3. Edit `my_profile.json`, replace sample facts; add your LinkedIn URL in `basics.profiles`.
4. `.venv/bin/python -m jobforge profile import ~/my_profile.json`
5. `.venv/bin/python -m jobforge serve` → open `http://127.0.0.1:8765`
6. Discover: `personio personio --country DE` **or** `greenhouse stripe` **or** paste any job URL.
7. Pick a real match, **Re-tailor**, read resume + cover + match analysis + validation; **Approve**.
8. **Dry-run apply**; read screenshot + notes + what couldn't be filled.
9. Only if you trust it: enable `auto_submit`, satisfy guardrails, then **Live apply** (or `apply --live`).
10. **Track** in Applications + Audit + `~/.jobforge/packets/`. **Pause** anytime: `python -m jobforge pause`.

---

## 9. Security reminders

- Local-first; loopback-only server; no telemetry; you control where anything leaves your machine (ATS APIs; optional LLM).
- Credentials **Fernet-encrypted**; key in **macOS Keychain** (file `0600` fallback); portal sessions in per-portal
  browser profiles; nothing secret in SQLite; PII redacted before LLM; provider `none` by default or local **Ollama**.
- Fact-locked tailoring **cannot fabricate** experience; `needs_human` over risky actions; kill switch; daily cap;
  domain allowlist; duplicate check; min score; approval gate; CAPTCHA stop; audit trail.
- **Automated applications can still violate a site's terms of service**; some jurisdictions require disclosure of
  automated submissions. Keep human review on; use on portals and accounts you're allowed to use; verify every packet.

---

## 10. Troubleshooting your exact errors

| Symptom | Cause | Fix |
|---|---|---|
| GitHub Pages shows plain text, buttons don't work, can't log in | Static hosting; no backend. CSS/JS paths on Pages fixed; API calls 404 | Run locally at `http://127.0.0.1:8765` |
| `Unknown source 'personio'` | Old server code restored; adapters not registered | `git checkout b65e0d0 -- jobforge/`, restart `python -m jobforge serve` |
| `profile import` fails | File isn't JSON; missing `id` on facts; missing `basics` | `profile seed > my_profile.json`, edit, import |
| Discover `found=0`, `filtered_out=N` | Country/location filter too narrow; board doesn't match skills; empty JD | Broaden `--country`/`--location`; check token; min score applies *after* filters |
| Discover returns error | Wrong board token; feed requires auth; site blocks; custom portal URL wrong | Verify public URL; `portal list`; `kind`/`fields`; `add-url` for single pages |
| `validation issues` non-empty | Tailoring can't verify facts; profile facts missing/thin; fact IDs unknown | Fix profile facts + `skills`; re-tailor `force=true` |
| `dry run` only; won't submit | `auto_submit=false`, approval missing, score low, cap reached, domain not allowlisted, `PAUSE`, duplicate, `needs_human` | Read `reasons`/`notes`; `status`; `pause` check; approve; adjust settings; dry-run inspect |
| `needs_human` | CAPTCHA, login, 2FA, unknown required field, missing submit, uncertain confirmation | Open screenshot; log in via `python -m jobforge login <portal>`; answer bank; fill remaining; retry; add selector |
| PDF render failed | Chromium not installed or renderer issue | `python -m playwright install` (or `make browsers`); check `render.html_to_pdf` |
| `apply` 500 / can't reach API | Server not running; wrong port; backend missing (GitHub Pages); profile missing | `python -m jobforge serve`; `python -m jobforge init`; `profile import` |
