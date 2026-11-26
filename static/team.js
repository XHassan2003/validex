// Validex: login-aware team features (dashboards, bugs, users)
let USER = null, ROLES = {}, TEAM = [], BUGSRC = [], bugFilter = {status: "open", severity: "", assignee: "", mine: false, q: ""};
const ST_LABEL = {new: "New", assigned: "Assigned", in_progress: "In progress", fixed: "Fixed · awaiting tester", reopened: "Reopened", closed: "Closed"};
const ST_COLOR = {new: "var(--minor)", assigned: "#2563EB", in_progress: "#7C3AED", fixed: "var(--accent)", reopened: "var(--fail)", closed: "var(--pass)"};
const isQA = () => USER && (USER.role === "qa" || USER.role === "admin");
const isAdmin = () => USER && USER.role === "admin";
// Everyone tests websites (black box). Testing code (white box) needs the source, so it is for developers and admins.
const canWhite = () => USER && (USER.role === "dev" || USER.role === "admin");
const canCase = type => !!USER && (type === "blackbox" || canWhite());
const stPill = s => `<span class="spill" style="background:${ST_COLOR[s]}">${ST_LABEL[s] || s}</span>`;
const ago = t => { if (!t) return ""; const d = (Date.now() - new Date(t.replace(" ", "T"))) / 1000;
  return d < 60 ? "just now" : d < 3600 ? Math.floor(d / 60) + " min ago" : d < 86400 ? Math.floor(d / 3600) + " h ago" : Math.floor(d / 86400) + " d ago"; };

async function loadMe() {
  const d = await api("/api/me");
  USER = d.user; ROLES = d.roles;
  $("#me").innerHTML = `<span class="av">${esc((USER.name || "?").replace(/[^\p{L}\s]/gu, "").split(/\s+/).filter(Boolean).map(w => w[0]).slice(0, 2).join("").toUpperCase() || "?")}</span>
    <span class="who"><b>${esc(USER.name)}</b><small>${esc(ROLES[USER.role])}</small></span><button class="lo" id="logout" title="Log out">Log out</button>`;
  $("#logout").onclick = async () => { await api("/api/auth/logout", {method: "POST"}); location.href = "/login"; };
  return d;
}
function themeSwitch() {
  const cur = () => { try { return localStorage.getItem("vx-theme") || "auto"; } catch { return "auto"; } };
  const paint = () => document.querySelectorAll("[data-th]").forEach(b => b.setAttribute("aria-pressed", b.dataset.th === cur()));
  document.querySelectorAll("[data-th]").forEach(b => b.onclick = () => {
    try { localStorage.setItem("vx-theme", b.dataset.th); } catch {}
    if (b.dataset.th === "auto") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = b.dataset.th;
    paint(); });
  paint();
}
themeSwitch();
async function loadTeam() { TEAM = await api("/api/users"); return TEAM; }

function gnav(active) {
  const items = [["home", "Home"], ["dashboard", "Dashboard"], ["reports", "Reports"], ["tests", "Test cases"], ...(canWhite() ? [["code", "Code (white box)"]] : []), ["bugs", "Bugs"], ...(isAdmin() ? [["users", "User management"]] : [])];
  $("#gnav").innerHTML = items.map(([k, l]) => `<a href="#/${k}" ${active === k ? 'aria-current="page"' : ""}>${l}${k === "bugs" && USER._open ? `<span class="n">${USER._open}</span>` : ""}</a>`).join("");
}

// ------------------------------------------------------------------ dashboard per role
async function home() {
  const here = location.hash;
  const [d, scans, tcs, codes] = await Promise.all([api("/api/me"), api("/api/scans"), api("/api/testcases/stats"), api("/api/code")]);
  if (location.hash !== here) return;   // the user moved on while this was loading
  const st = d.stats; USER._open = st.open; gnav("home");
  if (USER.role !== "admin") return roleHome(st, scans, tcs, codes, here);   // testers and developers get a short home; admins keep the team dashboard
  const mine = st.mine || {};
  const hour = new Date().getHours(), hi = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const bs = st.by_status, total = st.total || 0;
  let kpis, todo;
  if (USER.role === "dev") {
    kpis = [["Assigned to me", mine.assigned, "fail"], ["Fixed, waiting for a tester", mine.fixed, "pass"], ["Reopened (all)", bs.reopened, "warn"], ["Open bugs (team)", st.open, ""]];
    todo = {title: "My open bugs", q: `/api/bugs?mine=1&status=open`, empty: "Nothing assigned to you right now."};
  } else {
    kpis = [["Open bugs", st.open, "fail"], ["Fixed, awaiting your check", bs.fixed, "warn"], ["Closed this week", st.closed_week, "pass"], ["Reopen rate", st.reopen_rate == null ? "–" : st.reopen_rate + "%", ""],
            ["Avg. time to fix", st.avg_fix_hours == null ? "–" : st.avg_fix_hours < 1 ? Math.max(1, Math.round(st.avg_fix_hours * 60)) + " min" : st.avg_fix_hours + " h", ""], ["Scans run", scans.length, ""]];
    todo = {title: "Fixed: re-test, then close or reopen", q: `/api/bugs?status=fixed`, empty: "No fixes waiting for a tester."};
  }
  const list = await api(todo.q);
  if (location.hash !== here) return;
  const maxP = Math.max(1, ...st.people.map(p => p.open + p.fixed + p.closed));
  const sevMax = Math.max(1, ...Object.values(st.by_severity));
  $("#main").innerHTML = `<div class="top"><div><h1>${hi}, ${esc(USER.name.split(" ")[0])}</h1><div class="sub">Team overview</div></div>
    <div class="actions">${isQA() ? `<button class="btn" onclick="bugForm({})">Report a bug</button><a class="btn primary" href="#/start">Start testing</a>` : `<a class="btn" href="#/bugs" onclick="bugFilter.mine = true">My bugs</a><a class="btn primary" href="#/start">Start testing</a>`}</div></div>
    <div class="grid" style="grid-template-columns:repeat(${kpis.length},1fr);margin-bottom:16px">${kpis.map(([l, v, c]) => `<div class="kpi ${c}"><b>${v ?? 0}</b><span>${l}</span></div>`).join("")}</div>
    <div class="grid g4" style="margin-bottom:16px">${[["tests", "Test cases", tcs.total, `${tcs.by_status.pass} passed · ${tcs.by_status.fail} failed · ${tcs.by_status.not_run} not run`],
        ["tests", "Test pass rate", tcs.pass_rate == null ? "–" : tcs.pass_rate + "%", `${tcs.runs_week} runs this week`],
        ["code", "Code uploads (white box)", codes.length, `${codes.reduce((n, c) => n + c.functions, 0)} functions · ${codes.reduce((n, c) => n + c.issues, 0)} code issues`],
        ["start", "Website scans (black box)", scans.length, scans[0] ? `latest score ${(scans[0].scores || {}).overall ?? "–"}` : "none yet"]]
      .map(([h, l, v, sub]) => `<a class="kpi linkkpi" href="#/${h}"><b>${v}</b><span>${l}</span><small>${sub}</small></a>`).join("")}</div>
    <div class="grid g3">
      <div class="card" style="display:flex;flex-direction:column;align-items:center"><h2 style="align-self:stretch">Bugs by status <small>${total} total</small></h2>
        ${Charts.donut(Object.entries(bs).map(([k, v]) => ({label: ST_LABEL[k], value: v, color: getComputedStyle(document.documentElement).getPropertyValue(ST_COLOR[k].replace(/var\((.*)\)/, "$1")).trim() || ST_COLOR[k]})), {center: st.open, sub: "open"})}
        <div class="legend">${Object.entries(bs).filter(([, v]) => v).map(([k, v]) => `<span><i style="background:${ST_COLOR[k]}"></i>${ST_LABEL[k]} ${v}</span>`).join("") || "<span>No bugs yet</span>"}</div></div>
      <div class="card"><h2>Open bugs by severity</h2><div class="catbars">${SEV.map(s => `<span class="pill ${s}" style="justify-self:start">${s}</span>
        <div class="track"><i style="width:${100 * st.by_severity[s] / sevMax}%;background:var(--${s})"></i></div><b>${st.by_severity[s]}</b>`).join("")}</div>
        <h2 style="margin-top:20px">By developer</h2>${st.people.length ? `<div class="hbars">${st.people.map(p => `<span class="p" style="font-family:inherit">${esc(p.name)}</span>
          <div class="track" style="display:flex;overflow:hidden"><i style="width:${100 * p.open / maxP}%;background:var(--fail)" title="open ${p.open}"></i><i style="width:${100 * p.fixed / maxP}%;background:var(--accent)" title="fixed ${p.fixed}"></i><i style="width:${100 * p.closed / maxP}%;background:var(--pass)" title="closed ${p.closed}"></i></div>
          <span class="v">${p.open} open</span>`).join("")}</div>` : `<p class="muted">No bugs assigned yet.</p>`}</div>
      <div class="card"><h2>Recent activity</h2><ul class="feed">${st.recent.map(e => `<li style="cursor:pointer" onclick="location.hash='#/bug/${e.bug_id}'"><span><b>${esc(e.user || "Someone")}</b> ${activityText(e)} <span class="muted">#${e.bug_id} ${esc(e.title)}</span></span>
        <span class="muted" style="white-space:nowrap">${ago(e.created)}</span></li>`).join("") || "<li class='muted'>No activity yet.</li>"}</ul></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><h2>${todo.title} <a href="#/bugs" style="font-size:.8rem">All bugs</a></h2>${bugRows(list.slice(0, 8)) || `<p class="empty">${todo.empty}</p>`}</div>
      <div class="card"><h2>Recent scans ${isQA() ? `<a href="#/start" style="font-size:.8rem">Start testing</a>` : ""}</h2><ul class="toplist">${scans.slice(0, 6).map(s => `<li style="cursor:pointer" onclick="location.hash='#/scan/${s.id}'">
        <span class="score ${cls((s.scores || {}).overall)}" style="min-width:34px;font-size:1.1rem">${(s.scores || {}).overall ?? "–"}</span><span class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(s.url)}</span>
        <span class="muted" style="font-size:.78rem">${esc(s.started.slice(5, 16))}</span></li>`).join("") || `<li class="empty">No scans yet.</li>`}</ul></div></div>`;
}
// ------------------------------------------------------------------ short home for testers and developers
async function roleHome(st, scans, tcs, codes, here) {
  const dev = USER.role === "dev", mine = st.mine || {}, bs = st.by_status || {};
  const hour = new Date().getHours(), hi = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const todo = dev ? {title: "My open bugs", q: "/api/bugs?mine=1&status=open", empty: "Nothing assigned to you right now.", more: "#/bugs", mine: true}
                   : {title: "Fixed bugs to re-test", q: "/api/bugs?status=fixed", empty: "No fixes waiting for you to re-test.", more: "#/bugs", mine: false};
  const list = await api(todo.q);
  if (location.hash !== here) return;
  const kpis = dev ? [["Assigned to me", mine.assigned, "fail"], ["Reopened", bs.reopened, "warn"], ["Fixed, waiting for a tester", mine.fixed, "pass"]]
                   : [["Open bugs", st.open, "fail"], ["Waiting for your re-test", bs.fixed, "warn"], ["Test pass rate", tcs.pass_rate == null ? "–" : tcs.pass_rate + "%", "pass"]];
  // Black-box and white-box runs in one list, newest first.
  const runs = [...scans.map(s => ({when: s.started, href: `#/scan/${s.id}`, kind: "Black box", name: s.url, score: s.status === "running" ? "…" : (s.scores || {}).overall, issues: null})),
                ...codes.map(c => ({when: c.created || "", href: `#/code/${c.id}`, kind: "White box", name: c.name, score: null, issues: c.issues}))]
    .filter(r => canWhite() || r.kind === "Black box").sort((a, b) => b.when.localeCompare(a.when)).slice(0, 6);
  const card = (k, title, text, ok) => ok ? `<a class="card startcard" href="#/start/${k}"><b>${title}</b><span>${text}</span><span class="go">Start →</span></a>`
    : `<div class="card startcard off"><b>${title}</b><span>${text}</span><small>Testing code needs the source code, so it is for developers and admins.</small></div>`;
  $("#main").innerHTML = `<div class="top"><div><h1>${hi}, ${esc(USER.name.split(" ")[0])}</h1><div class="sub">${esc(ROLES[USER.role])}</div></div>
    <div class="actions">${dev ? "" : `<button class="btn" onclick="bugForm({})">Report a bug</button>`}</div></div>
    <div class="grid g2 startcards" style="margin-bottom:16px">${dev
      ? card("white", "Test my code", "Find problems in the code, test functions with your own inputs and see coverage.", true) + card("black", "Test a website", "Check a site from the outside, the way a user would. UI, functional or both.", true)
      : card("black", "Test a website", "Check a site from the outside, the way a user would. UI, functional or both.", true) + card("white", "Test code", "Find problems in the code and test its functions and routes.", canWhite())}</div>
    <div class="grid" style="grid-template-columns:repeat(${kpis.length},1fr);margin-bottom:16px">${kpis.map(([l, v, c]) => `<div class="kpi ${c}"><b>${v ?? 0}</b><span>${l}</span></div>`).join("")}</div>
    <div class="grid g2">
      <div class="card"><h2>${todo.title} <a href="${todo.more}" style="font-size:.8rem" ${todo.mine ? `onclick="bugFilter.mine = true"` : ""}>All bugs</a></h2>${bugRows(list.slice(0, 8)) || `<p class="empty">${todo.empty}</p>`}</div>
      <div class="card"><h2>${canWhite() ? "Recent tests" : "Recent website tests"}</h2><ul class="toplist">${runs.map(r => `<li style="cursor:pointer" onclick="location.hash='${r.href}'">
        ${r.score !== null ? `<span class="score ${cls(r.score)}" style="min-width:34px;font-size:1.1rem">${r.score ?? "–"}</span>` : `<span class="${r.issues ? "s-bad" : "s-good"}" style="min-width:34px;font-size:.74rem;font-weight:700;line-height:1.15;text-align:center">${r.issues}<br>issue${r.issues === 1 ? "" : "s"}</span>`}
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><span class="tpill t-${r.kind === "Black box" ? "blackbox" : "whitebox"}">${r.kind}</span> <span class="mono">${esc(r.name)}</span></span>
        <span class="muted" style="font-size:.78rem">${esc(r.when.slice(5, 16))}</span></li>`).join("") || `<li class="empty">Nothing tested yet. Pick one of the options above to start.</li>`}</ul></div></div>`;
}

function activityText(e) {
  if (e.kind === "created") return "reported";
  if (e.kind === "assigned") return "assigned";
  if (e.kind === "comment") return "commented on";
  if (e.kind === "retest") return `re-tested (${e.to_status === "pass" ? "passed" : e.to_status === "fail" ? "still failing" : "inconclusive"})`;
  if (e.kind === "edited") return "edited";
  return `moved to <b>${ST_LABEL[e.to_status] || e.to_status}</b>`;
}
function bugRows(rows) {
  if (!rows.length) return "";
  return `<div class="tablewrap" style="border:0"><table class="pt"><thead><tr><th>#</th><th>Bug</th><th>Severity</th><th>Status</th><th>Assignee</th><th>Updated</th></tr></thead><tbody>
    ${rows.map(b => `<tr onclick="location.hash='#/bug/${b.id}'" tabindex="0" onkeydown="if(event.key==='Enter')location.hash='#/bug/${b.id}'"><td class="mono">${b.id}</td>
      <td style="white-space:normal;min-width:220px"><b>${esc(b.title)}</b>${b.path ? `<div class="mono muted" style="font-size:.74rem">${esc(b.path)}</div>` : ""}</td>
      <td><span class="pill ${b.severity}">${b.severity}</span></td><td>${stPill(b.status)}${b.reopen_count ? ` <span class="muted" style="font-size:.74rem">↻${b.reopen_count}</span>` : ""}</td>
      <td>${esc(b.assignee || "–")}</td><td class="muted">${ago(b.updated)}</td></tr>`).join("")}</tbody></table></div>`;
}

// ------------------------------------------------------------------ bug list
async function bugsView() {
  gnav("bugs");
  await loadTeam();
  const devs = TEAM.filter(u => u.role === "dev" || u.role === "admin");
  const draw = async () => {
    const f = bugFilter, qs = new URLSearchParams();
    if (f.status) qs.set("status", f.status); if (f.severity) qs.set("severity", f.severity);
    if (f.assignee) qs.set("assignee", f.assignee); if (f.mine) qs.set("mine", "1"); if (f.q) qs.set("q", f.q);
    const rows = await api("/api/bugs?" + qs);
    $("#blist").innerHTML = bugRows(rows) || `<div class="card empty">No bugs match these filters.</div>`;
  };
  $("#main").innerHTML = `<div class="top"><div><h1>Bugs</h1><div class="sub">Reported by testers, fixed by developers, verified by testers</div></div>
    <div class="actions"><a class="btn" href="/api/bug-report" target="_blank" rel="noopener">Bug report</a><a class="btn" href="/api/bug-report.pdf">Bug report PDF</a>
    ${isQA() ? `<button class="btn primary" onclick="bugForm({})">Report a bug</button>` : ""}</div></div>
    <div class="filters" role="toolbar" aria-label="Filter bugs">
      ${[["open", "Open"], ["new", "New"], ["assigned", "Assigned"], ["in_progress", "In progress"], ["fixed", "Fixed"], ["reopened", "Reopened"], ["closed", "Closed"], ["", "All"]]
        .map(([k, l]) => `<button class="fchip" data-st="${k}" aria-pressed="${bugFilter.status === k}">${l}</button>`).join("")}
      <select id="fsev" aria-label="Severity"><option value="">Any severity</option>${SEV.map(s => `<option ${bugFilter.severity === s ? "selected" : ""}>${s}</option>`).join("")}</select>
      <select id="fas" aria-label="Assignee"><option value="">Anyone</option>${devs.map(u => `<option value="${u.id}" ${+bugFilter.assignee === u.id ? "selected" : ""}>${esc(u.name)}</option>`).join("")}</select>
      <label class="fchip" style="display:inline-flex;gap:6px;align-items:center"><input type="checkbox" id="fmine" ${bugFilter.mine ? "checked" : ""}> Assigned to me</label>
      <input type="search" id="fq" placeholder="Search bugs" value="${esc(bugFilter.q)}" aria-label="Search bugs"></div>
    <div id="blist" class="card" style="padding:6px 8px"></div>`;
  document.querySelectorAll("[data-st]").forEach(b => b.onclick = () => { bugFilter.status = b.dataset.st; document.querySelectorAll("[data-st]").forEach(x => x.setAttribute("aria-pressed", x === b)); draw(); });
  $("#fsev").onchange = e => { bugFilter.severity = e.target.value; draw(); };
  $("#fas").onchange = e => { bugFilter.assignee = e.target.value; draw(); };
  $("#fmine").onchange = e => { bugFilter.mine = e.target.checked; draw(); };
  let t; $("#fq").oninput = e => { clearTimeout(t); t = setTimeout(() => { bugFilter.q = e.target.value; draw(); }, 300); };
  draw();
}

// ------------------------------------------------------------------ bug detail
async function bugView(id) {
  gnav("bugs");
  let b;
  try { b = await api("/api/bugs/" + id); } catch { $("#main").innerHTML = `<div class="card empty">Bug #${esc(id)} doesn't exist.</div>`; return; }
  await loadTeam();
  const devs = TEAM.filter(u => (u.role === "dev" || u.role === "admin") && u.active);
  const owner = b.assignee_id === USER.id || isAdmin();
  const can = {
    assign: isQA() && b.status !== "closed", start: owner && ["assigned", "reopened"].includes(b.status),
    fixed: owner && ["assigned", "in_progress", "reopened"].includes(b.status), close: isQA() && b.status !== "closed",
    reopen: isQA() && ["fixed", "closed"].includes(b.status), retest: isQA() && b.rule && b.page_url && b.status !== "closed"};
  const imgs = b.files.filter(f => f.image), docs = b.files.filter(f => !f.image);
  const running = b.retest && b.retest.status === "running";
  const step = ["new", "assigned", "in_progress", "fixed", "closed"], at = b.status === "reopened" ? 1 : step.indexOf(b.status);
  $("#main").innerHTML = `<div class="top"><div><div class="sub" style="margin:0 0 4px"><a href="#/bugs">Bugs</a> / #${b.id}</div>
      <h1>${esc(b.title)}</h1><div class="sub">${stPill(b.status)}<span class="pill ${b.severity}">${b.severity}</span>
      <span>Reported by ${esc(b.reporter || "–")} ${ago(b.created)}</span><span>· Assigned to <b>${esc(b.assignee || "nobody")}</b></span>${b.reopen_count ? `<span>· reopened ${b.reopen_count}×</span>` : ""}</div></div>
      <div class="actions">${isAdmin() ? `<button class="btn" id="bdel" style="color:var(--fail)">Delete</button>` : ""}</div></div>
    <ol class="lifecycle" aria-label="Bug progress">${["Reported", b.status === "reopened" ? "Reopened" : "Assigned", "In progress", "Fixed", "Closed"].map((l, i) => `<li class="${i < at || b.status === "closed" ? "done" : i === at ? "now" : ""}">${l}</li>`).join("")}</ol>
    ${b.status === "reopened" ? `<div class="card" style="border-left:4px solid var(--fail);margin-bottom:14px"><b>Reopened:</b> A tester found the fix didn't work. Back with ${esc(b.assignee || "the developer")}.</div>` : ""}
    <div class="grid" style="grid-template-columns:1fr 340px;align-items:start">
      <div class="grid">
        <div class="card"><h2>Details</h2><dl class="dl">
          ${b.page_url ? `<dt>Page</dt><dd><a href="${esc(b.page_url)}" target="_blank" rel="noopener" class="mono">${esc(b.page_url)}</a></dd>` : ""}
          ${b.rule_title ? `<dt>Found by check</dt><dd>${esc(b.rule_title)}${b.scan_id ? ` · <a href="#/scan/${esc(b.scan_id)}/issues">from scan</a>` : ""}</dd>` : ""}
          ${b.selector || b.snippet ? `<dt>Element</dt><dd>${b.selector ? `<code>${esc(b.selector)}</code>` : ""}<div class="mono muted" style="font-size:.76rem;word-break:break-all">${esc(b.snippet || "")}</div></dd>` : ""}
          ${b.description ? `<dt>Description</dt><dd style="white-space:pre-wrap">${esc(b.description)}</dd>` : ""}
          ${b.steps ? `<dt>Steps to reproduce</dt><dd style="white-space:pre-wrap">${esc(b.steps)}</dd>` : ""}
          ${b.expected ? `<dt>Expected</dt><dd>${esc(b.expected)}</dd>` : ""}${b.actual ? `<dt>Actual</dt><dd>${esc(b.actual)}</dd>` : ""}</dl></div>
        ${imgs.length || docs.length ? `<div class="card"><h2>Evidence and uploads <small>${b.files.length}</small></h2><div class="gallery">${imgs.map(f => `<figure><img src="/uploads/${esc(f.path)}" alt="${esc(f.name)}" onclick="zoom(this.src)" loading="lazy"><figcaption>${esc(f.name)}</figcaption></figure>`).join("")}</div>
          ${docs.length ? `<ul class="files">${docs.map(f => `<li><a href="/uploads/${esc(f.path)}" download>${esc(f.name)}</a></li>`).join("")}</ul>` : ""}</div>` : ""}
        <div class="card"><h2>History</h2><ol class="history">${b.events.map(e => `<li class="${e.kind}${e.kind === "retest" ? " " + e.to_status : ""}"><div class="hh"><b>${esc(e.user)}</b> <span class="muted">${esc(ROLES[e.user_role] || "")}</span> ${activityText(e)} <span class="muted">· ${esc(e.created.slice(0, 16))}</span></div>
          ${e.text && e.kind !== "created" ? `<div class="ht">${esc(e.text)}</div>` : ""}
          ${e.files.length ? `<div class="hf">${e.files.map(f => f.image ? `<img src="/uploads/${esc(f.path)}" alt="${esc(f.name)}" onclick="zoom(this.src)">` : `<a href="/uploads/${esc(f.path)}" download>${esc(f.name)}</a>`).join("")}</div>` : ""}</li>`).join("")}</ol></div>
      </div>
      <aside class="grid">
        <form class="card" id="actf"><h2>${owner && !isQA() ? "Your work" : "Actions"}</h2>
          ${can.assign ? `<label class="lbl" for="asg">Assign to</label><div style="display:flex;gap:6px"><select id="asg" style="flex:1">${devs.map(u => `<option value="${u.id}" ${u.id === b.assignee_id ? "selected" : ""}>${esc(u.name)} (${esc(ROLES[u.role])})</option>`).join("")}</select>
            <button type="button" class="btn" data-a="assign">Assign</button></div>` : ""}
          <label class="lbl" for="txt">Comment</label><textarea id="txt" rows="4" placeholder="${can.fixed ? "What did you change? (required when marking fixed)" : can.reopen ? "What still fails? (required to reopen)" : "Add a note"}"></textarea>
          <label class="lbl" for="fl">Attach files <span class="muted" style="font-weight:500">screenshots, logs, patches</span></label><input type="file" id="fl" multiple>
          <div class="abtns">
            ${can.start ? `<button type="button" class="btn" data-a="start">Start working</button>` : ""}
            ${can.fixed ? `<button type="button" class="btn primary" data-a="fixed">Mark fixed</button>` : ""}
            ${can.retest ? `<button type="button" class="btn" data-a="retest" ${running ? "disabled" : ""}>${running ? "Re-testing…" : "Re-test on the live site"}</button>` : ""}
            ${can.close ? `<button type="button" class="btn primary" data-a="close" style="background:var(--pass);border-color:var(--pass)">Close as verified</button>` : ""}
            ${can.reopen ? `<button type="button" class="btn" data-a="reopen" style="color:var(--fail);border-color:var(--fail)">Reopen</button>` : ""}
            <button type="button" class="btn" data-a="comment">Comment only</button></div>
          <p class="err" id="aerr" role="alert"></p>
          ${!isQA() && !owner ? `<p class="muted" style="font-size:.8rem">Only the assigned developer can start or fix this bug. You can still comment.</p>` : ""}
          ${USER.role === "dev" ? `<p class="muted" style="font-size:.8rem">A tester closes the bug after checking your fix.</p>` : ""}</form>
        ${b.retest && b.retest.status === "done" ? `<div class="card" style="border-left:4px solid ${b.retest.result === "met" ? "var(--pass)" : "var(--fail)"}"><b>Latest re-test:</b> ${b.retest.result === "met" ? "the check now passes. You can close this bug." : b.retest.result === "not_met" ? "still failing. Consider reopening." : "couldn't run the check."}</div>` : ""}
      </aside></div>`;
  document.querySelectorAll("#actf [data-a]").forEach(btn => btn.onclick = () => bugAction(b.id, btn.dataset.a));
  if ($("#bdel")) $("#bdel").onclick = async () => { if (!confirm(`Delete bug #${b.id} and its uploads?`)) return; await api("/api/bugs/" + b.id, {method: "DELETE"}); location.hash = "#/bugs"; };
  if (running) setTimeout(() => location.hash.endsWith("/bug/" + b.id) && bugView(b.id), 1500);
}
async function bugAction(id, action) {
  $("#aerr").textContent = "";
  if (action === "retest") {
    try { await api(`/api/bugs/${id}/retest`, {method: "POST"}); bugView(id); } catch (e) { $("#aerr").textContent = e.message; }
    return;
  }
  const fd = new FormData();
  fd.append("text", $("#txt").value);
  if (action === "assign") fd.append("assignee_id", $("#asg").value);
  [...$("#fl").files].forEach(f => fd.append("files", f));
  try { await api(`/api/bugs/${id}/${action}`, {method: "POST", body: fd}); bugView(id); }
  catch (e) { $("#aerr").textContent = e.message; }
}

// ------------------------------------------------------------------ report a bug (from a scan issue or by hand)
function bugSource(o) { BUGSRC.push(o); return BUGSRC.length - 1; }
function reportBug(i) { bugForm(BUGSRC[i] || {}); }
async function bugForm(pre) {
  if (!isQA()) return;
  await loadTeam();
  const devs = TEAM.filter(u => (u.role === "dev" || u.role === "admin") && u.active);
  let dupe = null;
  if (pre.rule && pre.page_url) dupe = await api(`/api/bugs/existing?rule=${encodeURIComponent(pre.rule)}&page=${encodeURIComponent(pre.page_url)}`).catch(() => null);
  const d = $("#bugdlg");
  const imgs = (pre.images || []).filter(Boolean);
  d.innerHTML = `<form method="dialog" id="bf" class="bform"><header><h2>Report a bug</h2><button type="button" class="btn" id="bx">Cancel</button></header>
    ${dupe ? `<div class="warnbox">This problem already has an open bug: <a href="#/bug/${dupe.id}" onclick="document.getElementById('bugdlg').close()">#${dupe.id}</a> (${ST_LABEL[dupe.status]}). You can still report a new one.</div>` : ""}
    <label class="lbl" for="bt">Title</label><input id="bt" value="${esc(pre.title || "")}" required>
    <div class="row3"><div><label class="lbl" for="bs">Severity</label><select id="bs">${SEV.map(s => `<option ${s === (pre.severity || "moderate") ? "selected" : ""}>${s}</option>`).join("")}</select></div>
      <div><label class="lbl" for="ba">Assign to</label><select id="ba"><option value="">Nobody yet</option>${devs.map(u => `<option value="${u.id}">${esc(u.name)}</option>`).join("")}</select></div>
      <div><label class="lbl" for="bp">Page</label><input id="bp" value="${esc(pre.page_url || "")}" placeholder="https://…"></div></div>
    <label class="lbl" for="bd">Description</label><textarea id="bd" rows="3">${esc(pre.description || "")}</textarea>
    <label class="lbl" for="bst">Steps to reproduce</label><textarea id="bst" rows="2">${esc(pre.steps || (pre.page_url ? "1. Open " + pre.page_url : ""))}</textarea>
    <div class="row2"><div><label class="lbl" for="be">Expected</label><input id="be" value="${esc(pre.expected || "")}"></div><div><label class="lbl" for="bac">Actual</label><input id="bac" value="${esc(pre.actual || "")}"></div></div>
    ${pre.selector || pre.snippet ? `<p class="muted" style="font-size:.8rem;margin:8px 0 0">Element: <code>${esc(pre.selector || "")}</code> ${esc((pre.snippet || "").slice(0, 120))}</p>` : ""}
    ${imgs.length ? `<label class="lbl">Evidence from the scan</label><div class="gallery small">${imgs.map((f, i) => `<label><input type="checkbox" value="${esc(f)}" class="si" checked><img src="/shots/${esc(pre.scan_id)}/${esc(f)}" alt=""></label>`).join("")}</div>` : ""}
    <label class="lbl" for="bf2">Attach more files</label><input type="file" id="bf2" multiple>
    <p class="err" id="berr" role="alert"></p><div style="display:flex;justify-content:flex-end;gap:8px"><button class="btn primary" id="bsave">Report bug</button></div></form>`;
  d.showModal();
  $("#bx").onclick = () => d.close();
  $("#bf").onsubmit = async e => {
    e.preventDefault();
    const fd = new FormData(), v = id => $(id).value;
    Object.entries({title: v("#bt"), severity: v("#bs"), assignee_id: v("#ba"), page_url: v("#bp"), description: v("#bd"), steps: v("#bst"), expected: v("#be"), actual: v("#bac"),
      rule: pre.rule || "", selector: pre.selector || "", snippet: pre.snippet || "", scan_id: pre.scan_id || "", testcase_id: pre.testcase_id || "",
      source: pre.rule ? "scan" : pre.testcase_id ? "testcase" : pre.selector ? "code" : "manual"}).forEach(([k, x]) => fd.append(k, x));
    document.querySelectorAll(".si:checked").forEach(c => fd.append("scan_images", c.value));
    [...$("#bf2").files].forEach(f => fd.append("files", f));
    try { const b = await api("/api/bugs", {method: "POST", body: fd}); d.close(); location.hash = `#/bug/${b.id}`; }
    catch (err) { $("#berr").textContent = err.message; }
  };
}

// ------------------------------------------------------------------ team (admin)
async function usersView() {
  gnav("users");
  if (!isAdmin()) { $("#main").innerHTML = `<div class="card empty">Only admins can manage the team.</div>`; return; }
  const us = await loadTeam();
  $("#main").innerHTML = `<div class="top"><div><h1>Team</h1><div class="sub">${us.length} accounts · Admins manage users, testers test and verify, developers fix</div></div></div>
    <div class="grid" style="grid-template-columns:1fr 340px;align-items:start">
      <div class="tablewrap"><table class="pt"><thead><tr><th>Name</th><th>Username</th><th>Role</th><th>Status</th><th>Last login</th><th></th></tr></thead><tbody>
        ${us.map(u => `<tr><td><b>${esc(u.name)}</b>${u.id === USER.id ? ' <span class="muted">(you)</span>' : ""}</td><td class="mono">${esc(u.username)}</td>
          <td><select data-role="${u.id}" aria-label="Role for ${esc(u.name)}">${Object.entries(ROLES).map(([k, l]) => `<option value="${k}" ${k === u.role ? "selected" : ""}>${l}</option>`).join("")}</select></td>
          <td>${u.active ? `<span style="color:var(--pass);font-weight:700">Active</span>` : `<span class="muted">Turned off</span>`}</td><td class="muted">${u.last_login ? ago(u.last_login) : "never"}</td>
          <td style="text-align:right"><button class="btn" data-pw="${u.id}">Reset password</button> <button class="btn" data-act="${u.id}" data-on="${u.active ? 0 : 1}">${u.active ? "Turn off" : "Turn on"}</button></td></tr>`).join("")}</tbody></table></div>
      <form class="card" id="uf"><h2>Add a team member</h2>
        <label class="lbl" for="un">Name</label><input id="un" required><label class="lbl" for="uu">Username</label><input id="uu" required autocomplete="off">
        <label class="lbl" for="ur">Role</label><select id="ur">${Object.entries(ROLES).map(([k, l]) => `<option value="${k}" ${k === "qa" ? "selected" : ""}>${l}</option>`).join("")}</select>
        <label class="lbl" for="up">Password <span class="muted" style="font-weight:500">(6+ characters)</span></label><input id="up" type="password" autocomplete="new-password" required>
        <button class="btn primary" style="margin-top:14px;width:100%;justify-content:center">Add user</button><p class="err" id="uerr" role="alert"></p></form></div>
    <p class="err" id="terr" role="alert"></p>`;
  const put = async (id, body) => { $("#terr").textContent = ""; try { await api("/api/users/" + id, {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); usersView(); } catch (e) { $("#terr").textContent = e.message; } };
  document.querySelectorAll("[data-role]").forEach(s => s.onchange = () => put(s.dataset.role, {role: s.value}));
  document.querySelectorAll("[data-act]").forEach(b => b.onclick = () => put(b.dataset.act, {active: !!+b.dataset.on}));
  document.querySelectorAll("[data-pw]").forEach(b => b.onclick = () => { const p = prompt("New password (6+ characters)"); if (p) put(b.dataset.pw, {password: p}); });
  $("#uf").onsubmit = async e => { e.preventDefault(); $("#uerr").textContent = "";
    try { await api("/api/users", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({name: $("#un").value, username: $("#uu").value, role: $("#ur").value, password: $("#up").value})}); usersView(); }
    catch (err) { $("#uerr").textContent = err.message; } };
}
