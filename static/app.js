// Validex dashboard
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const SEV = ["critical", "serious", "moderate", "minor"];
const MODE = {ui: "UI testing", functional: "Functional testing", both: "UI + Functional"};
// Every scan result has three tabs. Details holds the rest as sub-sections.
const TABS = [["summary", "Summary"], ["issues", "Issues"], ["details", "Details"]];
const DETAILS = [["pages", "Pages"], ["sitemap", "Site map"], ["compare", "Compare"], ["scores", "Scores"], ["settings", "Settings"]];
const OLD_TAB = {overview: "summary", requirements: "summary", export: "summary", pages: "details/pages", sitemap: "details/sitemap", compare: "details/compare"};
let TAB = "summary", SUB = "";
const RSTAT = {met: ["Met", "var(--pass)"], not_met: ["Not met", "var(--fail)"], not_tested: ["Not tested", "var(--warn)"], not_understood: ["Not understood", "var(--minor)"], applied: ["Applied", "var(--accent)"]};
let REQS = [], RULES = null, reqTimer = null;
let META = {categories: {}}, S = null, timer = null, cache = {}, issueFilter = {cat: "all", sev: "all", q: ""}, sortBy = {key: "score", dir: 1};

const api = async (u, o = {}) => {
  o.headers = {...(o.headers || {}), "X-Requested-With": "QuickCheck"};
  const r = await fetch(u, o);
  if (r.status === 401) { location.href = "/login" + location.hash; throw new Error("Please log in"); }
  const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || "Request failed"); return d; };
const cls = v => v == null ? "" : v >= 90 ? "s-good" : v >= 70 ? "s-mid" : "s-bad";
const path = u => { try { const x = new URL(u); return x.pathname + x.search; } catch { return u || ""; } };
const kb = b => b == null ? "–" : b > 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.round(b / 1024) + " KB";
const ms = v => v == null ? "–" : v >= 1000 ? (v / 1000).toFixed(1) + " s" : v + " ms";
const gradeColor = g => ({A: "#16A34A", B: "#65A30D", C: "#CA8A04", D: "#EA580C", F: "#DC2626"}[g] || "#334155");
const catLabel = c => META.categories[c] || c;
const ordered = obj => Object.keys(META.categories).filter(k => obj && k in obj).map(k => [k, obj[k]]);

// ------------------------------------------------------------------ routing
async function route() {
  clearTimeout(timer);
  closeDrawer();
  const [, a, id, tab] = location.hash.split("/");
  if (!a) { location.hash = "#/home"; return; }
  if (a === "code" && !canWhite()) { location.hash = "#/home"; return; }   // testers work from the website, not the code
  if (["home", "start", "dashboard", "reports", "bugs", "bug", "users", "code", "tests", "test"].includes(a)) {
    S = null; recent();
    if (a === "code") return !id ? codeList() : tab === "fn" ? fnLab(id, decodeURIComponent(location.hash.split("/").slice(4).join("/"))) : codeView(id, tab || "functions");
    if (a === "start") return startView(id);
    if (a === "dashboard") return dashboardView(id);
    if (a === "reports") return reportsView();
    if (a === "tests") return testsView();
    if (a === "test") return testView(id);
    return a === "bugs" ? bugsView() : a === "bug" ? bugView(id) : a === "users" ? usersView() : home();
  }
  if (a === "new") { S = null; gnav(""); recent(); return newScan(); }
  if (a === "scan" && id) {
    try { S = await api("/api/scans/" + id); } catch { location.hash = "#/home"; return; }
    gnav("");
    if (S.id !== cache.id) cache = {id: S.id};
    if (OLD_TAB[tab]) { location.replace(`#/scan/${S.id}/${OLD_TAB[tab]}`); return; }   // old links keep working
    const sub = location.hash.split("/")[4];
    TAB = TABS.some(([k]) => k === tab) ? tab : "summary";
    SUB = TAB === "details" ? (DETAILS.some(([k]) => k === sub) ? sub : "pages") : "";
    recent();
    if (S.status === "running") return live();
    if (TAB === "summary") return S.requirements ? requirements() : overview();
    if (TAB === "issues") return issues();
    return ({pages, sitemap, compare, scores: overview, settings: scanSettings}[SUB] || pages)();
  }
  location.hash = "#/home";
}
window.addEventListener("hashchange", route);

// The three result tabs, plus the Details sub-sections when that tab is open.
function tabbar() {
  const n = {issues: S.summary ? S.summary.rules_failed : null};
  return `<nav class="rtabs" aria-label="Results">${TABS.map(([k, l]) => `<a href="#/scan/${S.id}/${k}" ${TAB === k ? 'aria-current="page"' : ""}>${l}${n[k] != null ? `<span class="n">${n[k]}</span>` : ""}</a>`).join("")}</nav>
    ${TAB === "details" ? `<div class="filters">${DETAILS.filter(([k]) => k !== "scores" || S.requirements).map(([k, l]) => `<a class="fchip" href="#/scan/${S.id}/details/${k}" aria-pressed="${SUB === k}">${l}</a>`).join("")}</div>` : ""}`;
}

async function recent() {
  const list = await api("/api/scans");
  $("#recent").innerHTML = list.slice(0, 12).map(s => {
    const g = s.status === "running" ? "…" : s.status === "error" && !s.scores ? "!" : (s.scores || {}).grade || "–";
    return `<li><a href="#/scan/${s.id}" aria-current="${S && S.id === s.id}"><span class="g" style="background:${gradeColor(g)}">${g}</span>
      <span class="h">${esc(s.site)}</span><span class="t">${esc(s.started.slice(5, 16))} · ${({ui: "UI", functional: "Functional", both: "UI + Functional"})[s.mode]}</span></a></li>`;
  }).join("") || `<li class="t" style="padding:6px 8px">No scans yet</li>`;
}

function header(extra = "") {
  const sc = S.scores || {};
  return `<div class="top"><div><h1>${esc(S.url)}</h1>
    <div class="sub"><span class="chip">${MODE[S.mode]}</span><span class="chip">${esc(S.depth)} scan</span>
    <span>${esc(S.started)}</span>${S.progress && S.progress.seconds != null ? `<span>· took ${S.progress.seconds}s</span>` : ""}
    ${S.status === "error" ? `<span class="chip" style="color:var(--fail)">Stopped early</span>` : ""}</div></div>
    <div class="actions">${extra}${S.status === "running" ? "" : `<a class="btn" href="/api/scans/${S.id}/report.pdf">Report (PDF)</a>
      ${S.requirements ? `<a class="btn" href="/api/scans/${S.id}/requirements-report.pdf">Requirements (PDF)</a>` : ""}
      <a class="btn" href="/api/scans/${S.id}/tests.py" title="A Pytest + Playwright file built from this scan">Test code</a>`}
    <button class="btn primary" onclick="rescan()">Scan again</button></div></div>
    ${S.error ? `<div class="card" style="border-color:var(--fail);margin-bottom:14px"><b>The scan stopped:</b> ${esc(S.error)}</div>` : ""}
    ${(S.progress?.notes || []).length ? `<div class="card" style="margin-bottom:14px">${S.progress.notes.map(esc).join("<br>")}</div>` : ""}
    ${S.status === "running" ? "" : tabbar()}`;
}

async function rescan() {
  const body = {url: S.url, mode: S.mode, depth: S.depth, ...(S.settings || {})};
  try { const d = await api("/api/scans", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); location.hash = `#/scan/${d.id}`; }
  catch (e) { alert(e.message); }
}

// ------------------------------------------------------------------ new scan
function newScan() {
  const depth = META.presets || {};
  $("#main").innerHTML = `<form class="newscan" id="ns">
    <h1>Test a whole website</h1>
    <p class="lead">Enter one address. Validex finds every page, opens each one in a real browser, runs ${META.rules || "60"}+ checks, and scores the site.</p>
    <div class="urlbox"><label for="url" style="position:absolute;left:-9999px">Website address</label>
      <input id="url" type="url" placeholder="https://your-website.com" required autocomplete="url"><button class="btn primary">Start scan</button></div>
    <div style="margin-top:8px;font-size:.85rem"><button type="button" class="btn" style="padding:4px 10px" id="demo">Use the practice site</button></div>
    <div class="opts">
      <div><h3>What to test</h3><div class="seg" role="radiogroup" aria-label="Testing mode">
        <label><input type="radio" name="mode" value="ui">UI</label>
        <label><input type="radio" name="mode" value="functional">Functional</label>
        <label><input type="radio" name="mode" value="both" checked>Both</label></div><div class="what" id="whatMode"></div></div>
      <div><h3>How deep</h3><div class="seg" role="radiogroup" aria-label="Scan depth">
        ${Object.entries(depth).map(([k, v]) => `<label><input type="radio" name="depth" value="${k}" ${k === "standard" ? "checked" : ""}>${k[0].toUpperCase() + k.slice(1)}<small>up to ${v.pages} pages</small></label>`).join("")}
      </div><div class="what">Pages are found from sitemap.xml, robots.txt and by following links.</div></div>
    </div>
    <section class="reqbox" aria-labelledby="reqh">
      <div class="reqhead"><h3 id="reqh">Test requirements <small>optional</small></h3><span id="reqMode" class="chip">No requirements: full scan</span></div>
      <p class="muted" style="margin:4px 0 12px;font-size:.86rem">Tell it what to test. With requirements, only those are tested and you get a Requirements report with screenshots. Leave this empty for a full scan.</p>
      <div class="tabs3" role="tablist">
        <button type="button" role="tab" data-rt="write" aria-selected="true">Write</button>
        <button type="button" role="tab" data-rt="list" aria-selected="false">Checklist</button>
        <button type="button" role="tab" data-rt="file" aria-selected="false">Import file</button></div>
      <div data-rp="write"><textarea id="reqText" spellcheck="false" placeholder='One requirement per line, for example:
R1: All images must have alt text
R2: Pages must load in under 2 seconds
R3: The contact form must reject an empty submission
R4: Logging in with student / library123 should show "Welcome back"
R5: On /search, type "karachi" into "Book title", press Enter, then see "Karachi"'></textarea>
        <p class="muted" style="font-size:.8rem;margin:6px 0 0">Name what to check (links, images, alt text, forms, titles, mobile, load time, contrast, security…), add numbers for limits (“under 2 seconds”, “under 1 MB”), name a page (“the contact form”, “on /about”), or describe steps with quoted text. <a href="/static/samples/requirements.txt" download>Example list</a></p></div>
      <div data-rp="list" hidden><div id="checklist" class="checklist"><p class="muted">Loading checks…</p></div></div>
      <div data-rp="file" hidden><label class="dropzone" id="dz"><input type="file" id="reqFile" accept=".txt,.csv,.json"><span id="dzText"><b>Choose a file</b> or drop it here<br><small>.txt (one requirement per line), .csv (a <code>requirement</code> column, or test cases: <code>case_id, title, action, target, value</code>), or .json</small></span></label>
        <p class="muted" style="font-size:.8rem;margin:6px 0 0">Examples: <a href="/static/samples/requirements.csv" download>requirements.csv</a> · <a href="/static/samples/test_cases.csv" download>test_cases.csv</a> · <a href="/static/samples/requirements.txt" download>requirements.txt</a></p></div>
      <div id="reqPreview" class="reqprev" aria-live="polite"></div>
    </section>
    <details class="adv"><summary>Advanced options</summary><div class="in">
      <label class="full">Only scan paths matching (one per line or comma separated, * allowed)<input type="text" id="include" placeholder="/blog/*, /products"></label>
      <label class="full">Skip paths matching<input type="text" id="exclude" placeholder="/admin, /cart, *.php"></label>
      <label>Page limit (overrides depth)<input type="number" id="maxp" min="1" max="500" placeholder="e.g. 60"></label>
      <label style="display:flex;gap:8px;align-items:center;margin-top:20px"><input type="checkbox" id="robots" checked> Respect robots.txt</label>
      <h4>Log in first (for pages behind a login)</h4>
      <label class="full">Login page address<input type="url" id="loginUrl" placeholder="https://your-website.com/login"></label>
      <label>Username or email<input type="text" id="user" autocomplete="off"></label>
      <label>Password<input type="password" id="pass" autocomplete="new-password"></label>
      <label>Username field selector (optional)<input type="text" id="userSel" placeholder="#email"></label>
      <label>Password field selector (optional)<input type="text" id="passSel" placeholder="#password"></label>
      <label class="full">Log-in button selector (optional; Enter is pressed if empty)<input type="text" id="subSel" placeholder="button[type=submit]"></label>
    </div></details>
    <div class="err" id="err" role="alert"></div></form>`;
  const explain = {ui: "Accessibility, performance, SEO, mobile layout and security on every page.",
    functional: "Every link, form (empty, invalid and valid input), button, JavaScript error and the 404 page.",
    both: "Everything: accessibility, performance, SEO, mobile, security and functionality."};
  const upd = () => $("#whatMode").textContent = explain[document.querySelector("input[name=mode]:checked").value];
  document.querySelectorAll("input[name=mode]").forEach(r => r.onchange = upd); upd();
  $("#demo").onclick = () => { $("#url").value = location.origin + "/demo/"; };
  $("#ns").onsubmit = async e => {
    e.preventDefault();
    const v = id => $(id).value.trim();
    const body = {url: v("#url"), mode: document.querySelector("input[name=mode]:checked").value, depth: document.querySelector("input[name=depth]:checked").value,
      include: v("#include"), exclude: v("#exclude"), max_pages: +v("#maxp") || undefined, respect_robots: $("#robots").checked,
      login_url: v("#loginUrl"), username: v("#user"), password: $("#pass").value, user_selector: v("#userSel"), pass_selector: v("#passSel"), submit_selector: v("#subSel")};
    await refreshReqs(true);
    if (REQS.length) body.requirements = REQS;
    try { const d = await api("/api/scans", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); location.hash = `#/scan/${d.id}`; }
    catch (err) { $("#err").textContent = err.message; }
  };
  REQS = [];
  document.querySelectorAll("[data-rt]").forEach(b => b.onclick = () => {
    document.querySelectorAll("[data-rt]").forEach(x => x.setAttribute("aria-selected", x === b));
    document.querySelectorAll("[data-rp]").forEach(p => p.hidden = p.dataset.rp !== b.dataset.rt);
  });
  $("#reqText").oninput = () => { clearTimeout(reqTimer); reqTimer = setTimeout(refreshReqs, 500); };
  $("#reqFile").onchange = () => { const f = $("#reqFile").files[0]; $("#dzText").innerHTML = f ? `<b>${esc(f.name)}</b><br><small>Click to choose another file</small>` : "Choose a file"; refreshReqs(); };
  const dz = $("#dz");
  dz.ondragover = e => { e.preventDefault(); dz.classList.add("over"); };
  dz.ondragleave = () => dz.classList.remove("over");
  dz.ondrop = e => { e.preventDefault(); dz.classList.remove("over"); if (e.dataTransfer.files[0]) { $("#reqFile").files = e.dataTransfer.files; $("#reqFile").onchange(); } };
  loadChecklist();
  $("#url").focus();
}

async function loadChecklist() {
  RULES = RULES || await api("/api/rules");
  $("#checklist").innerHTML = Object.entries(RULES).map(([c, rs]) => `<details ${c === "accessibility" ? "open" : ""}><summary><span class="cat" style="--cc:var(--c-${c})">${catLabel(c)}</span>
    <span class="muted" style="font-size:.78rem">${rs.length} checks</span><button type="button" class="link selall" data-c="${c}">tick all</button></summary>
    <div class="cl">${rs.map(r => `<label><input type="checkbox" value="${r.id}" data-cat="${c}"> ${esc(r.title)} <span class="pill ${r.severity}" style="font-size:.62rem">${r.severity}</span></label>`).join("")}</div></details>`).join("");
  document.querySelectorAll("#checklist input").forEach(i => i.onchange = refreshReqs);
  document.querySelectorAll(".selall").forEach(b => b.onclick = e => { e.preventDefault();
    const boxes = document.querySelectorAll(`#checklist input[data-cat="${b.dataset.c}"]`), on = ![...boxes].every(x => x.checked);
    boxes.forEach(x => x.checked = on); refreshReqs(); });
}

async function refreshReqs() {
  const fd = new FormData();
  fd.append("text", $("#reqText")?.value || "");
  fd.append("checklist", [...document.querySelectorAll("#checklist input:checked")].map(i => i.value).join(","));
  const f = $("#reqFile")?.files[0]; if (f) fd.append("file", f);
  let d;
  try { d = await api("/api/requirements/preview", {method: "POST", body: fd}); }
  catch (err) { $("#reqPreview").innerHTML = `<p class="err">${esc(err.message)}</p>`; REQS = []; return; }
  REQS = d.requirements;
  const run = REQS.filter(r => r.kind !== "unknown"), bad = REQS.filter(r => r.kind === "unknown");
  $("#reqMode").textContent = run.length ? `${run.length} requirement${run.length === 1 ? "" : "s"}: focused scan` : "No requirements: full scan";
  $("#reqMode").style.color = run.length ? "var(--accent)" : "";
  $("#reqPreview").innerHTML = REQS.length ? `<h4>Understood as <small class="muted">${run.length} will be tested${bad.length ? `, ${bad.length} not understood` : ""}</small></h4>
    <ul>${REQS.map(r => `<li class="${r.kind}"><span class="rk">${esc(r.id)}</span><div><b>${esc(r.text)}</b>
      <span class="${r.kind === "unknown" ? "bad" : "how"}">${esc(r.kind === "unknown" ? r.problem : r.understood)}</span></div>
      <span class="tag">${{checks: "checks", scenario: "steps", scope: "scope", unknown: "not understood"}[r.kind]}</span></li>`).join("")}</ul>` : "";
}

// ------------------------------------------------------------------ live progress
async function live() {
  const p = S.progress || {}, L = S.live || {tests: 0, passed: 0, warnings: 0, failed: 0, severity: {}};
  const pct = p.limit ? Math.min(100, Math.round(100 * (p.pages_done || 0) / Math.min(p.limit, Math.max(p.pages_found || 1, 1)))) : 0;
  const pages = await api(`/api/scans/${S.id}/pages`);
  $("#main").innerHTML = `${header()}<div class="live">
    <div class="card"><h2>Scanning <small>${esc(p.stage || "")}</small></h2>
      <div class="livebig">${p.pages_done || 0}<span class="muted" style="font-size:1.1rem;font-weight:600"> pages tested · ${p.pages_found || 0} found</span></div>
      <div class="prog"><i style="width:${pct}%"></i></div><div class="muted mono" aria-live="polite">${esc(p.current || "")}</div>
      <div class="grid g4" style="margin-top:18px">
        <div class="kpi"><b>${L.tests}</b><span>tests run</span></div><div class="kpi pass"><b>${L.passed}</b><span>passed</span></div>
        <div class="kpi warn"><b>${L.warnings}</b><span>warnings</span></div><div class="kpi fail"><b>${L.failed}</b><span>failed</span></div></div></div>
    <div class="card" style="display:flex;flex-direction:column;align-items:center"><h2 style="align-self:stretch">Results so far</h2>
      ${Charts.donut([{label: "Passed", value: L.passed, color: Charts.css("--pass")}, {label: "Warnings", value: L.warnings, color: Charts.css("--warn")}, {label: "Failed", value: L.failed, color: Charts.css("--fail")}],
        {center: L.tests ? Math.round(100 * L.passed / L.tests) + "%" : "–", sub: "passing"})}</div>
    <div class="card" style="grid-column:1/-1"><h2>Pages tested <small>newest last</small></h2><ul class="feed">${pages.map(pg => `<li><span class="p">${esc(pg.path)}</span>
      <span>${pg.status && pg.status >= 400 ? `<b style="color:var(--fail)">HTTP ${pg.status}</b>` : `${pg.passed}/${pg.tests} passed`}</span></li>`).join("") || "<li class='muted'>Starting…</li>"}</ul></div></div>`;
  timer = setTimeout(async () => { S = await api("/api/scans/" + S.id); S.status === "running" ? live() : (recent(), route()); }, 1200);
}

// ------------------------------------------------------------------ overview
async function overview() {
  const sm = S.summary || {}, sc = S.scores || {cats: {}}, cats = sc.categories || {};
  const [pages, trend] = await Promise.all([cache.pages || api(`/api/scans/${S.id}/pages`), api(`/api/scans/${S.id}/trend`)]);
  cache.pages = pages;
  const worst = Object.entries(cats).sort((a, b) => a[1] - b[1])[0];
  const sevTotal = SEV.reduce((n, s) => n + (sm.severity?.[s] || 0), 0) || 1;
  const slow = pages.filter(p => p.load_ms).sort((a, b) => b.load_ms - a.load_ms).slice(0, 7);
  const maxLoad = Math.max(3000, ...slow.map(p => p.load_ms));
  const worstPages = pages.filter(p => p.score != null).sort((a, b) => a.score - b.score).slice(0, 6);
  $("#main").innerHTML = `${header()}
  ${S.requirements ? `<div class="card" style="margin-bottom:14px;border-left:4px solid var(--accent)"><b>Focused scan:</b> only the checks from ${S.requirements.total} requirement(s) were run, so scores cover those checks only. <a href="#/scan/${S.id}/summary">See the requirements results</a></div>` : ""}
  <div class="kpis">
    <div class="kpi herok hero">${Charts.gauge(sc.overall, sc.grade, 120)}<div class="verdict"><b>${sc.overall >= 90 ? "In great shape" : sc.overall >= 75 ? "Good, with fixes to make" : sc.overall >= 60 ? "Needs work" : "Serious problems"}</b>
      ${worst ? `Weakest area: ${catLabel(worst[0])} (${worst[1]})` : ""}</div></div>
    <div class="kpi"><b>${sm.pages ?? 0}</b><span>pages scanned${sm.pages_error ? ` · ${sm.pages_error} broken` : ""}</span></div>
    <div class="kpi"><b>${sm.tests ?? 0}</b><span>tests run</span></div>
    <div class="kpi pass"><b>${sm.passed ?? 0}</b><span>passed (${sm.pass_rate ?? 0}%)</span></div>
    <div class="kpi warn"><b>${sm.warnings ?? 0}</b><span>warnings</span></div>
    <div class="kpi fail"><b>${sm.failed ?? 0}</b><span>failed</span></div>
    <div class="kpi"><b>${ms(sm.avg_load_ms)}</b><span>average load</span></div>
  </div>
  <div class="grid g3">
    <div class="card" style="display:flex;flex-direction:column;align-items:center"><h2 style="align-self:stretch">Test results <small>${sm.tests} tests</small></h2>
      ${Charts.donut([{label: "Passed", value: sm.passed, color: Charts.css("--pass")}, {label: "Warnings", value: sm.warnings, color: Charts.css("--warn")}, {label: "Failed", value: sm.failed, color: Charts.css("--fail")}],
        {center: (sm.pass_rate ?? 0) + "%", sub: "passing"})}
      <div class="legend"><span><i style="background:var(--pass)"></i>Passed ${sm.passed}</span><span><i style="background:var(--warn)"></i>Warnings ${sm.warnings}</span><span><i style="background:var(--fail)"></i>Failed ${sm.failed}</span></div></div>
    <div class="card" style="display:flex;flex-direction:column;align-items:center"><h2 style="align-self:stretch">Quality by category</h2>${Charts.radar(cats, META.categories)}</div>
    <div class="card"><h2>Category scores</h2><div class="catbars">${ordered(cats).map(([c, v]) => `<span class="cat" style="--cc:var(--c-${c})">${catLabel(c)}</span>
      <div class="track"><i style="width:${v}%;background:var(--c-${c})"></i></div><b class="${cls(v)}">${v}</b>`).join("")}</div>
      <h2 style="margin-top:22px">Issues by severity <small>${sm.issues} found</small></h2>
      <div class="sevrow">${SEV.map(s => `<i style="width:${100 * (sm.severity?.[s] || 0) / sevTotal}%;background:var(--${s})" title="${s}: ${sm.severity?.[s] || 0}"></i>`).join("")}</div>
      <div class="legend" style="margin-top:0">${SEV.map(s => `<span><i style="background:var(--${s})"></i>${s} ${sm.severity?.[s] || 0}</span>`).join("")}</div></div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>Fix these first <a href="#/scan/${S.id}/issues" style="font-size:.8rem">All ${sm.rules_failed} issue types</a></h2>
      <ul class="toplist">${(sm.top_issues || []).slice(0, 7).map(t => `<li><span class="pill ${t.severity}">${t.severity}</span><b>${esc(t.title)}</b>
        <span class="cat" style="--cc:var(--c-${t.category})">${catLabel(t.category)}</span><span class="meta">${t.pages} page${t.pages === 1 ? "" : "s"} · ${t.instances} instance${t.instances === 1 ? "" : "s"}</span></li>`).join("") || `<li class="empty">No issues found.</li>`}</ul></div>
    <div class="card"><h2>Pages needing the most work</h2><ul class="toplist">${worstPages.map(p => `<li style="cursor:pointer" onclick="openPage(${p.id})"><span class="score ${cls(p.score)}" style="font-size:1.2rem;min-width:34px">${p.score}</span>
      <span class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(p.path)}</span><span class="muted" style="font-size:.8rem">${SEV.map(s => p.issues[s] ? `${p.issues[s]} ${s}` : "").filter(Boolean).slice(0, 2).join(", ")}</span></li>`).join("")}</ul></div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>Slowest pages <small>full load time</small></h2>${slow.length ? `<div class="hbars">${slow.map(p => `<span class="p" title="${esc(p.path)}">${esc(p.path)}</span>
      <div class="track"><i style="width:${100 * p.load_ms / maxLoad}%;background:${p.load_ms > 6000 ? "var(--fail)" : p.load_ms > 3000 ? "var(--warn)" : "var(--c-performance)"}"></i></div><span class="v">${ms(p.load_ms)}</span>`).join("")}</div>` : `<p class="empty">No timing data.</p>`}</div>
    <div class="card"><h2>Overall score over time <small>${esc(S.site)}</small></h2>${Charts.line(trend.filter(t => t.overall != null).map(t => ({v: t.overall, label: t.started, short: t.started.slice(5, 10)})))}</div>
  </div>`;
}

// ------------------------------------------------------------------ requirements
async function requirements() {
  const d = cache.reqs || (cache.reqs = await api(`/api/scans/${S.id}/requirements`));
  const sm = d.summary, judged = sm.met + sm.not_met;
  const shot = f => `/shots/${S.id}/${f}`;
  const nice = t => ({"input[type=email], input[name*=user i], input[id*=user i], input[name*=email i], input[name*=login i], input[type=text]": "login field",
    "input[type=password]": "password field", "button[type=submit], input[type=submit], form button": "submit button",
    "input[type=search], input[name=q], input[name*=search i], input[id*=search i], input[id=q]": "search box"})[t] || (t || "").replace(/^text=/, "");
  $("#main").innerHTML = `${header()}
    <div class="grid" style="grid-template-columns:300px 1fr;margin-bottom:16px">
      <div class="card" style="display:flex;flex-direction:column;align-items:center"><h2 style="align-self:stretch">Requirements met</h2>
        ${Charts.donut([{label: "Met", value: sm.met, color: Charts.css("--pass")}, {label: "Not met", value: sm.not_met, color: Charts.css("--fail")},
          {label: "Not tested", value: sm.not_tested, color: Charts.css("--warn")}, {label: "Not understood", value: sm.not_understood, color: Charts.css("--minor")}],
          {center: judged ? `${sm.met}/${judged}` : "–", sub: "met"})}
        <div class="legend">${Object.entries({met: sm.met, not_met: sm.not_met, not_tested: sm.not_tested, not_understood: sm.not_understood}).filter(([, v]) => v).map(([k, v]) => `<span><i style="background:${RSTAT[k][1]}"></i>${RSTAT[k][0]} ${v}</span>`).join("")}</div></div>
      <div class="card"><h2>Traceability matrix <small>requirement → tests → result</small></h2><div class="tablewrap" style="border:0">
        <table class="pt"><thead><tr><th>ID</th><th>Requirement</th><th>Mapped tests</th><th>Coverage</th><th>Result</th></tr></thead><tbody>
        ${d.requirements.map(r => { const ev = r.evidence || {}, t = r.tests || [];
          return `<tr onclick="document.getElementById('rq-${esc(r.rid)}').scrollIntoView({behavior:'smooth'})" style="cursor:pointer"><td><b>${esc(r.rid)}</b></td><td style="white-space:normal;min-width:220px">${esc(r.text)}</td>
          <td style="white-space:normal;font-size:.8rem">${r.kind === "checks" ? t.map(x => esc(x.title)).join(", ") : r.kind === "scenario" ? `${t.length} browser steps` : `<span class="muted">${esc(r.understood || r.problem)}</span>`}</td>
          <td>${r.kind === "checks" ? `${ev.pages_checked ?? 0} page(s)` : r.kind === "scenario" ? "scenario" : "–"}</td>
          <td><span class="rpill" style="background:${RSTAT[r.status][1]}">${RSTAT[r.status][0]}</span></td></tr>`; }).join("")}</tbody></table></div></div></div>
    ${d.requirements.map(r => { const ev = r.evidence || {};
      let body = `<p class="muted" style="margin:0 0 10px;font-size:.84rem">Understood as: ${esc(r.understood || r.problem || "")}</p>`;
      if (r.kind === "checks" && ev.tested != null) {
        body += `<p style="margin:0 0 10px">${ev.tested - ev.failed} of ${ev.tested} checks passed across ${ev.pages_checked} page(s).${ev.note ? ` <span class="muted">${esc(ev.note)}</span>` : ""}</p>`;
        (ev.metrics || []).forEach(m => { const max = Math.max(...m.values.map(v => v.value));
          body += `<div class="hbars" style="margin-bottom:12px">${m.values.map(v => `<span class="p">${esc(v.path)}</span><div class="track"><i style="width:${100 * v.value / max}%;background:var(--c-performance)"></i></div>
            <span class="v">${m.unit === "bytes" ? kb(v.value) : ms(v.value)}</span>`).join("")}</div>`; });
        (ev.failing || []).forEach(fp => { body += `<div class="evfail"><div><h4>Fails on <a href="javascript:openPage(${fp.page_id})" class="mono">${esc(fp.path)}</a></h4>
          ${fp.issues.map(i => `<div class="inst"><span><span class="pill ${i.severity}">${i.severity}</span> <b>${esc(i.title)}</b></span>${i.selector ? `<code>${esc(i.selector)}</code>` : ""}
            ${i.snippet ? `<span class="s">${esc(i.snippet)}</span>` : ""}${i.detail ? `<span class="d">${esc(i.detail)}</span>` : ""}
            ${i.crop ? `<img src="${shot(i.crop)}" alt="The element" onclick="zoom(this.src)">` : ""}</div>`).join("")}</div>
          ${fp.shot ? `<img class="pageshot" src="${shot(fp.shot)}" alt="Screenshot of ${esc(fp.path)}" onclick="zoom(this.src)">` : ""}
          ${isQA() && fp.issues[0] ? `<button type="button" class="link bugbtn" onclick="reportBug(${bugSource({title: `${r.rid} not met: ${r.text}`, severity: fp.issues[0].severity, rule: fp.issues[0].rule,
            page_url: fp.url, selector: fp.issues[0].selector, snippet: fp.issues[0].snippet, scan_id: S.id, images: [fp.issues[0].crop, fp.shot],
            description: `Requirement ${r.rid}: ${r.text}\n\n` + fp.issues.map(i => "- " + i.title + (i.detail ? ": " + i.detail : "")).join("\n"), expected: r.text, actual: fp.issues[0].detail || fp.issues[0].title})})">Report bug for this page</button>` : ""}</div>`; });
        if (ev.passing?.length) body += `<p style="font-size:.84rem;margin:10px 0 0"><b style="color:var(--pass)">Passed on:</b> <span class="mono" style="font-size:.78rem">${ev.passing.slice(0, 20).map(esc).join(", ")}${ev.passing.length > 20 ? " …" : ""}</span></p>`;
        if (r.status === "met" && ev.samples?.length) body += `<div class="evsamples">${ev.samples.filter(x => x.shot).map(x => `<figure><img src="${shot(x.shot)}" alt="" onclick="zoom(this.src)"><figcaption>${esc(x.path)}</figcaption></figure>`).join("")}</div>`;
      } else if (r.kind === "scenario" && ev.steps) {
        const bad = ev.steps.find(x => x.status === "fail");
        body += `<p style="margin:0 0 10px">${esc(ev.summary)} · ${ev.ms} ms
          ${isQA() && bad ? ` <button type="button" class="link bugbtn" onclick="reportBug(${bugSource({title: `${r.rid} failed: ${r.text}`, severity: "serious", page_url: S.url, scan_id: S.id,
            images: ev.steps.map(x => x.shot).filter(Boolean).slice(-2), steps: ev.steps.map((x, i) => `${i + 1}. ${x.action} ${nice(x.target)} ${x.value || ""}`.trim()).join("\n"),
            expected: r.text, actual: bad.detail, description: `Scenario ${r.rid} failed at step “${bad.action}”.`})})">Report bug</button>` : ""}</p><div class="evsteps">${ev.steps.map((st, i) => `<figure class="${st.status}"><figcaption><b>${i + 1}. ${esc(st.action)}</b> ${esc(nice(st.target))} ${st.value ? `“${esc(st.value)}”` : ""}<span>${esc(st.detail)}</span></figcaption>
          ${st.shot ? `<img src="${shot(st.shot)}" alt="Screen after step ${i + 1}" loading="lazy" onclick="zoom(this.src)">` : ""}</figure>`).join("")}</div>`;
      } else if (ev.note) body += `<p>${esc(ev.note)}</p>`;
      return `<section class="card reqcard" id="rq-${esc(r.rid)}" style="--rc:${RSTAT[r.status][1]}"><h2><span><span class="rpill" style="background:${RSTAT[r.status][1]}">${RSTAT[r.status][0]}</span> ${esc(r.rid)}: ${esc(r.text)}</span>
        <small>${{checks: "checks", scenario: "browser steps", scope: "scope", unknown: "not understood"}[r.kind]} · ${esc(r.source)}</small></h2>${body}</section>`; }).join("")}`;
}

// ------------------------------------------------------------------ issues
const pageShot = pid => ((cache.pages || []).find(p => p.id === pid)?.shots || {}).desktop;
async function issues() {
  const groups = cache.issues || (cache.issues = await api(`/api/scans/${S.id}/issues`));
  cache.pages = cache.pages || await api(`/api/scans/${S.id}/pages`);
  const cats = [...new Set(groups.map(g => g.category))];
  const draw = () => {
    const f = issueFilter, q = f.q.toLowerCase();
    const shown = groups.filter(g => (f.cat === "all" || g.category === f.cat) && (f.sev === "all" || g.severity === f.sev)
      && (!q || (g.title + " " + g.pages.map(p => p.path).join(" ")).toLowerCase().includes(q)));
    $("#list").innerHTML = shown.map((g, i) => `<details class="issue" style="--sc:var(--${g.severity})" ${i < 1 && !q ? "open" : ""}>
      <summary><span class="pill ${g.severity}">${g.severity}</span><span class="t">${esc(g.title)}</span><span class="cat" style="--cc:var(--c-${g.category})">${g.category_label}</span>
        <span class="c">${g.page_count} page${g.page_count === 1 ? "" : "s"} · ${g.instances}</span></summary>
      <div class="body"><div class="fixbox"><b>How to fix</b>${esc(g.fix)}</div><div class="where">${g.pages.map(p => `<div>
        <div class="pg">${p.page_id ? `<a href="javascript:openPage(${p.page_id})">${esc(p.path)}</a>` : `<b>${esc(p.path)}</b>`}<div class="muted" style="font-size:.76rem">${p.items.length} instance${p.items.length === 1 ? "" : "s"}</div></div>
        <div>${p.items.slice(0, 8).map(it => `<div class="inst">${it.selector ? `<code>${esc(it.selector)}</code>` : ""}${it.snippet ? `<span class="s">${esc(it.snippet)}</span>` : ""}
          ${it.detail ? `<span class="d">${esc(it.detail)}</span>` : ""}${it.crop ? `<img src="/shots/${S.id}/${esc(it.crop)}" alt="The element on the page" loading="lazy" onclick="zoom(this.src)">` : ""}
          ${isQA() ? `<button type="button" class="link bugbtn" onclick="reportBug(${bugSource({title: g.title + (p.path && p.path !== "Whole site" ? " on " + p.path : ""), severity: it.severity || g.severity, rule: g.rule,
            page_url: p.url || S.url, selector: it.selector, snippet: it.snippet, scan_id: S.id, images: [it.crop, pageShot(p.page_id)],
            description: (it.detail || "") + "\n\nHow to fix: " + g.fix, expected: "The check passes", actual: it.detail || g.title})})">Report bug</button>` : ""}</div>`).join("")}
          ${p.items.length > 8 ? `<span class="muted">+ ${p.items.length - 8} more</span>` : ""}</div></div>`).join("")}</div></div></details>`).join("") || `<p class="empty">No issues match these filters.</p>`;
  };
  $("#main").innerHTML = `${header()}<div class="filters" role="toolbar" aria-label="Filter issues">
    <input type="search" id="q" placeholder="Search issues or pages" value="${esc(issueFilter.q)}" aria-label="Search issues">
    ${["all", ...cats].map(c => `<button class="fchip" data-cat="${c}" aria-pressed="${issueFilter.cat === c}">${c === "all" ? "All categories" : catLabel(c)}</button>`).join("")}
    <span style="width:10px"></span>${["all", ...SEV].map(s => `<button class="fchip" data-sev="${s}" aria-pressed="${issueFilter.sev === s}">${s === "all" ? "Any severity" : s}</button>`).join("")}</div>
    <div id="list"></div>`;
  document.querySelectorAll("[data-cat]").forEach(b => b.onclick = () => { issueFilter.cat = b.dataset.cat; document.querySelectorAll("[data-cat]").forEach(x => x.setAttribute("aria-pressed", x === b)); draw(); });
  document.querySelectorAll("[data-sev]").forEach(b => b.onclick = () => { issueFilter.sev = b.dataset.sev; document.querySelectorAll("[data-sev]").forEach(x => x.setAttribute("aria-pressed", x === b)); draw(); });
  $("#q").oninput = e => { issueFilter.q = e.target.value; draw(); };
  draw();
}

// ------------------------------------------------------------------ pages
async function pages() {
  const rows = cache.pages || (cache.pages = await api(`/api/scans/${S.id}/pages`));
  const cats = Object.keys((S.scores || {}).categories || {});
  const cols = [["path", "Page"], ["status", "Status"], ["score", "Score"], ...cats.map(c => [c, catLabel(c)]), ["load_ms", "Load"], ["bytes", "Size"], ["issues", "Issues"]];
  const val = (r, k) => k === "issues" ? SEV.reduce((n, s, i) => n + r.issues[s] * (4 - i) * 100, 0) : cats.includes(k) ? (r.scores || {})[k] ?? -1 : r[k] ?? -1;
  const draw = () => {
    const sorted = [...rows].sort((a, b) => { const x = val(a, sortBy.key), y = val(b, sortBy.key); return (x > y ? 1 : x < y ? -1 : 0) * sortBy.dir; });
    $("#tbl").innerHTML = `<table class="pt"><thead><tr>${cols.map(([k, l]) => `<th scope="col" data-k="${k}" ${sortBy.key === k ? `aria-sort="${sortBy.dir > 0 ? "ascending" : "descending"}"` : ""}>${l}</th>`).join("")}</tr></thead>
      <tbody>${sorted.map(r => `<tr onclick="openPage(${r.id})" tabindex="0" onkeydown="if(event.key==='Enter')openPage(${r.id})"><td class="path" title="${esc(r.url)}">${esc(r.path)}</td>
        <td>${r.status >= 400 || !r.status ? `<b style="color:var(--fail)">${r.status || "none"}</b>` : r.status}</td>
        <td><span class="score ${cls(r.score)}">${r.score ?? "–"}</span></td>
        ${cats.map(c => { const v = (r.scores || {})[c]; return `<td>${v == null ? "<span class='muted'>–</span>" : `<span class="mini ${cls(v)}">${v}</span>`}</td>`; }).join("")}
        <td>${ms(r.load_ms)}</td><td>${kb(r.bytes)}</td>
        <td><span class="dots">${SEV.map(s => r.issues[s] ? `<i style="background:var(--${s})" title="${r.issues[s]} ${s}">${r.issues[s]}</i>` : "").join("") || "<span class='muted'>none</span>"}</span></td></tr>`).join("")}</tbody></table>`;
    document.querySelectorAll("#tbl th").forEach(th => th.onclick = () => { sortBy = {key: th.dataset.k, dir: sortBy.key === th.dataset.k ? -sortBy.dir : 1}; draw(); });
  };
  $("#main").innerHTML = `${header()}<p class="muted" style="margin-top:-6px">${rows.length} pages. Click a column to sort, or a row for screenshots, metrics and every check.</p><div class="tablewrap" id="tbl"></div>`;
  draw();
}

async function openPage(pid) {
  const p = await api(`/api/scans/${S.id}/pages/${pid}`);
  const byCat = {};
  p.results.forEach(r => (byCat[r.category] ||= []).push(r));
  const ord = {fail: 0, warn: 1, pass: 2};
  const d = $("#drawer"), sh = p.shots || {};
  d.innerHTML = `<header><h2>${esc(p.path)}</h2><div class="actions"><a class="btn" href="${esc(p.url)}" target="_blank" rel="noopener">Open page</a><button class="btn" id="dx">Close</button></div></header>
    <div class="body">
      ${p.error ? `<div class="card" style="border-color:var(--fail)">${esc(p.error)}</div>` : ""}
      ${sh.desktop || sh.mobile ? `<div class="shots">${sh.desktop ? `<figure><img src="/shots/${S.id}/${esc(sh.desktop)}" alt="Desktop screenshot" onclick="zoom(this.src)"><figcaption>Desktop 1366px</figcaption></figure>` : ""}
        ${sh.mobile ? `<figure><img src="/shots/${S.id}/${esc(sh.mobile)}" alt="Phone screenshot" onclick="zoom(this.src)"><figcaption>Phone 375px</figcaption></figure>` : ""}</div>` : ""}
      <div class="metrics"><div><b>${p.status || "–"}</b><span>HTTP status</span></div><div><b>${ms(p.load_ms)}</b><span>full load</span></div><div><b>${ms(p.ttfb)}</b><span>server response</span></div>
        <div><b>${ms(p.lcp)}</b><span>main content (LCP)</span></div><div><b>${p.cls ?? "–"}</b><span>layout shift (CLS)</span></div><div><b>${kb(p.bytes)}</b><span>${p.requests || "–"} requests</span></div></div>
      ${Object.keys(p.scores || {}).length ? `<div class="card"><div class="catbars">${ordered(p.scores).map(([c, v]) => `<span class="cat" style="--cc:var(--c-${c})">${catLabel(c)}</span>
        <div class="track"><i style="width:${v}%;background:var(--c-${c})"></i></div><b class="${cls(v)}">${v}</b>`).join("")}</div></div>` : ""}
      ${p.issues.length ? `<div class="card"><h2>What's wrong here <small>${p.issues.length} instance(s)</small></h2>${p.issues.map(i => `<div class="inst" style="padding:8px 0;border-bottom:1px solid var(--line)">
        <span><span class="pill ${i.severity}">${i.severity}</span> <b>${esc(i.title)}</b></span>${i.selector ? `<code>${esc(i.selector)}</code>` : ""}
        ${i.snippet ? `<span class="s">${esc(i.snippet)}</span>` : ""}${i.detail ? `<span class="d">${esc(i.detail)}</span>` : ""}
        ${i.crop ? `<img src="/shots/${S.id}/${esc(i.crop)}" alt="The element" onclick="zoom(this.src)">` : ""}
        ${isQA() ? `<button type="button" class="link bugbtn" onclick="reportBug(${bugSource({title: i.title + " on " + p.path, severity: i.severity, rule: i.rule, page_url: p.url, selector: i.selector,
          snippet: i.snippet, scan_id: S.id, images: [i.crop, (p.shots || {}).desktop], description: (i.detail || "") + "\n\nHow to fix: " + i.fix, expected: "The check passes", actual: i.detail || i.title})})">Report bug</button>` : ""}</div>`).join("")}</div>` : ""}
      <div class="card"><h2>Every check on this page <small>${p.results.filter(r => r.status === "pass").length} of ${p.results.length} passed</small></h2>
        <div class="checks">${ordered(byCat).map(([c, rs]) => `<div><h4><span class="cat" style="--cc:var(--c-${c})">${catLabel(c)}</span></h4>
          ${rs.sort((a, b) => ord[a.status] - ord[b.status]).map(r => `<p class="${r.status}">${esc(r.title)}</p>`).join("")}</div>`).join("")}</div></div>
    </div>`;
  d.classList.add("open"); d.setAttribute("aria-hidden", "false");
  $("#dx").onclick = closeDrawer; $("#dx").focus();
}
function closeDrawer() { const d = $("#drawer"); d.classList.remove("open"); d.setAttribute("aria-hidden", "true"); }
function zoom(src) { $("#zoom img").src = src; $("#zoom").showModal(); }
$("#zoom").onclick = () => $("#zoom").close();
document.addEventListener("keydown", e => { if (e.key === "Escape") closeDrawer(); });

// ------------------------------------------------------------------ site map
async function sitemap() {
  const rows = cache.pages || (cache.pages = await api(`/api/scans/${S.id}/pages`));
  const root = {kids: {}, page: null};
  rows.forEach(r => {
    const parts = r.path.split("/").filter(Boolean);
    let n = root;
    parts.forEach(part => { n = n.kids[part] ||= {kids: {}, page: null}; });
    if (parts.length) n.page = r; else root.page = r;
  });
  const color = p => !p ? "var(--line)" : !p.status || p.status >= 400 ? "var(--fail)" : p.score >= 90 ? "var(--pass)" : p.score >= 70 ? "var(--warn)" : "var(--fail)";
  const node = (name, n) => `<li>${n.page ? `<button class="node" onclick="openPage(${n.page.id})"><span class="sq" style="background:${color(n.page)}"></span>
      <span class="p">${esc(name)}</span><span class="ttl">${esc(n.page.title || (n.page.status >= 400 ? "HTTP " + n.page.status : ""))}</span>
      ${n.page.score != null ? `<span class="score ${cls(n.page.score)}">${n.page.score}</span>` : ""}</button>` : `<span class="folder">${esc(name)}/</span>`}
    ${Object.keys(n.kids).length ? `<ul>${Object.entries(n.kids).sort().map(([k, v]) => node(k, v)).join("")}</ul>` : ""}</li>`;
  const ok = rows.filter(r => r.score >= 90).length, mid = rows.filter(r => r.score >= 70 && r.score < 90).length;
  $("#main").innerHTML = `${header()}<div class="grid" style="grid-template-columns:1fr 260px">
    <div class="card tree"><ul>${node(new URL(S.url).host, root)}</ul></div>
    <div class="card"><h2>Health of ${rows.length} pages</h2>${Charts.donut([{label: "Healthy (90+)", value: ok, color: Charts.css("--pass")}, {label: "Needs work (70–89)", value: mid, color: Charts.css("--warn")},
      {label: "Poor or broken", value: rows.length - ok - mid, color: Charts.css("--fail")}], {size: 170, center: rows.length, sub: "pages"})}
      <div class="legend"><span><i style="background:var(--pass)"></i>Healthy ${ok}</span><span><i style="background:var(--warn)"></i>Needs work ${mid}</span><span><i style="background:var(--fail)"></i>Poor or broken ${rows.length - ok - mid}</span></div></div></div>`;
}

// ------------------------------------------------------------------ compare
async function compare() {
  const all = (await api("/api/scans")).filter(s => s.site === S.site && s.id !== S.id && s.status !== "running" && s.started < S.started);
  if (!all.length) { $("#main").innerHTML = `${header()}<div class="card empty">This is the first scan of ${esc(S.site)}. Fix some issues, then press <b>Scan again</b> to see what got better and what broke.</div>`; return; }
  const other = cache.cmpWith || all[0].id;
  const c = await api(`/api/scans/${S.id}/compare/${other}`);
  const now = c.scores.now || {}, before = c.scores.before || {};
  const d = (a, b) => a == null || b == null ? "" : a === b ? `<span class="delta muted">±0</span>` : `<span class="delta ${a > b ? "up" : "down"}">${a > b ? "+" : ""}${a - b}</span>`;
  const list = (gs, empty) => gs.length ? `<ul class="cmplist">${gs.map(g => `<li><span class="pill ${g.severity}">${g.severity}</span> <b>${esc(g.title)}</b> <span class="muted">(${g.items.length})</span>
    <div class="w">${g.items.slice(0, 5).map(i => esc(i.path + (i.where ? "  " + i.where : ""))).join("<br>")}${g.items.length > 5 ? "<br>…" : ""}</div></li>`).join("")}</ul>` : `<p class="empty">${empty}</p>`;
  $("#main").innerHTML = `${header()}<div class="card" style="margin-bottom:16px;display:flex;gap:12px;align-items:center;flex-wrap:wrap">
    <label for="cmp"><b>Compare with</b></label><select id="cmp" style="padding:7px;border-radius:7px;border:1px solid var(--line);background:var(--bg)">
      ${all.map(s => `<option value="${s.id}" ${s.id === other ? "selected" : ""}>${esc(s.started)} · ${MODE[s.mode]} · ${(s.scores || {}).overall ?? "–"}</option>`).join("")}</select></div>
    <div class="grid g3">
      <div class="card"><h2>Scores</h2><div class="catbars"><span><b>Overall</b></span><span class="muted">${before.overall ?? "–"} → <b>${now.overall ?? "–"}</b></span>${d(now.overall, before.overall)}
        ${Object.keys({...now.categories, ...before.categories}).map(k => `<span class="cat" style="--cc:var(--c-${k})">${catLabel(k)}</span><span class="muted">${before.categories?.[k] ?? "–"} → <b>${now.categories?.[k] ?? "–"}</b></span>${d(now.categories?.[k], before.categories?.[k])}`).join("")}</div>
        <p class="muted" style="margin-top:14px">${c.still} issue(s) unchanged${c.pages_added.length ? ` · ${c.pages_added.length} new page(s)` : ""}${c.pages_removed.length ? ` · ${c.pages_removed.length} page(s) gone` : ""}</p></div>
      <div class="card"><h2 style="color:var(--pass)">Fixed since then <small>${c.fixed.reduce((n, g) => n + g.items.length, 0)}</small></h2>${list(c.fixed, "Nothing fixed yet.")}</div>
      <div class="card"><h2 style="color:var(--fail)">New problems <small>${c.new.reduce((n, g) => n + g.items.length, 0)}</small></h2>${list(c.new, "No new problems. Nothing broke.")}</div></div>`;
  $("#cmp").onchange = e => { cache.cmpWith = e.target.value; compare(); };
}

// ------------------------------------------------------------------ details: settings (downloads are buttons in the header)
function scanSettings() {
  const st = {...(S.settings || {})}; if (st.password) st.password = "••••••";
  $("#main").innerHTML = `${header()}<div class="grid g2">
    <div class="card"><h2>Scan settings</h2><p class="muted mono" style="font-size:.8rem;word-break:break-all">${esc(JSON.stringify(st))}</p>
      ${isAdmin() ? `<button class="btn" onclick="delScan()" style="color:var(--fail)">Delete this scan</button>` : ""}</div>
    <div class="card"><h2>Run the test code yourself</h2><p>The <b>Test code</b> button downloads a Pytest + Playwright file that locks in what works today. Run it after every change:</p>
      <pre class="mono" style="background:var(--sunk);padding:10px;border-radius:8px;font-size:.78rem;overflow:auto">pip install pytest playwright
python -m playwright install chromium
pytest test_${esc(S.host.replace(/\W/g, "_"))}.py -v</pre>
      <p class="muted" style="font-size:.84rem">Want it in a browser instead of a PDF? <a href="/api/scans/${S.id}/report" target="_blank" rel="noopener">Open the report</a>${S.requirements ? ` · <a href="/api/scans/${S.id}/requirements-report" target="_blank" rel="noopener">Open the requirements report</a>` : ""}</p></div></div>`;
}
async function delScan() { if (!confirm("Delete this scan and its screenshots?")) return; await api("/api/scans/" + S.id, {method: "DELETE"}); location.hash = "#/start"; }

(async () => { await loadMe(); META = await api("/api/meta"); route(); })();
