"""Playwright executor: opens an application form, fills it, and (optionally)
submits it. Designed to fail safe: any ambiguity becomes `needs_human`.

Persistent browser profiles live in ~/.jobforge/browser/<portal>, so a manual
login (CLI `jobforge login`) is reused on later runs.
"""
from __future__ import annotations

import contextlib
import fcntl
import re
from pathlib import Path

from .config import BROWSER_DIR, PACKETS_DIR, Settings, ensure_home, settings

OFFLINE_ERROR = (
    "Playwright is not installed. Run: pip install playwright && playwright install chromium"
)

CAPTCHA_MARKERS = ("recaptcha", "hcaptcha", "captcha", "cf-turnstile")
SUCCESS_MARKERS = (
    "thank you for applying",
    "application submitted",
    "application received",
    "we have received your application",
    "thanks for applying",
    "successfully submitted",
)


class ExecutorError(RuntimeError):
    pass


def _playwright():
    try:
        from playwright.sync_api import sync_playwright  # type: ignore

        return sync_playwright
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise ExecutorError(OFFLINE_ERROR) from exc


@contextlib.contextmanager
def _portal_lock(portal: str):
    ensure_home()
    lock_path = BROWSER_DIR / f".{portal}.lock"
    with open(lock_path, "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ExecutorError(
                f"Another JobForge run is using the '{portal}' browser profile."
            ) from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _launch(portal: str, headless: bool | None = None):
    sync_playwright = _playwright()
    cfg = settings()
    pw = sync_playwright().start()
    try:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(BROWSER_DIR / portal),
            headless=cfg.headless if headless is None else headless,
            viewport={"width": 1440, "height": 960},
            accept_downloads=True,
        )
    except Exception as exc:  # pragma: no cover
        pw.stop()
        raise ExecutorError(
            f"Could not launch Chromium ({exc}). Run: playwright install chromium"
        ) from exc
    return pw, context


def login(portal: str, url: str | None = None) -> None:
    """Open a headed browser so the user can log in once; session persists."""
    from .ats import ADAPTERS

    adapter = ADAPTERS.get(portal)
    target = url or (adapter.login_url if adapter else "")
    if not target:
        raise ExecutorError(f"No login URL for portal '{portal}'")
    with _portal_lock(portal):
        pw, context = _launch(portal, headless=False)
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(target, wait_until="domcontentloaded")
        print(f"\nLog in to {portal} in the browser window, then press Enter here…")
        try:
            input()
        finally:
            context.close()
            pw.stop()


# ------------------------------------------------------------------ helpers
def _visible(loc) -> bool:
    try:
        return loc.count() > 0 and loc.first.is_visible()
    except Exception:
        return False


def _first(page, candidates: list[tuple[str, str]]):
    for kind, value in candidates:
        try:
            if kind == "css":
                loc = page.locator(value)
            else:
                loc = page.get_by_label(re.compile(value, re.IGNORECASE))
            if _visible(loc):
                return loc.first
        except Exception:
            continue
    return None


def _fill(page, candidates: list[tuple[str, str]], value: str | None) -> bool:
    if value is None or str(value).strip() == "":
        return False
    loc = _first(page, candidates)
    if loc is None:
        return False
    try:
        loc.fill(str(value))
        return True
    except Exception:
        return False


def _set_value(loc, value: str | None) -> bool:
    """Fill an input/textarea or choose the closest option in a select."""
    if value is None or str(value).strip() == "":
        return False
    try:
        tag = loc.evaluate("el => el.tagName.toLowerCase()")
        if tag == "select":
            target = str(value).strip().lower()
            options = loc.locator("option")
            for i in range(options.count()):
                try:
                    text = (options.nth(i).inner_text() or "").strip().lower()
                except Exception:
                    continue
                if not text:
                    continue
                if target in text or text in target or (
                    target in {"yes", "no"} and text.startswith(target)
                ):
                    loc.select_option(index=i)
                    return True
            return False
        loc.fill(str(value))
        return True
    except Exception:
        return False


def _select(page, candidates: list[tuple[str, str]], value: str | None) -> bool:
    if not value:
        return False
    loc = _first(page, candidates)
    return _set_value(loc, value) if loc is not None else False


def _label_text(page, loc) -> str:
    try:
        handle = loc.element_handle()
        text = handle.evaluate(
            """el => {
                const l = el.closest('label');
                if (l) return l.innerText;
                const id = el.id;
                if (id) { const x = document.querySelector(`label[for="${id}"]`); if (x) return x.innerText; }
                return el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.name || '';
            }"""
        )
        return re.sub(r"\s+", " ", (text or "")).strip()
    except Exception:
        return ""


def _form_present(page) -> bool:
    try:
        return page.locator(
            'input[type="email"], input[name*="email" i], input[type="file"]'
        ).count() > 0
    except Exception:
        return False


def _open_form(page) -> bool:
    if _form_present(page):
        return True
    patterns = [
        r"apply for this job", r"apply now", r"apply for this position",
        r"start application", r"i'm interested", r"^apply$",
    ]
    for pattern in patterns:
        for role in ("link", "button"):
            try:
                loc = page.get_by_role(role, name=re.compile(pattern, re.IGNORECASE))
                if _visible(loc):
                    loc.first.click()
                    page.wait_for_timeout(1800)
                    if _form_present(page):
                        return True
            except Exception:
                continue
    return _form_present(page)


def _detect_captcha(page) -> bool:
    try:
        html = (page.content() or "").lower()
    except Exception:
        return False
    return any(marker in html for marker in CAPTCHA_MARKERS)


def _career_url(job: dict) -> str:
    from .ats import ADAPTERS

    adapter = ADAPTERS.get(job.get("source", ""))
    return adapter.apply_url(job) if adapter else job.get("url", "")


def _upload_resume(page, path: str | None, cover_path: str | None) -> list[str]:
    notes: list[str] = []
    if not path and not cover_path:
        return notes
    try:
        inputs = page.locator('input[type="file"]')
        count = inputs.count()
        used_cover = False
        for i in range(count):
            loc = inputs.nth(i)
            try:
                if not loc.is_visible():
                    continue
                hint = (_label_text(page, loc) + " " + (loc.get_attribute("name") or "")).lower()
                if cover_path and ("cover" in hint or "letter" in hint) and not used_cover:
                    loc.set_input_files(cover_path)
                    used_cover = True
                    notes.append("Uploaded cover letter")
                elif path and ("resume" in hint or "cv" in hint or "curriculum" in hint):
                    loc.set_input_files(path)
                    notes.append("Uploaded resume")
            except Exception as exc:
                notes.append(f"Upload failed: {exc}")
        if path and "Uploaded resume" not in notes:
            try:
                inputs.first.set_input_files(path)
                notes.append("Uploaded resume (first file field)")
            except Exception as exc:
                notes.append(f"Resume upload failed: {exc}")
    except Exception as exc:
        notes.append(f"File input error: {exc}")
    return notes


def _lookup_answer(answers: dict, key: str, country: str | None = None) -> str | None:
    """Country-scoped answers win: `work_authorization@DE` over `work_authorization`."""
    if country:
        scoped = answers.get(f"{key}@{str(country).upper()}")
        if scoped:
            return scoped
    return answers.get(key)


def _fill_standard_fields(
    page, profile: dict, packet: dict, answers: dict, country: str | None = None
) -> list[str]:
    basics = profile.get("basics", {})
    name = (basics.get("name") or "").strip()
    first, _, last = name.partition(" ")
    linkedin = ""
    for p in basics.get("profiles", []):
        if "linkedin" in (p.get("network", "") or "").lower() or "linkedin.com" in (p.get("url") or ""):
            linkedin = p.get("url", "")
            break
    filled: list[str] = []

    fields = [
        ("first name", [('css', 'input[autocomplete="given-name"]'), ('css', 'input[name*="first" i]'),
                        ('css', 'input[id*="first" i]'), ('label', r"first name")], first),
        ("last name", [('css', 'input[autocomplete="family-name"]'), ('css', 'input[name*="last" i]'),
                       ('css', 'input[id*="last" i]'), ('label', r"last name")], last),
        ("email", [('css', 'input[type="email"]'), ('css', 'input[name*="email" i]'),
                   ('label', r"e-?mail")], basics.get("email")),
        ("phone", [('css', 'input[type="tel"]'), ('css', 'input[name*="phone" i]'),
                   ('label', r"phone|mobile")], basics.get("phone")),
        ("location", [('css', 'input[name*="location" i]'), ('css', 'input[name*="city" i]'),
                      ('label', r"location|city")], _location_text(basics.get("location"))),
        ("linkedin", [('css', 'input[name*="linkedin" i]'), ('label', r"linkedin")], linkedin),
        ("website", [('css', 'input[name*="website" i]'), ('css', 'input[name*="portfolio" i]'),
                     ('label', r"website|portfolio|github")], basics.get("url")),
        ("current company", [('css', 'input[name*="company" i]'), ('label', r"current (company|employer)")],
         (profile.get("work") or [{}])[0].get("name")),
        ("authorization", [('css', 'select[name*="authoriz" i]'), ('label', r"authoriz")],
         _lookup_answer(answers, "work_authorization", country)),
        ("sponsorship", [('css', 'select[name*="sponsor" i]'), ('label', r"sponsor")],
         _lookup_answer(answers, "requires_sponsorship", country)),
    ]
    for label, candidates, value in fields:
        loc = _first(page, candidates)
        if loc is not None and _set_value(loc, value):
            filled.append(label)

    # Cover-letter textarea
    cover = _first(page, [
        ('css', 'textarea[name*="cover" i]'),
        ('css', 'textarea[id*="cover" i]'),
        ('label', r"cover letter"),
    ])
    if cover is not None:
        try:
            cover.fill(packet.get("cover_letter", "")[:6000])
            filled.append("cover letter")
        except Exception:
            pass
    return filled


def _location_text(location) -> str:
    if isinstance(location, str):
        return location
    if isinstance(location, dict):
        return ", ".join(v for v in (location.get("city"), location.get("region")) if v)
    return ""


def _answer_question(label: str, answers: dict, country: str | None = None) -> str | None:
    low = label.lower()
    mapping = [
        (("authoriz", "eligible to work", "right to work"), "work_authorization"),
        (("sponsor", "visa"), "requires_sponsorship"),
        (("salary", "compensation expectation"), "salary_expectation"),
        (("notice period", "start date", "available to start"), "notice_period"),
        (("relocat",), "willing_to_relocate"),
        (("years of experience", "years experience"), "years_experience"),
        (("how did you hear", "referral source"), "referral_source"),
        (("gender",), "eeo_gender"),
        (("race", "ethnicity"), "eeo_race"),
        (("veteran",), "eeo_veteran"),
        (("disability",), "eeo_disability"),
    ]
    for keys, answer_key in mapping:
        if any(k in low for k in keys):
            value = _lookup_answer(answers, answer_key, country)
            if value:
                return value
    return None


def _fill_custom_questions(page, answers: dict, country: str | None = None) -> list[str]:
    filled: list[str] = []
    try:
        inputs = page.locator("input:not([type=file]):not([type=hidden]), textarea")
        for i in range(min(inputs.count(), 60)):
            loc = inputs.nth(i)
            try:
                if not loc.is_visible():
                    continue
                if (loc.input_value() or "").strip():
                    continue
                label = _label_text(page, loc)
                value = _answer_question(label, answers, country)
                if value and _set_value(loc, value):
                    filled.append(f"Q: {label[:60]}")
            except Exception:
                continue
    except Exception:
        pass
    return filled


def _unknown_required(page) -> list[str]:
    missing: list[str] = []
    try:
        required = page.locator(
            'input[required], textarea[required], select[required]'
        )
        for i in range(min(required.count(), 60)):
            loc = required.nth(i)
            try:
                if not loc.is_visible():
                    continue
                tag = loc.evaluate("el => el.tagName.toLowerCase()")
                if tag == "input" and (loc.get_attribute("type") or "").lower() in {"file", "checkbox", "radio"}:
                    continue
                value = loc.input_value() if tag != "select" else loc.input_value()
                if not (value or "").strip():
                    label = _label_text(page, loc) or loc.get_attribute("name") or "unknown field"
                    missing.append(label[:80])
            except Exception:
                continue
    except Exception:
        pass
    return missing


def _click_submit(page) -> bool:
    patterns = [r"submit application", r"submit your application", r"send application",
                r"submit", r"finish"]
    for pattern in patterns:
        for role in ("button", "link"):
            try:
                loc = page.get_by_role(role, name=re.compile(pattern, re.IGNORECASE))
                if _visible(loc):
                    loc.first.click()
                    return True
            except Exception:
                continue
    try:
        btn = page.locator('form button[type="submit"]')
        if _visible(btn):
            btn.first.click()
            return True
    except Exception:
        pass
    return False


def _is_success(page) -> bool:
    try:
        body = (page.inner_text("body") or "").lower()
    except Exception:
        return False
    return any(marker in body for marker in SUCCESS_MARKERS)


def _screenshot(page, job_id: str, packet_id: str, label: str) -> str | None:
    try:
        out = PACKETS_DIR / job_id / packet_id / f"{label}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out), full_page=True)
        return str(out)
    except Exception:
        return None


# ------------------------------------------------------------------ submit
def submit_application(
    job: dict,
    packet: dict,
    profile: dict,
    answers: dict | None = None,
    dry_run: bool = True,
    inspect: bool = False,
) -> dict:
    answers = answers or {}
    portal = job.get("source", "unknown")
    country = (job.get("meta") or {}).get("country")
    url = _career_url(job)
    if not url:
        return {"status": "error", "notes": ["No application URL for this job"]}

    resume_pdf = PACKETS_DIR / job["id"] / packet["id"] / "resume.pdf"
    cover_pdf = PACKETS_DIR / job["id"] / packet["id"] / "cover_letter.pdf"

    with _portal_lock(portal):
        pw, context = _launch(portal)
        page = context.pages[0] if context.pages else context.new_page()
        notes: list[str] = []
        try:
            page.set_default_timeout(15000)
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(1500)

            if not _open_form(page):
                shot = _screenshot(page, job["id"], packet["id"], "form_missing")
                return {
                    "status": "needs_human",
                    "notes": ["Could not locate the application form automatically."],
                    "screenshot": shot,
                }

            if _detect_captcha(page):
                shot = _screenshot(page, job["id"], packet["id"], "captcha")
                return {
                    "status": "needs_human",
                    "notes": ["CAPTCHA detected — solve it manually, then retry."],
                    "screenshot": shot,
                }

            notes += _upload_resume(
                page,
                str(resume_pdf) if resume_pdf.exists() else None,
                str(cover_pdf) if cover_pdf.exists() else None,
            )
            notes += [
                "Filled " + f
                for f in _fill_standard_fields(page, profile, packet, answers, country)
            ]
            notes += _fill_custom_questions(page, answers, country)
            page.wait_for_timeout(500)

            if inspect:
                print("Review the form in the browser, then press Enter to close…")
                input()

            shot = _screenshot(page, job["id"], packet["id"], "pre_submit")

            if _detect_captcha(page):
                return {"status": "needs_human", "notes": notes + ["CAPTCHA appeared before submit."],
                        "screenshot": shot}

            missing = _unknown_required(page)
            if missing:
                return {
                    "status": "needs_human",
                    "notes": notes + ["Unanswered required fields: " + "; ".join(missing[:8])],
                    "screenshot": shot,
                }

            if dry_run:
                return {
                    "status": "dry_run",
                    "notes": notes + ["Dry run: form filled, not submitted."],
                    "screenshot": shot,
                }

            if not _click_submit(page):
                return {
                    "status": "needs_human",
                    "notes": notes + ["Could not find a submit button."],
                    "screenshot": shot,
                }

            page.wait_for_timeout(4000)
            after = _screenshot(page, job["id"], packet["id"], "post_submit")
            if _is_success(page):
                return {"status": "submitted", "notes": notes + ["Submission confirmed on page."],
                        "screenshot": after}
            return {
                "status": "needs_human",
                "notes": notes + ["Submit clicked, but no confirmation was detected."],
                "screenshot": after,
            }
        except Exception as exc:
            shot = _screenshot(page, job["id"], packet["id"], "error")
            return {"status": "error", "notes": [f"{type(exc).__name__}: {exc}"], "screenshot": shot}
        finally:
            with contextlib.suppress(Exception):
                context.close()
            with contextlib.suppress(Exception):
                pw.stop()
