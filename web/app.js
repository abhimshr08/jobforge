/* JobForge dashboard — vanilla JS, no build step. */
const state = {
  jobs: [],
  stats: null,
  settings: null,
  paused: false,
  currentJob: null,
  packet: null,
  view: "jobs",
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function api(path, opts = {}) {
  const config = { headers: { "Content-Type": "application/json" }, ...opts };
  if (config.body && typeof config.body !== "string") config.body = JSON.stringify(config.body);
  const res = await fetch(path, config);
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
  if (!res.ok) throw new Error(data?.detail || data?.error || res.statusText);
  return data;
}

let toastTimer = null;
function toast(message, kind = "") {
  const el = $("#toast");
  el.textContent = message;
  el.className = `toast ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 5200);
}

const money = (n) => (n === null || n === undefined ? "—" : Number(n).toFixed(n % 1 ? 1 : 0));

/* ------------------------------------------------------------------ nav */
function setView(view) {
  state.view = view;
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $$(".view").forEach((v) => v.classList.toggle("hidden", v.id !== `view-${view}`));
  const titles = {
    jobs: ["Jobs", "Discover roles, tailor a fact-locked resume, then apply."],
    applications: ["Applications", "A complete log of every dry run, block, and submission."],
    profile: ["Profile", "Your master resume and the facts the tailor may use."],
    settings: ["Settings", "Guardrails, model routing, and the audit trail."],
  };
  $("#view-title").textContent = titles[view][0];
  $("#view-sub").textContent = titles[view][1];
  if (view === "applications") loadApplications();
  if (view === "profile") loadProfile();
  if (view === "settings") loadSettings();
}

/* ------------------------------------------------------------------ data */
async function refresh() {
  try {
    const [statsRes, jobsRes] = await Promise.all([api("/api/stats"), api("/api/jobs")]);
    state.stats = statsRes.stats;
    state.settings = statsRes.settings;
    state.paused = Boolean(statsRes.paused);
    state.jobs = jobsRes.jobs;
    renderStats();
    renderJobs();
    renderModePill();
  } catch (err) {
    toast(`Could not load data: ${err.message}`, "bad");
  }
}

function renderModePill() {
  const pill = $("#mode-pill");
  if (!state.settings) return;
  if (state.paused) {
    pill.textContent = "Paused — kill switch on";
    pill.className = "mode-pill warn";
    return;
  }
  const live = state.settings.auto_submit;
  const approval = state.settings.require_approval ? "approval required" : "no approval";
  pill.textContent = live ? `Auto-submit ON · ${approval}` : `Auto-submit OFF · ${approval}`;
  pill.className = `mode-pill${live ? "" : " warn"}`;
}

function renderStats() {
  const s = state.stats || {};
  const byStatus = s.jobs_by_status || {};
  const apps = s.applications_by_status || {};
  const cards = [
    ["Jobs discovered", s.jobs_total ?? 0, ""],
    ["Tailored packets", s.packets_total ?? 0, ""],
    ["Submitted today", s.applied_today ?? 0, `/ ${state.settings?.daily_cap ?? "?"} cap`],
    ["Total submitted", apps.submitted ?? 0, ""],
  ];
  $("#stats").innerHTML = cards
    .map(([k, v, suffix]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v} <small>${suffix}</small></div></div>`)
    .join("");
}

function filteredJobs() {
  const q = ($("#job-search").value || "").toLowerCase();
  const status = $("#job-status").value;
  return state.jobs.filter((j) => {
    if (status && j.status !== status) return false;
    if (!q) return true;
    return `${j.title} ${j.company}`.toLowerCase().includes(q);
  });
}

function renderJobs() {
  const jobs = filteredJobs();
  const tbody = $("#jobs-table tbody");
  $("#jobs-empty").classList.toggle("hidden", jobs.length > 0);
  tbody.innerHTML = jobs
    .map((job) => {
      const score = Math.round(job.match_score || 0);
      const cls = score >= 70 ? "hot" : score < 45 ? "cold" : "";
      return `<tr data-id="${job.id}">
        <td class="num"><span class="score ${cls}">${score}</span></td>
        <td><strong>${esc(job.title)}</strong><div class="muted">${esc(job.source)}${job.remote ? " · remote" : ""}</div></td>
        <td>${esc(job.company)}</td>
        <td class="muted">${esc(job.location || "—")}</td>
        <td><span class="pill ${esc(job.status)}">${esc(job.status)}</span></td>
        <td class="right"><button class="btn sm ghost" data-action="tailor" data-id="${job.id}">Tailor</button></td>
      </tr>`;
    })
    .join("");
}

function renderApplications(apps) {
  const tbody = $("#apps-table tbody");
  $("#apps-empty").classList.toggle("hidden", apps.length > 0);
  tbody.innerHTML = apps
    .map((app) => {
      const notes = (app.detail?.notes || app.detail?.reasons || [])[0] || "";
      return `<tr>
        <td class="muted">${esc((app.created_at || "").replace("T", " ").slice(0, 16))}</td>
        <td><strong>${esc(app.title)}</strong></td>
        <td>${esc(app.company)}</td>
        <td class="muted">${esc(app.portal || "—")}</td>
        <td><span class="pill ${esc(app.status)}">${esc(app.status)}</span></td>
        <td class="muted">${esc(notes).slice(0, 90)}</td>
      </tr>`;
    })
    .join("");
}

async function loadApplications() {
  try {
    const { applications } = await api("/api/applications");
    renderApplications(applications);
  } catch (err) { toast(err.message, "bad"); }
}

/* ------------------------------------------------------------------ discover */
async function discover() {
  let source = $("#discover-source").value;
  const token = $("#discover-token").value.trim();
  const company = $("#discover-company").value.trim();
  const location = $("#discover-location").value.trim();
  const country = $("#discover-country").value.trim();
  if (source === "__custom__") {
    if (!token) return toast("Enter your custom portal name.", "bad");
    source = token;
  } else if (!token) {
    return toast("Enter a board token first.", "bad");
  }
  const btn = $("#discover-btn");
  btn.disabled = true;
  btn.textContent = "Discovering…";
  try {
    const result = await api("/api/discover", {
      method: "POST",
      body: { source, token, company: company || null, location: location || null, country: country || null },
    });
    const top = (result.top || []).slice(0, 3)
      .map((j) => `${esc(j.title)} (${Math.round(j.match_score)})`)
      .join(" · ");
    const filters = [location ? `location “${location}”` : "", country ? `country ${country}` : ""].filter(Boolean);
    $("#discover-result").innerHTML =
      `Found <strong>${result.found}</strong> matching jobs from <strong>${esc(source)}/${esc(token)}</strong>` +
      (result.filtered_out ? ` · ${result.filtered_out} filtered out` : "") +
      (filters.length ? ` · ${filters.join(" · ")}` : "") +
      (result.above_threshold !== null ? ` · <strong>${result.above_threshold}</strong> above threshold` : "") +
      (top ? `<br>Top: ${top}` : "");
    toast(`Discovered ${result.found} jobs.`, "good");
    await refresh();
  } catch (err) {
    toast(err.message, "bad");
  } finally {
    btn.disabled = false;
    btn.textContent = "Discover";
  }
}

async function importUrl() {
  const url = $("#import-url").value.trim();
  const country = $("#discover-country").value.trim();
  if (!url.startsWith("http")) return toast("Paste a full job URL (https://…).", "bad");
  const btn = $("#import-btn");
  btn.disabled = true;
  btn.textContent = "Importing…";
  try {
    const result = await api("/api/jobs/import", {
      method: "POST",
      body: { url, country: country || null },
    });
    toast(`Imported: ${result.job.title} — score ${Math.round(result.match_score)}`, "good");
    $("#import-url").value = "";
    await refresh();
    await openJob(result.job.id);
  } catch (err) {
    toast(err.message, "bad");
  } finally {
    btn.disabled = false;
    btn.textContent = "Import URL";
  }
}

/* ------------------------------------------------------------------ drawer */
function openDrawer() {
  $("#drawer").classList.remove("hidden");
  $("#drawer-backdrop").classList.remove("hidden");
}
function closeDrawer() {
  $("#drawer").classList.add("hidden");
  $("#drawer-backdrop").classList.add("hidden");
  state.currentJob = null;
  state.packet = null;
}

async function openJob(id) {
  try {
    const { job, packet } = await api(`/api/jobs/${id}`);
    state.currentJob = job;
    state.packet = packet;
    renderDrawer();
    setDrawerTab("resume");
    openDrawer();
  } catch (err) { toast(err.message, "bad"); }
}

function renderDrawer() {
  const job = state.currentJob;
  const packet = state.packet;
  if (!job) return;
  $("#drawer-title").textContent = job.title || "Untitled role";
  $("#drawer-company").textContent = [job.company, job.location, job.salary].filter(Boolean).join(" · ") || job.source;

  const score = Math.round(job.match_score || packet?.match_score || 0);
  const chips = [
    `<span class="chip ${score >= 70 ? "good" : ""}">match ${score}</span>`,
    `<span class="chip">${esc(job.source)}</span>`,
    job.remote ? `<span class="chip">remote</span>` : "",
    `<span class="chip">${esc(job.status)}</span>`,
    packet ? `<span class="chip ${packet.approved ? "good" : "bad"}">${packet.approved ? "approved" : "not approved"}</span>` : "",
    packet?.issues?.length ? `<span class="chip bad">${packet.issues.length} issue(s)</span>` : "",
  ].filter(Boolean);
  $("#drawer-chips").innerHTML = chips.join("");

  const actions = [];
  if (!packet) {
    actions.push(`<button class="btn primary" data-action="tailor" data-id="${job.id}">Tailor resume</button>`);
  } else {
    actions.push(`<button class="btn ghost" data-action="tailor" data-id="${job.id}">Re-tailor</button>`);
    if (!packet.approved) actions.push(`<button class="btn good" data-action="approve" data-id="${packet.id}">Approve packet</button>`);
    actions.push(`<button class="btn" data-action="dry" data-id="${job.id}">Dry-run apply</button>`);
    actions.push(`<button class="btn danger" data-action="live" data-id="${job.id}">Live apply</button>`);
    actions.push(`<a class="btn ghost" target="_blank" href="/api/packets/${packet.id}/resume.pdf">Resume PDF</a>`);
    actions.push(`<a class="btn ghost" target="_blank" href="/api/packets/${packet.id}/cover.pdf">Cover PDF</a>`);
  }
  $("#drawer-actions").innerHTML = actions.join("");

  if (packet) {
    const m = packet.match || {};
    const kw = packet.keywords || {};
    const issues = (packet.issues || []).length
      ? `<div class="issues">${packet.issues.map(esc).join("<br>")}</div>` : "";
    $("#drawer-match").innerHTML = `${issues}
      <div class="match-line">
        <span>Required coverage <b>${Math.round((m.required_coverage || 0) * 100)}%</b></span>
        <span>Preferred <b>${Math.round((m.preferred_coverage || 0) * 100)}%</b></span>
        <span>Title fit <b>${Math.round((m.title_similarity || 0) * 100)}%</b></span>
        <span>Seniority fit <b>${Math.round((m.seniority_fit || 0) * 100)}%</b></span>
      </div>
      <div class="chip-row">
        ${(kw.matched_required || []).map((s) => `<span class="chip good">${esc(s)}</span>`).join("")}
        ${(kw.missing_required || []).map((s) => `<span class="chip bad">missing: ${esc(s)}</span>`).join("")}
      </div>`;
    const bust = encodeURIComponent(packet.created_at || "");
    $("#tab-resume").innerHTML = `<iframe src="/api/packets/${packet.id}/resume?v=${bust}" title="Tailored resume"></iframe>`;
    $("#tab-cover").innerHTML = `<iframe src="/api/packets/${packet.id}/cover?v=${bust}" title="Cover letter"></iframe>`;
  } else {
    $("#drawer-match").innerHTML = "";
    $("#tab-resume").innerHTML = `<div class="empty">Tailor this job to generate a resume.</div>`;
    $("#tab-cover").innerHTML = `<div class="empty">No cover letter yet.</div>`;
  }
  $("#tab-job").innerHTML = `<div class="job-desc">${esc(job.description || "No description stored.")}</div>`;
  $("#drawer-foot").innerHTML = packet
    ? `Packet <code>${esc(packet.id)}</code> · ${packet.fact_ids?.length || 0} source facts · generated ${esc((packet.created_at || "").replace("T", " ").slice(0, 16))}`
    : "No packet generated yet.";
}

function setDrawerTab(tab) {
  $$("#packet-tabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  ["resume", "cover", "job"].forEach((t) => $(`#tab-${t}`).classList.toggle("hidden", t !== tab));
}

/* ------------------------------------------------------------------ actions */
async function tailor(id) {
  toast("Tailoring…");
  try {
    const { packet } = await api(`/api/jobs/${id}/tailor`, { method: "POST", body: { force: true } });
    toast(`Packet ready · score ${Math.round(packet.match_score)}`, "good");
    await refresh();
    const job = state.jobs.find((j) => j.id === id);
    if (job) {
      state.currentJob = job;
      state.packet = packet;
      renderDrawer();
      setDrawerTab("resume");
      openDrawer();
    }
  } catch (err) { toast(err.message, "bad"); }
}

async function approve(packetId) {
  try {
    await api(`/api/packets/${packetId}/approve`, { method: "POST" });
    toast("Packet approved.", "good");
    const job = state.currentJob;
    if (job) await openJob(job.id);
  } catch (err) { toast(err.message, "bad"); }
}

async function applyJob(id, live) {
  if (live && !confirm("Submit this application for real? This fills and submits the live form.")) return;
  toast(live ? "Submitting (live)…" : "Filling form (dry run)…");
  try {
    const { result } = await api(`/api/jobs/${id}/apply`, { method: "POST", body: { live } });
    toast(`${result.status}: ${(result.notes || []).slice(1).join(" · ") || result.status}`, result.status === "submitted" ? "good" : "bad");
    await refresh();
    await openJob(id);
    if (state.view === "applications") loadApplications();
  } catch (err) { toast(err.message, "bad"); }
}

/* ------------------------------------------------------------------ profile */
async function loadProfile() {
  try {
    const { profile } = await api("/api/profile");
    $("#profile-json").value = profile ? JSON.stringify(profile, null, 2) : "";
    $("#profile-msg").textContent = profile ? "" : "No profile yet. Load the sample to see the schema.";
  } catch (err) { toast(err.message, "bad"); }
}

async function saveProfile() {
  const msg = $("#profile-msg");
  try {
    const profile = JSON.parse($("#profile-json").value);
    await api("/api/profile", { method: "PUT", body: profile });
    msg.textContent = "Saved.";
    msg.className = "inline-msg";
    toast("Profile saved.", "good");
  } catch (err) {
    msg.textContent = `Not saved: ${err.message}`;
    msg.className = "inline-msg bad";
  }
}

async function seedProfile() {
  try {
    await api("/api/profile/seed", { method: "POST" });
    await loadProfile();
    toast("Sample profile loaded. Replace it with your own facts.", "good");
  } catch (err) { toast(err.message, "bad"); }
}

/* ------------------------------------------------------------------ settings */
async function loadSettings() {
  try {
    const { settings } = await api("/api/settings");
    state.settings = settings;
    $("#set-auto-submit").checked = !!settings.auto_submit;
    $("#set-require-approval").checked = !!settings.require_approval;
    $("#set-daily-cap").value = settings.daily_cap;
    $("#set-min-score").value = settings.min_match_score;
    $("#set-domains").value = (settings.allowed_domains || []).join(", ");
    $("#set-llm-provider").value = settings.llm_provider;
    $("#set-llm-model").value = settings.llm_model;
    $("#set-llm-base").value = "";
    renderModePill();
    const { audit } = await api("/api/audit?limit=30");
    $("#audit-table tbody").innerHTML = audit.map((row) => `<tr>
      <td class="muted">${esc((row.ts || "").replace("T", " ").slice(0, 16))}</td>
      <td>${esc(row.actor)}</td>
      <td>${esc(row.action)}</td>
      <td class="muted">${esc(row.job_id || "—")}</td>
    </tr>`).join("");
  } catch (err) { toast(err.message, "bad"); }
}

async function saveSettings() {
  const payload = {
    auto_submit: $("#set-auto-submit").checked,
    require_approval: $("#set-require-approval").checked,
    daily_cap: Number($("#set-daily-cap").value),
    min_match_score: Number($("#set-min-score").value),
    allowed_domains: $("#set-domains").value.split(",").map((s) => s.trim()).filter(Boolean),
    llm_provider: $("#set-llm-provider").value,
    llm_model: $("#set-llm-model").value.trim(),
  };
  try {
    const { settings } = await api("/api/settings", { method: "PUT", body: payload });
    state.settings = settings;
    renderModePill();
    $("#settings-msg").textContent = "Saved. New guardrails apply to the next submission.";
    $("#settings-msg").className = "inline-msg";
    toast("Settings saved.", "good");
  } catch (err) { toast(err.message, "bad"); }
}

/* ------------------------------------------------------------------ wiring */
document.addEventListener("DOMContentLoaded", () => {
  $$(".nav-item").forEach((btn) => btn.addEventListener("click", () => setView(btn.dataset.view)));
  $("#refresh-btn").addEventListener("click", refresh);
  $("#discover-btn").addEventListener("click", discover);
  $("#discover-token").addEventListener("keydown", (e) => { if (e.key === "Enter") discover(); });
  $("#import-btn").addEventListener("click", importUrl);
  $("#import-url").addEventListener("keydown", (e) => { if (e.key === "Enter") importUrl(); });
  $("#job-search").addEventListener("input", renderJobs);
  $("#job-status").addEventListener("change", renderJobs);
  $("#drawer-close").addEventListener("click", closeDrawer);
  $("#drawer-backdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

  $$("#packet-tabs .tab").forEach((tab) => tab.addEventListener("click", () => setDrawerTab(tab.dataset.tab)));

  $("#jobs-table tbody").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (button) {
      event.stopPropagation();
      tailor(button.dataset.id);
      return;
    }
    const row = event.target.closest("tr[data-id]");
    if (row) openJob(row.dataset.id);
  });

  $("#drawer-actions").addEventListener("click", (event) => {
    const el = event.target.closest("[data-action]");
    if (!el) return;
    const { action, id } = el.dataset;
    if (action === "tailor") tailor(id);
    if (action === "approve") approve(id);
    if (action === "dry") applyJob(id, false);
    if (action === "live") applyJob(id, true);
  });

  $("#save-profile-btn").addEventListener("click", saveProfile);
  $("#seed-profile-btn").addEventListener("click", seedProfile);
  $("#save-settings-btn").addEventListener("click", saveSettings);

  refresh();
});
