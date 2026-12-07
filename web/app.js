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
      body: { source, token, company: company || null, location: location || null, country: country || null }
    });
    const top = (result.top || []).slice(0, 3)
      .map((j) => `${esc(j.title)} (${Math.round(j.match_score)})`)
      .join(" · ");
    $("#discover-result").innerHTML =
      `Found <strong>${result.found}</strong> matching jobs from <strong>${esc(source)}/${esc(token)}</strong>` +
      (result.filtered_out ? ` · ${result.filtered_out} filtered out` : "") +
      (location || country ? ` · ${[location, country].filter(Boolean).join(" · ")}` : "") +
      (result.above_threshold !== null ? ` · <strong>${result.above_threshold} above threshold</strong>` : "") +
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
      body: { url, country: country || null }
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

async function openJob(jobId) {
  const result = await api(`/api/jobs/${jobId}`);
  const j = result.job;
  const filters = [j.location && `location "${j.location}"`, j.meta && j.meta.country && `country ${j.meta.country}`].filter(Boolean).join(" · ");
  const text = `${j.title} @ ${j.company} — score ${Math.round(j.match_score)}`;
  toast(`Opened: ${text}`, "good");
}

function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function toast(msg, type) {
  const div = document.createElement("div");
  div.textContent = msg;
  div.style.position = "fixed";
  div.style.bottom = "20px";
  div.style.left = "50%";
  div.style.transform = "translateX(-50%)";
  div.style.padding = "10px 20px";
  div.style.background = type === "good" ? "#4caf50" : "#f44336";
  div.style.color = "white";
  div.style.borderRadius = "5px";
  div.style.zIndex = "9999";
  document.body.appendChild(div);
  setTimeout(() => div.remove(), 3000);
}

async function api(path, opts = {}) {
  const method = opts.method || "GET";
  const body = opts.body || null;
  const params = new URLSearchParams();
  if (body && typeof body === "object") {
    Object.entries(body).forEach(([k, v]) => params.append(k, v || ""));
  }
  const url = new URL(path, location.origin).href + (params.toString() ? "?" + params.toString() : "");
  const resp = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && typeof body === "object" ? JSON.stringify(body) : undefined,
  });
  if (!resp.ok) throw new Error(`API error: ${resp.status}`);
  return resp.json();
}

document.querySelector("#discover-btn").addEventListener("click", discover);
document.querySelector("#discover-token").addEventListener("keydown", (e) => { if (e.key === "Enter") discover(); });
document.querySelector("#import-btn").addEventListener("click", importUrl);
document.querySelector("#import-url").addEventListener("keydown", (e) => { if (e.key === "Enter") importUrl(); });

document.querySelectorAll(".nav-item").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll(".view").forEach(v => v.style.display = "none");
    document.querySelector(`#view-${btn.dataset.view}`).style.display = "block";
  });
});

document.querySelector(".nav-item.active").click();
}

async function api(path, opts = {}) {
  const method = opts.method || "GET";
  const body = opts.body || null;
  const params = new URLSearchParams();
  if (body && typeof body === "object") {
    Object.entries(body).forEach(([k, v]) => params.append(k, v || ""));
  }
  const url = new URL(path, location.origin).href + (params.toString() ? "?" + params.toString() : "");
  const resp = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && typeof body === "object" ? JSON.stringify(body) : undefined,
  });
  if (!resp.ok) throw new Error(`API error: ${resp.status}`);
  return resp.json();
}
