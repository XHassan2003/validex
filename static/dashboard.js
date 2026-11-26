// Validex: quality dashboard (every website, code project, test case and bug in one view) and the Reports page.
const sevDots = sev => `<span class="dots">${SEV.map(s => sev[s] ? `<i style="background:var(--${s})" title="${sev[s]} ${s}">${sev[s]}</i>` : "").join("") || "<span class='muted'>none</span>"}</span>`;
const delta = (now, before) => now == null || before == null || now === before ? `<span class="muted">±0</span>`
  : `<span class="delta ${now > before ? "up" : "down"}" style="color:var(--${now > before ? "pass" : "fail"});font-weight:700">${now > before ? "▲ +" : "▼ "}${now - before}</span>`;

async function dashboardView() {
  gnav("dashboard");
  const here = location.hash;
  const d = await api("/api/dashboard");
  if (location.hash !== here) return;
  const t = d.totals, tc = d.testcases, sevMax = Math.max(1, ...SEV.map(s => t.severity[s]));
  const empty = !t.scans && !t.code_projects && !t.test_cases;
  $("#main").innerHTML = `<div class="top"><div><h1>Dashboard</h1><div class="sub">Quality across every website, code project and test case. Each website and project counts once, using its latest test.</div></div>
    <div class="actions"><a class="btn" href="#/reports">All reports</a><a class="btn primary" href="/api/summary-report.pdf">Summary report (PDF)</a></div></div>
    ${empty ? `<div class="card empty" style="margin-bottom:16px">Nothing has been tested yet. <a href="#/start">Start testing</a> and the dashboard fills in.</div>` : ""}
    <div class="grid k6" style="margin-bottom:16px">${[
      ["Average website score", t.avg_score ?? "–", t.avg_score == null ? "" : t.avg_score >= 90 ? "pass" : t.avg_score >= 70 ? "warn" : "fail", `${t.websites} website${t.websites === 1 ? "" : "s"}`],
      ["Code problems", t.code_issues, t.code_issues ? "fail" : "pass", `${t.code_projects} project${t.code_projects === 1 ? "" : "s"}`],
      ["Test case pass rate", tc.pass_rate == null ? "–" : tc.pass_rate + "%", tc.pass_rate == null ? "" : tc.pass_rate >= 90 ? "pass" : tc.pass_rate >= 70 ? "warn" : "fail", `${tc.total} cases · ${tc.by_status.not_run} not run`],
      ["Critical problems", t.severity.critical, t.severity.critical ? "fail" : "pass", "websites + code"],
      ["Open bugs", t.open_bugs, t.open_bugs ? "warn" : "pass", `${d.bugs.closed_week} closed this week`],
      ["Tests run", t.scans + t.case_runs, "", `${t.scans} scans · ${t.case_runs} case runs`]]
      .map(([l, v, c, sub]) => `<div class="kpi ${c}"><b>${v}</b><span>${l}</span><small class="muted" style="display:block;font-size:.74rem">${sub}</small></div>`).join("")}</div>

    <div class="grid" style="grid-template-columns:2fr 1fr;margin-bottom:16px">
      <div class="card"><h2>Website score over time <small>every scan</small></h2>
        ${Charts.line(d.trend.map(p => ({v: p.overall, label: `${p.host} · ${p.started}`, short: p.started.slice(5, 10)})))}</div>
      <div class="card" style="display:flex;flex-direction:column;align-items:center"><h2 style="align-self:stretch">Test case results <small>${tc.total} cases</small></h2>
        ${Charts.donut([{label: "Passed", value: tc.by_status.pass, color: Charts.css("--pass")}, {label: "Failed", value: tc.by_status.fail, color: Charts.css("--fail")},
          {label: "Error", value: tc.by_status.error, color: Charts.css("--warn")}, {label: "Not run", value: tc.by_status.not_run, color: Charts.css("--minor")}],
          {center: tc.pass_rate == null ? "–" : tc.pass_rate + "%", sub: "passing"})}
        <div class="legend">${[["pass", "Passed"], ["fail", "Failed"], ["error", "Error"], ["not_run", "Not run"]].map(([k, l]) => `<span><i style="background:${TC_ST[k][1]}"></i>${l} ${tc.by_status[k]}</span>`).join("")}</div></div>
    </div>
    <div class="grid g2" style="margin-bottom:16px">
      <div class="card"><h2>Open problems by severity <small>websites + code</small></h2><div class="catbars">${SEV.map(s => `<span class="pill ${s}" style="justify-self:start">${s}</span>
        <div class="track"><i style="width:${100 * t.severity[s] / sevMax}%;background:var(--${s})"></i></div><b>${t.severity[s]}</b>`).join("")}</div>
</div>
      <div class="card"><h2>Bugs <small>${d.bugs.total} total${d.bugs.avg_fix_hours != null ? ` · ${d.bugs.avg_fix_hours} h average fix` : ""}</small></h2><div class="catbars">${[["Open", d.bugs.open, "--fail"], ["Awaiting re-test", d.bugs.by_status.fixed, "--warn"], ["Closed", d.bugs.by_status.closed, "--pass"]]
          .map(([l, v, c]) => `<span>${l}</span><div class="track"><i style="width:${100 * v / Math.max(1, d.bugs.total)}%;background:var(${c})"></i></div><b>${v}</b>`).join("")}</div></div>
    </div>

    <div class="card" style="margin-bottom:16px"><h2>Websites <small>black box · latest scan of each</small></h2>${d.websites.length ? `<div class="tablewrap" style="border:0"><table class="pt">
      <thead><tr><th>Website</th><th>Score</th><th>Change</th><th>Tests passed</th><th>Problems</th><th>Pages</th><th>Last tested</th></tr></thead><tbody>${d.websites.map(w => `
      <tr onclick="location.hash='#/scan/${w.id}'" tabindex="0" onkeydown="if(event.key==='Enter')location.hash='#/scan/${w.id}'">
        <td><b>${esc(w.host)}</b>${w.focused ? ` <span class="chip" title="Only specific requirements were tested">focused</span>` : ""}<div class="muted mono" style="font-size:.74rem">${esc(w.url)}</div></td>
        <td><span class="score ${cls(w.overall)}">${w.overall ?? "–"}</span> <span class="muted">${esc(w.grade || "")}</span></td><td>${w.scans > 1 ? delta(w.overall, w.previous) : `<span class="muted">first scan</span>`}</td>
        <td>${w.passed}/${w.tests}</td><td>${sevDots(w.severity)}</td><td>${w.pages}</td><td class="muted">${ago(w.started)}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty">No website tested yet. <a href="#/start/black">Test a website</a>.</p>`}</div>

    <div class="card" style="margin-bottom:16px"><h2>Code projects <small>white box · latest upload of each</small></h2>${d.code.length ? `<div class="tablewrap" style="border:0"><table class="pt">
      <thead><tr><th>Project</th><th>Problems</th><th>Functions</th><th>Routes</th><th>Avg. / max complexity</th><th>Size</th><th>Last tested</th></tr></thead><tbody>${d.code.map(c => `
      <tr onclick="location.hash='#/code/${c.id}'" tabindex="0" onkeydown="if(event.key==='Enter')location.hash='#/code/${c.id}'">
        <td><b>${esc(c.name)}</b></td><td>${sevDots(c.severity)}</td><td>${c.functions}</td><td>${c.routes}</td>
        <td><span class="cx ${c.max_complexity > 10 ? "bad" : c.max_complexity > 5 ? "mid" : ""}">${c.avg_complexity ?? "–"} / ${c.max_complexity ?? "–"}</span></td>
        <td class="muted">${c.files} files · ${c.lines} lines</td><td class="muted">${ago(c.created)}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty">No code tested yet. <a href="#/start/white">Test code</a>.</p>`}</div>

    <div class="grid g2">
      <div class="card"><h2>Most common website problems</h2><ul class="toplist">${d.web_problems.map(p => `<li><span class="pill ${p.severity}">${p.severity}</span><b>${esc(p.title)}</b>
        <span class="cat" style="--cc:var(--c-${p.category})">${catLabel(p.category)}</span><span class="meta">${p.sites} website${p.sites === 1 ? "" : "s"} · ${p.pages} page${p.pages === 1 ? "" : "s"}</span></li>`).join("")
        || `<li class="empty">No website problems found.</li>`}</ul></div>
      <div class="card"><h2>Most common code problems</h2><ul class="toplist">${d.code_problems.map(p => `<li><span class="pill ${p.severity}">${p.severity}</span><b>${esc(p.title)}</b>
        <span class="muted">${p.count}×</span></li>`).join("") || `<li class="empty">No code problems found.</li>`}</ul></div></div>`;
}
