// Validex: quality dashboard (every website, code project, test case and bug in one view) and the Reports page.
const sevDots = sev => `<span class="dots">${SEV.map(s => sev[s] ? `<i style="background:var(--${s})" title="${sev[s]} ${s}">${sev[s]}</i>` : "").join("") || "<span class='muted'>none</span>"}</span>`;
const delta = (now, before) => now == null || before == null || now === before ? `<span class="muted">±0</span>`
  : `<span class="delta ${now > before ? "up" : "down"}" style="color:var(--${now > before ? "pass" : "fail"});font-weight:700">${now > before ? "▲ +" : "▼ "}${now - before}</span>`;

const SITE_COLORS = 6;   // categorical slots --s1..--s6 (validated in light and dark); a website keeps its colour

// Score over time, one line per website, so websites are never mixed. Colour follows the website, not its rank.
function siteTrend(series) {
  const shown = series.filter(s => s.slot < SITE_COLORS && s.points.length);
  if (!shown.length) return `<p class="empty">No finished scans yet.</p>`;
  const pts = shown.flatMap(s => s.points.map(p => +new Date(p.started.replace(" ", "T"))));
  const t0 = Math.min(...pts), t1 = Math.max(...pts), span = Math.max(1, t1 - t0);
  const w = 640, h = 220, left = 34, right = 150, top = 12, bottom = 26;
  const xs = t => left + (pts.length > 1 && t1 > t0 ? ((t - t0) / span) * (w - left - right) : (w - left - right) / 2);
  const ys = v => top + (1 - v / 100) * (h - top - bottom);
  const grid = [0, 25, 50, 75, 100].map(v => `<line x1="${left}" x2="${w - right}" y1="${ys(v)}" y2="${ys(v)}" stroke="var(--line)"/>
    <text x="${left - 6}" y="${ys(v) + 4}" text-anchor="end" font-size="10" fill="var(--muted)">${v}</text>`).join("");
  const short = span < 36 * 3600e3;            // scans within a day or so: show the time, not the same date three times
  const day = t => { const x = new Date(t), z = n => String(n).padStart(2, "0");
    return short ? `${z(x.getHours())}:${z(x.getMinutes())}` : `${z(x.getMonth() + 1)}-${z(x.getDate())}`; };
  const ticks = [...new Set([t0, t0 + span / 2, t1])].map(t => `<text x="${xs(t)}" y="${h - 6}" text-anchor="middle" font-size="10" fill="var(--muted)">${day(t)}</text>`).join("");
  // End labels in text colour beside each line's last point, nudged apart so they never overlap.
  const ends = shown.map(s => { const p = s.points[s.points.length - 1]; return {s, y: ys(p.overall), x: xs(+new Date(p.started.replace(" ", "T")))}; }).sort((a, b) => a.y - b.y);
  ends.forEach((e, i) => { if (i && e.y - ends[i - 1].ly < 13) e.ly = ends[i - 1].ly + 13; else e.ly = e.y; });
  const lines = shown.map(s => {
    const c = `var(--s${s.slot + 1})`, xy = s.points.map(p => [xs(+new Date(p.started.replace(" ", "T"))), ys(p.overall), p]);
    return `<g>${xy.length > 1 ? `<path d="${xy.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(" ")}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>` : ""}
      ${xy.map(([x, y, p]) => `<circle cx="${x}" cy="${y}" r="4" fill="${c}" stroke="var(--surface)" stroke-width="2"/>
        <circle cx="${x}" cy="${y}" r="10" fill="transparent" style="cursor:pointer" onclick="location.hash='#/scan/${p.id}'"><title>${esc(s.site)} · ${esc(p.started.slice(0, 16))} · score ${p.overall}</title></circle>`).join("")}</g>`;
  }).join("");
  const labels = ends.map(e => `<text x="${w - right + 10}" y="${e.ly + 4}" font-size="11" font-weight="600" fill="var(--ink)">${esc(e.s.site.length > 22 ? e.s.site.slice(0, 21) + "…" : e.s.site)}</text>
    <line x1="${e.x + 6}" x2="${w - right + 6}" y1="${e.y}" y2="${e.ly}" stroke="var(--line)"/>`).join("");
  const legend = shown.length > 1 ? `<div class="legend">${shown.map(s => `<span><i style="background:var(--s${s.slot + 1})"></i>${esc(s.site)}</span>`).join("")}</div>` : "";
  const more = series.length > shown.length ? `<p class="muted" style="font-size:.78rem;margin:6px 0 0">The chart shows the first ${SITE_COLORS} websites tested. Pick a website above to see any other.</p>` : "";
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" role="img" aria-label="Score over time for ${shown.map(s => s.site).join(", ")}">${grid}${ticks}${lines}${labels}</svg>${legend}${more}`;
}

async function dashboardView(siteParam) {
  gnav("dashboard");
  const here = location.hash, want = siteParam ? decodeURIComponent(siteParam) : "";
  const d = await api("/api/dashboard" + (want ? "?site=" + encodeURIComponent(want) : ""));
  if (location.hash !== here) return;
  const site = d.site, t = d.totals, tc = d.testcases, sevMax = Math.max(1, ...SEV.map(s => t.severity[s]));
  const w0 = site ? d.websites[0] : null;
  const empty = !t.scans && !t.code_projects && !t.test_cases;
  const q = site ? "?site=" + encodeURIComponent(site) : "";
  const picker = d.sites.length ? `<div class="filters dfilter"><label for="dsite"><b>Website</b></label>
    <select id="dsite"><option value="">All websites (${d.sites.length})</option>${d.sites.map(s => `<option value="${esc(s.site)}" ${s.site === site ? "selected" : ""}>${esc(s.site)} · score ${s.overall ?? "–"}</option>`).join("")}</select>
    ${want && !site ? `<span class="muted">No scans found for ${esc(want)}, showing all websites.</span>` : ""}</div>` : "";
  const kpis = site ? [
      ["Website score", w0.overall ?? "–", w0.overall == null ? "" : w0.overall >= 90 ? "pass" : w0.overall >= 70 ? "warn" : "fail", `grade ${w0.grade || "–"} · ${w0.scans > 1 ? `${w0.overall - w0.previous >= 0 ? "+" : ""}${w0.overall - w0.previous} since last scan` : "first scan"}`],
      ["Problems", w0.issues, w0.issues ? "fail" : "pass", `${w0.severity.critical} critical · ${w0.severity.serious} serious`],
      ["Tests passed", `${w0.passed}/${w0.tests}`, w0.failed ? "warn" : "pass", `${w0.pages} pages checked`],
      ["Test case pass rate", tc.pass_rate == null ? "–" : tc.pass_rate + "%", tc.pass_rate == null ? "" : tc.pass_rate >= 90 ? "pass" : tc.pass_rate >= 70 ? "warn" : "fail", `${tc.total} case${tc.total === 1 ? "" : "s"} for this website`],
      ["Open bugs", t.open_bugs, t.open_bugs ? "warn" : "pass", `${d.bugs.total} found on this website`],
      ["Scans", t.scans, "", `first ${esc(w0.first.slice(0, 10))}`]]
    : [
      ["Average website score", t.avg_score ?? "–", t.avg_score == null ? "" : t.avg_score >= 90 ? "pass" : t.avg_score >= 70 ? "warn" : "fail", `${t.websites} website${t.websites === 1 ? "" : "s"}`],
      ["Code problems", t.code_issues, t.code_issues ? "fail" : "pass", `${t.code_projects} project${t.code_projects === 1 ? "" : "s"}`],
      ["Test case pass rate", tc.pass_rate == null ? "–" : tc.pass_rate + "%", tc.pass_rate == null ? "" : tc.pass_rate >= 90 ? "pass" : tc.pass_rate >= 70 ? "warn" : "fail", `${tc.total} cases · ${tc.by_status.not_run} not run`],
      ["Critical problems", t.severity.critical, t.severity.critical ? "fail" : "pass", "websites + code"],
      ["Open bugs", t.open_bugs, t.open_bugs ? "warn" : "pass", `${d.bugs.closed_week} closed this week`],
      ["Tests run", t.scans + t.case_runs, "", `${t.scans} scans · ${t.case_runs} case runs`]];

  $("#main").innerHTML = `<div class="top"><div><h1>Dashboard${site ? ` <span class="muted" style="font-weight:600">· ${esc(site)}</span>` : ""}</h1>
      <div class="sub">${site ? "One website: its scans, the test cases that run against it and the bugs found on it." : "Quality across every website, code project and test case. Each website and project counts once, using its latest test."}</div></div>
    <div class="actions">${site ? `<a class="btn" href="#/scan/${w0.id}">Open latest scan</a>` : `<a class="btn" href="#/reports">All reports</a>`}
      <a class="btn primary" href="/api/summary-report.pdf${q}">${site ? "Website summary (PDF)" : "Summary report (PDF)"}</a></div></div>
    ${picker}
    ${empty ? `<div class="card empty" style="margin-bottom:16px">Nothing has been tested yet. <a href="#/start">Start testing</a> and the dashboard fills in.</div>` : ""}
    <div class="grid k6" style="margin-bottom:16px">${kpis.map(([l, v, c, sub]) => `<div class="kpi ${c}"><b>${v}</b><span>${l}</span><small class="muted" style="display:block;font-size:.74rem">${sub}</small></div>`).join("")}</div>

    <div class="grid" style="grid-template-columns:2fr 1fr;margin-bottom:16px">
      <div class="card"><h2>${site ? "Score over time" : "Website scores over time"} <small>${site ? `${t.scans} scan${t.scans === 1 ? "" : "s"} · click a point to open it` : "one line per website · click a point to open it"}</small></h2>${siteTrend(d.trend)}</div>
      <div class="card" style="display:flex;flex-direction:column;align-items:center"><h2 style="align-self:stretch">Test case results <small>${tc.total} case${tc.total === 1 ? "" : "s"}</small></h2>
        ${Charts.donut([{label: "Passed", value: tc.by_status.pass, color: Charts.css("--pass")}, {label: "Failed", value: tc.by_status.fail, color: Charts.css("--fail")},
          {label: "Error", value: tc.by_status.error, color: Charts.css("--warn")}, {label: "Not run", value: tc.by_status.not_run, color: Charts.css("--minor")}],
          {center: tc.pass_rate == null ? "–" : tc.pass_rate + "%", sub: "passing"})}
        <div class="legend">${[["pass", "Passed"], ["fail", "Failed"], ["error", "Error"], ["not_run", "Not run"]].map(([k, l]) => `<span><i style="background:${TC_ST[k][1]}"></i>${l} ${tc.by_status[k]}</span>`).join("")}</div>
        ${site && !tc.total ? `<p class="muted" style="font-size:.8rem;text-align:center">Black-box test cases whose website is ${esc(site)} show here.</p>` : ""}</div>
    </div>
    <div class="grid g2" style="margin-bottom:16px">
      ${site ? `<div class="card"><h2>Category scores <small>latest scan</small></h2><div class="catbars">${ordered(w0.categories).map(([c, v]) => `<span class="cat" style="--cc:var(--c-${c})">${catLabel(c)}</span>
          <div class="track"><i style="width:${v}%;background:var(--c-${c})"></i></div><b class="${cls(v)}">${v}</b>`).join("") || `<p class="empty">No category scores.</p>`}</div>
        ${w0.focused ? `<p class="muted" style="font-size:.8rem;margin:10px 0 0">The latest scan only tested specific requirements, so these scores cover those checks only.</p>` : ""}</div>`
      : `<div class="card"><h2>Open problems by severity <small>websites + code</small></h2><div class="catbars">${SEV.map(s => `<span class="pill ${s}" style="justify-self:start">${s}</span>
        <div class="track"><i style="width:${100 * t.severity[s] / sevMax}%;background:var(--${s})"></i></div><b>${t.severity[s]}</b>`).join("")}</div></div>`}
      <div class="card"><h2>Bugs <small>${d.bugs.total} total${d.bugs.avg_fix_hours != null ? ` · ${d.bugs.avg_fix_hours} h average fix` : ""}</small></h2><div class="catbars">${[["Open", d.bugs.open, "--fail"], ["Awaiting re-test", d.bugs.by_status.fixed, "--warn"], ["Closed", d.bugs.by_status.closed, "--pass"]]
          .map(([l, v, c]) => `<span>${l}</span><div class="track"><i style="width:${100 * v / Math.max(1, d.bugs.total)}%;background:var(${c})"></i></div><b>${v}</b>`).join("")}</div>
        ${site ? `<h2 style="margin-top:20px">Problems by severity</h2><div class="catbars">${SEV.map(s => `<span class="pill ${s}" style="justify-self:start">${s}</span>
          <div class="track"><i style="width:${100 * t.severity[s] / sevMax}%;background:var(--${s})"></i></div><b>${t.severity[s]}</b>`).join("")}</div>` : ""}</div>
    </div>

    ${site ? "" : `<div class="card" style="margin-bottom:16px"><h2>Websites <small>black box · latest scan of each · pick one above to see only that website</small></h2>${d.websites.length ? `<div class="tablewrap" style="border:0"><table class="pt">
      <thead><tr><th>Website</th><th>Score</th><th>Change</th><th>Tests passed</th><th>Problems</th><th>Scans</th><th>Last tested</th></tr></thead><tbody>${d.websites.map(w => `
      <tr onclick="location.hash='#/dashboard/${encodeURIComponent(w.site)}'" tabindex="0" onkeydown="if(event.key==='Enter')location.hash='#/dashboard/${encodeURIComponent(w.site)}'">
        <td>${(d.trend.find(s => s.site === w.site) || {slot: 99}).slot < SITE_COLORS ? `<i class="sw" style="background:var(--s${d.trend.find(s => s.site === w.site).slot + 1})"></i>` : ""}<b>${esc(w.site)}</b>${w.focused ? ` <span class="chip" title="Only specific requirements were tested">focused</span>` : ""}<div class="muted mono" style="font-size:.74rem">${esc(w.url)}</div></td>
        <td><span class="score ${cls(w.overall)}">${w.overall ?? "–"}</span> <span class="muted">${esc(w.grade || "")}</span></td><td>${w.scans > 1 ? delta(w.overall, w.previous) : `<span class="muted">first scan</span>`}</td>
        <td>${w.passed}/${w.tests}</td><td>${sevDots(w.severity)}</td><td>${w.scans}</td><td class="muted">${ago(w.started)}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty">No website tested yet. <a href="#/start/black">Test a website</a>.</p>`}</div>

    <div class="card" style="margin-bottom:16px"><h2>Code projects <small>white box · latest upload of each · not tied to a website</small></h2>${d.code.length ? `<div class="tablewrap" style="border:0"><table class="pt">
      <thead><tr><th>Project</th><th>Problems</th><th>Functions</th><th>Routes</th><th>Avg. / max complexity</th><th>Size</th><th>Last tested</th></tr></thead><tbody>${d.code.map(c => `
      <tr ${canWhite() ? `onclick="location.hash='#/code/${c.id}'" tabindex="0" onkeydown="if(event.key==='Enter')location.hash='#/code/${c.id}'"` : `style="cursor:default"`}>
        <td><b>${esc(c.name)}</b></td><td>${sevDots(c.severity)}</td><td>${c.functions}</td><td>${c.routes}</td>
        <td><span class="cx ${c.max_complexity > 10 ? "bad" : c.max_complexity > 5 ? "mid" : ""}">${c.avg_complexity ?? "–"} / ${c.max_complexity ?? "–"}</span></td>
        <td class="muted">${c.files} files · ${c.lines} lines</td><td class="muted">${ago(c.created)}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty">No code tested yet.${canWhite() ? ` <a href="#/start/white">Test code</a>.` : ""}</p>`}</div>`}

    <div class="grid ${site ? "" : "g2"}">
      <div class="card"><h2>${site ? "Problems to fix first" : "Most common website problems"}</h2><ul class="toplist">${d.web_problems.map(p => `<li><span class="pill ${p.severity}">${p.severity}</span><b>${esc(p.title)}</b>
        <span class="cat" style="--cc:var(--c-${p.category})">${catLabel(p.category)}</span><span class="meta">${site ? "" : `${p.sites} website${p.sites === 1 ? "" : "s"} · `}${p.pages} page${p.pages === 1 ? "" : "s"}</span></li>`).join("")
        || `<li class="empty">No website problems found.</li>`}</ul></div>
      ${site ? "" : `<div class="card"><h2>Most common code problems</h2><ul class="toplist">${d.code_problems.map(p => `<li><span class="pill ${p.severity}">${p.severity}</span><b>${esc(p.title)}</b>
        <span class="muted">${p.count}×</span></li>`).join("") || `<li class="empty">No code problems found.</li>`}</ul></div>`}</div>`;
  if ($("#dsite")) $("#dsite").onchange = e => { location.hash = e.target.value ? "#/dashboard/" + encodeURIComponent(e.target.value) : "#/dashboard"; };
}

// ------------------------------------------------------------------ reports: every report in one place, in the same order as the summary report
async function reportsView() {
  gnav("reports");
  const here = location.hash;
  const d = await api("/api/dashboard");
  if (location.hash !== here) return;
  const links = (html, pdf) => `<span class="rlinks"><a class="btn" href="${html}" target="_blank" rel="noopener">Open</a><a class="btn primary" href="${pdf}">PDF</a></span>`;
  const row = (title, sub, html, pdf) => `<li><div><b>${title}</b><small>${sub}</small></div>${links(html, pdf)}</li>`;
  const section = (n, h, about, items, empty) => `<section class="card rsec"><h2><span class="rn">${n}</span>${h}</h2><p class="muted">${about}</p>
    ${items.length ? `<ul class="rlist">${items.join("")}</ul>` : `<p class="empty">${empty}</p>`}</section>`;
  $("#main").innerHTML = `<div class="top"><div><h1>Reports</h1><div class="sub">Every report follows the same structure: summary and verdict, scope, results, findings with how to fix them, recommendations, appendix.</div></div>
    <div class="actions"><a class="btn" href="#/dashboard">Dashboard</a></div></div>
    ${section(1, "Summary report", "The whole picture for managers and clients: every website, code project, test case and bug, with a verdict and what to do next.",
      [row("Summary report", `${d.totals.websites} websites · ${d.totals.code_projects} code projects · ${d.totals.test_cases} test cases · ${d.totals.open_bugs} open bugs`, "/api/summary-report", "/api/summary-report.pdf")], "")}
    ${section(2, "Website reports <small>black box</small>", "Each website separately: a summary of everything for that website, and the report of its latest scan. Older scans have reports too: open the scan and use the buttons at the top.",
      d.websites.flatMap(w => [row(`${esc(w.site)} · website summary`, `Every scan, test case and bug for this website · ${w.scans} scan${w.scans === 1 ? "" : "s"}`,
          `/api/summary-report?site=${encodeURIComponent(w.site)}`, `/api/summary-report.pdf?site=${encodeURIComponent(w.site)}`),
        row(`${esc(w.site)} · quality report`, `Latest scan: score ${w.overall ?? "–"} · ${w.issues} problems · ${esc(w.started.slice(0, 16))}`, `/api/scans/${w.id}/report`, `/api/scans/${w.id}/report.pdf`),
        ...(w.focused ? [row(`${esc(w.site)} · requirements report`, "Each requirement with its verdict and evidence", `/api/scans/${w.id}/requirements-report`, `/api/scans/${w.id}/requirements-report.pdf`)] : [])]),
      `No website tested yet. <a href="#/start/black">Test a website</a>.`)}
    ${section(3, "Code reports <small>white box</small>", "One per code project, from its latest upload: problems with how to fix them, complexity, test cases, coverage and API tests.",
      d.code.map(c => row(`${esc(c.name)} · code report`, `${c.issues} problems · ${c.functions} functions · ${esc((c.created || "").slice(0, 16))}`, `/api/code/${c.id}/report`, `/api/code/${c.id}/report.pdf`)),
      `No code tested yet. <a href="#/start/white">Test code</a>.`)}
    ${section(4, "Test case report", "Every saved test case with its last result, plus white-box coverage per function.",
      [row("Test case report", `${d.testcases.total} cases · pass rate ${d.testcases.pass_rate ?? "–"}%`, "/api/testcase-report", "/api/testcase-report.pdf")], "")}
    ${section(5, "Bug report", "Every bug with its status, severity, who it is with and its history.",
      [row("Bug report", `${d.bugs.total} bugs · ${d.bugs.open} open`, "/api/bug-report", "/api/bug-report.pdf")], "")}`;
}
