// Validex portal: white-box code testing and test case management
const TC_ST = {pass: ["Passed", "var(--pass)"], fail: ["Failed", "var(--fail)"], error: ["Error", "var(--warn)"], not_run: ["Not run", "var(--minor)"]};
const TC_TYPE = {blackbox: "Black box", whitebox: "White box", code: "Code"};
const STEP_ACTIONS = ["goto", "click", "fill", "press", "select", "check", "hover", "wait", "expect_text", "expect_visible", "expect_hidden", "expect_title", "expect_url", "expect_count"];
const tcPill = s => `<span class="spill" style="background:${(TC_ST[s] || TC_ST.not_run)[1]}">${(TC_ST[s] || TC_ST.not_run)[0]}</span>`;
const typePill = t => `<span class="tpill t-${t}">${TC_TYPE[t] || t}</span>`;
const jpost = (u, body, method = "POST") => api(u, {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
let tcFilter = {type: "", status: "", q: ""}, CODES = [];

// ------------------------------------------------------------------ source viewer with coverage
function sourceHTML(text, start = 1, cov = null, extra = {}) {
  const hit = new Set((cov && cov.hit) || []), miss = new Set((cov && cov.missed) || []), part = new Set();
  ((cov && cov.branch_detail) || []).forEach(b => { if (b.true !== b.false) part.add(b.line); });
  return `<div class="src" role="region" aria-label="Source code">${text.split("\n").map((l, i) => {
    const n = start + i, c = miss.has(n) ? "miss" : part.has(n) ? "part" : hit.has(n) ? "hit" : "";
    const iss = extra[n] ? ` title="${esc(extra[n])}"` : "";
    return `<div class="ln ${c}${extra[n] ? " flag" : ""}"${iss}><span class="no">${n}</span><code>${esc(l) || " "}</code></div>`; }).join("")}</div>`;
}
function covBlock(cov) {
  if (!cov) return "";
  const bar = (p, c) => `<div class="track" style="height:8px"><i style="width:${p}%;background:${c}"></i></div>`;
  return `<div class="covgrid"><div><b>${cov.statement_pct}%</b><span>Statement coverage</span>${bar(cov.statement_pct, "var(--pass)")}<small>${cov.covered} of ${cov.statements} statements run</small></div>
    <div><b>${cov.branch_pct}%</b><span>Branch coverage</span>${bar(cov.branch_pct, "var(--accent)")}<small>${cov.branches_taken} of ${cov.branches} branch outcomes taken</small></div></div>
    ${cov.branch_detail.length ? `<table class="pt brt"><thead><tr><th>Line</th><th>Decision</th><th>True</th><th>False</th></tr></thead><tbody>${cov.branch_detail.map(b => `<tr><td class="mono">${b.line}</td>
      <td class="mono" style="white-space:normal">${b.kind === "loop" ? "loop: " : "if "}${esc(b.text)}</td><td>${b.true ? "✔" : `<span style="color:var(--fail)">✘ never</span>`}</td><td>${b.false ? "✔" : `<span style="color:var(--fail)">✘ never</span>`}</td></tr>`).join("")}</tbody></table>` : ""}
    ${cov.missed.length ? `<p class="muted" style="font-size:.82rem;margin:8px 0 0">Lines never run: <b class="mono">${cov.missed.join(", ")}</b>. Add a test case that reaches them.</p>` : `<p style="font-size:.82rem;color:var(--pass);font-weight:700;margin:8px 0 0">Every statement was run by these tests.</p>`}`;
}

// ------------------------------------------------------------------ code uploads (white box)
async function codeList() {
  gnav("code");
  const here = location.hash;
  CODES = await api("/api/code");
  if (location.hash !== here) return;
  $("#main").innerHTML = `<div class="top"><div><h1>White-box testing</h1><div class="sub">Point Validex at a project's source code. It finds every function and route, checks the code for problems, tests functions with inputs (with line and branch coverage), and tests the routes on the running site.</div></div></div>
    <div class="grid" style="grid-template-columns:1fr 380px;align-items:start">
      <div class="grid" style="align-content:start">${CODES.map(c => `<a class="card codecard" href="#/code/${c.id}"><div><b>${esc(c.name)}</b><div class="muted mono" style="font-size:.78rem;word-break:break-all">${esc(c.filename)}</div></div>
        <div class="cstats"><span><b>${c.files}</b>files</span><span><b>${c.lines}</b>lines</span><span><b>${c.functions}</b>functions</span><span><b>${c.routes}</b>routes</span><span class="${c.issues ? "bad" : ""}"><b>${c.issues}</b>code issues</span></div>
        <div class="muted" style="font-size:.78rem">${c.linked ? "Linked folder" : "Uploaded copy"} · added by ${esc(c.uploader || "–")} ${ago(c.created)}${c.analysed ? ` · analysed ${ago(c.analysed)}` : ""}</div></a>`).join("") || `<div class="card empty">No code yet. Link a project folder, upload a .zip, or use the practice app.</div>`}</div>
      <div class="grid" style="align-content:start">
      <form class="card" id="lnf"><h2>Link a folder or file</h2>
        <p class="muted" style="font-size:.84rem;margin:-6px 0 4px">Validex reads the code where it is. Click <b>Re-analyse</b> after you change it.</p>
        <label class="lbl" for="lnp">Path on this computer</label><input id="lnp" class="mono" placeholder="C:\\Users\\you\\projects\\my_app">
        <label class="lbl" for="lnn">Name <span class="muted" style="font-weight:500">optional</span></label><input id="lnn" placeholder="e.g. Library app">
        <button class="btn primary" style="margin-top:16px;width:100%;justify-content:center">Link and analyse</button>
        <button type="button" class="btn" data-practice="shop" style="margin-top:8px;width:100%;justify-content:center">Practice code: Corner Shop (functions)</button>
        <button type="button" class="btn" data-practice="library" style="margin-top:8px;width:100%;justify-content:center">Practice code: Greenfield Library (web app at /demo)</button>
        <p class="err" id="lnerr" role="alert"></p></form>
      <form class="card" id="upf"><h2>…or upload a copy</h2>
        <label class="lbl" for="upfile">File <span class="muted" style="font-weight:500">.zip of the project, or one .py / .js / .html file</span></label><input type="file" id="upfile" accept=".zip,.py,.js,.html,.htm,.ts">
        <label class="lbl" for="upn">Name</label><input id="upn" placeholder="e.g. Library app v2">
        <button class="btn" style="margin-top:16px;width:100%;justify-content:center">Upload and analyse</button>
        <p class="err" id="uperr" role="alert"></p>
        <p class="muted" style="font-size:.78rem">Python functions can be run and measured; JavaScript and HTML get pattern checks. Code runs in a separate process with a time limit, so only test code you trust.</p></form></div></div>`;
  const send = async (fd, err) => { $(err).textContent = "Analysing…"; try { const c = await api("/api/code", {method: "POST", body: fd}); location.hash = `#/code/${c.id}`; } catch (e) { $(err).textContent = e.message; } };
  $("#upf").onsubmit = e => { e.preventDefault(); const f = $("#upfile").files[0]; if (!f) { $("#uperr").textContent = "Choose a file first."; return; }
    const fd = new FormData(); fd.append("file", f); fd.append("name", $("#upn").value); send(fd, "#uperr"); };
  $("#lnf").onsubmit = e => { e.preventDefault(); const fd = new FormData(); fd.append("path", $("#lnp").value); fd.append("name", $("#lnn").value); send(fd, "#lnerr"); };
  document.querySelectorAll("[data-practice]").forEach(b => b.onclick = () => { const fd = new FormData(); fd.append("demo", b.dataset.practice); send(fd, "#lnerr"); });
}

async function codeView(id, tab = "functions") {
  gnav("code");
  let c; try { c = await api("/api/code/" + id); } catch { $("#main").innerHTML = `<div class="card empty">That code upload doesn't exist.</div>`; return; }
  const a = c.analysis, s = a.summary;
  // Same three tabs as a website scan: Summary (functions to test), Issues, Details (routes and files).
  const top = tab === "issues" ? "issues" : tab === "routes" || tab === "files" ? "details" : "functions";
  const tabs = [["functions", "Summary", null, "functions"], ["issues", "Issues", a.issues.length, "issues"], ["routes", "Details", null, "details"]];
  const subs = [["routes", `Routes & API tests (${(a.routes || []).length})`], ["files", `Files (${a.files.length})`]];
  $("#main").innerHTML = `<div class="top"><div><div class="sub" style="margin:0 0 4px"><a href="#/code">White box</a> / ${esc(c.name)}</div><h1>${esc(c.name)}</h1>
      <div class="sub"><span class="mono" style="word-break:break-all">${esc(c.filename)}</span><span>· ${c.linked ? "linked" : "uploaded"} by ${esc(c.uploader || "–")} ${ago(c.created)}</span>${c.analysed ? `<span>· analysed ${ago(c.analysed)}</span>` : ""}</div></div>
      <div class="actions"><a class="btn" href="/api/code/${c.id}/report.pdf">Report (PDF)</a>${c.linked ? `<button class="btn primary" id="crean">Re-analyse</button>` : ""}<a class="btn" href="#/tests" onclick="tcFilter.type='whitebox'">Test cases</a>${isQA() ? `<button class="btn" id="cdel" style="color:var(--fail)" title="${c.linked ? "Removes it from Validex only; your files are not touched" : "Deletes the uploaded copy"}">Remove</button>` : ""}</div></div>
    <p class="err" id="cerr" role="alert" style="margin-top:-10px"></p>
    <div class="grid k6" style="margin-bottom:16px">${[["Files", s.files], ["Lines", s.lines], ["Functions", s.functions], ["Avg. complexity", s.avg_complexity ?? "–"],
      ["Max complexity", s.max_complexity ?? "–"], ["Code issues", a.issues.length, a.issues.length ? "fail" : "pass"]].map(([l, v, k]) => `<div class="kpi ${k || ""}"><b>${v}</b><span>${l}</span></div>`).join("")}</div>
    <nav class="rtabs" aria-label="Results">${tabs.map(([k, l, n, t]) => `<a href="#/code/${c.id}/${k}" ${t === top ? 'aria-current="page"' : ""}>${l}${n != null ? `<span class="n">${n}</span>` : ""}</a>`).join("")}</nav>
    ${top === "details" ? `<div class="filters">${subs.map(([k, l]) => `<a class="fchip" href="#/code/${c.id}/${k}" aria-pressed="${k === tab}">${l}</a>`).join("")}</div>`
      : top === "functions" ? `<p class="muted" style="margin:-4px 0 10px;font-size:.88rem">Pick a function to test it with your own inputs and see which lines and branches ran.</p>` : ""}<div id="ctab"></div>`;
  if ($("#cdel")) $("#cdel").onclick = async () => { if (!confirm(c.linked ? "Remove this from Validex? Your folder and files are not touched." : "Delete this uploaded copy? Its white-box test cases will stop working.")) return; await api("/api/code/" + c.id, {method: "DELETE"}); location.hash = "#/code"; };
  if ($("#crean")) $("#crean").onclick = async () => { $("#crean").disabled = true; $("#crean").textContent = "Analysing…";
    try { await api(`/api/code/${c.id}/reanalyse`, {method: "POST"}); codeView(c.id, tab); } catch (e) { $("#cerr").textContent = e.message; $("#crean").disabled = false; $("#crean").textContent = "Re-analyse"; } };
  const box = $("#ctab");
  if (tab === "functions") {
    box.innerHTML = `<div class="tablewrap"><table class="pt"><thead><tr><th>Function</th><th>File</th><th>Parameters</th><th title="Cyclomatic complexity = number of independent paths = minimum test cases for basis path testing">Complexity</th><th>Branches</th><th></th></tr></thead><tbody>
      ${a.functions.map(f => `<tr onclick="location.hash='#/code/${c.id}/fn/${encodeURIComponent(f.id)}'"><td><b class="mono">${esc(f.name)}</b>${f.doc ? `<div class="muted" style="font-size:.76rem;white-space:normal;max-width:380px">${esc(f.doc)}</div>` : ""}</td>
        <td class="mono muted" style="font-size:.78rem">${esc(f.file)}:${f.line}</td><td class="mono" style="font-size:.78rem;white-space:normal;max-width:260px">${esc(f.params.map(p => p.name + (p.type ? ": " + p.type : "") + (p.default != null ? " = " + p.default : "")).join(", "))}</td>
        <td><span class="cx ${f.complexity > 10 ? "bad" : f.complexity > 5 ? "mid" : ""}">${f.complexity}</span></td><td>${f.branches}</td>
        <td>${f.testable ? `<span class="btn" style="padding:4px 10px">Test it →</span>` : `<span class="muted" style="font-size:.76rem">${f.method ? "method: use Code mode" : "async"}</span>`}</td></tr>`).join("") || `<tr><td colspan="6" class="empty">No Python functions found.</td></tr>`}</tbody></table></div>`;
  } else if (tab === "routes") {
    routesTab(c, box);
  } else if (tab === "issues") {
    const by = {}; a.issues.forEach(i => (by[i.rule] = by[i.rule] || []).push(i));
    box.innerHTML = Object.values(by).map(list => { const i0 = list[0]; return `<div class="card" style="margin-bottom:12px"><h2><span><span class="pill ${i0.severity}">${i0.severity}</span> ${esc(i0.title)}</span><small>${list.length}×</small></h2>
      <p class="muted" style="margin:0 0 10px;font-size:.86rem"><b>How to fix:</b> ${esc(i0.fix)}</p>
      <ul class="issl">${list.map(i => `<li><a class="mono" href="#/code/${c.id}/files" onclick="setTimeout(()=>showFile(${c.id}, '${esc(i.file)}', ${i.line}),50)">${esc(i.file)}:${i.line}</a> <span>${esc(i.detail)}</span>
        ${isQA() ? `<button class="btn" style="padding:3px 9px;font-size:.76rem" onclick='bugForm(${esc(JSON.stringify({title: i.title + " in " + i.file, severity: i.severity, description: i.detail + "\n\nHow to fix: " + i.fix, steps: "Open " + i.file + " at line " + i.line, selector: i.file + ":" + i.line, snippet: i.snippet, expected: "Code passes the " + i.rule + " check", actual: i.detail}))})'>Report bug</button>` : ""}</li>`).join("")}</ul></div>`; }).join("")
      || `<div class="card empty">No code problems found.</div>`;
  } else {
    box.innerHTML = `<div class="grid" style="grid-template-columns:260px 1fr;align-items:start"><ul class="card filelist">${a.files.map(f => `<li><a href="javascript:void 0" data-f="${esc(f.path)}" class="mono">${esc(f.path)}</a><span class="muted">${f.lines}</span></li>`).join("")}</ul><div id="fview" class="card"><p class="muted">Pick a file.</p></div></div>`;
    box.querySelectorAll("[data-f]").forEach(x => x.onclick = () => showFile(c.id, x.dataset.f));
    if (a.files[0]) showFile(c.id, a.files[0].path);
  }
  window._code = c;
}
async function showFile(cid, path, line) {
  const v = $("#fview"); if (!v) return;
  const d = await api(`/api/code/${cid}/source?path=${encodeURIComponent(path)}`);
  const flags = {}; ((window._code || {}).analysis || {issues: []}).issues.filter(i => i.file === path).forEach(i => flags[i.line] = (flags[i.line] ? flags[i.line] + "; " : "") + i.title);
  v.innerHTML = `<h2 class="mono">${esc(path)} <small>${Object.keys(flags).length ? Object.keys(flags).length + " flagged lines (hover them)" : ""}</small></h2>${sourceHTML(d.text, 1, null, flags)}`;
  if (line) { const el = v.querySelectorAll(".ln")[line - 1]; if (el) { el.scrollIntoView({block: "center"}); el.classList.add("focus"); } }
}

// ------------------------------------------------------------------ function lab: test one function (no-code table or pytest code)
async function fnLab(cid, fid) {
  gnav("code");
  let f, c;
  try { [f, c] = await Promise.all([api(`/api/code/${cid}/function?id=${encodeURIComponent(fid)}`), api("/api/code/" + cid)]); }
  catch (e) { $("#main").innerHTML = `<div class="card empty">${esc(e.message)}</div>`; return; }
  const [modName, fnName] = f.id.split(":");
  let rows = [{inputs: f.params.map(p => p.default ?? "").filter(Boolean).length === f.params.length ? f.params.map(p => p.default).join(", ") : "", expected: "", why: ""}];
  let mode = "nocode", last = null;
  $("#main").innerHTML = `<div class="top"><div><div class="sub" style="margin:0 0 4px"><a href="#/code">White box</a> / <a href="#/code/${cid}">${esc(c.name)}</a> / function</div>
      <h1 class="mono">${esc(f.name)}(${esc(f.params.map(p => p.name).join(", "))})</h1>
      <div class="sub"><span class="mono">${esc(f.file)}:${f.line}</span><span>· complexity <b>${f.complexity}</b> → at least <b>${f.complexity}</b> test cases for basis path coverage</span><span>· ${f.branches} branch outcomes</span></div></div>
      <div class="actions"><div class="seg" role="tablist" aria-label="Test mode"><button data-m="nocode" aria-pressed="true">No-code</button><button data-m="code" aria-pressed="false">Code</button></div></div></div>
    ${f.doc ? `<p class="muted" style="margin:-8px 0 14px">${esc(f.doc)}</p>` : ""}
    <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);align-items:start">
      <div class="card"><h2>Source <small id="covnote">Run tests to see coverage: <span class="lg hit">ran</span> <span class="lg miss">never ran</span> <span class="lg part">only one branch</span></small></h2><div id="srcbox">${sourceHTML(f.source, f.line)}</div><div id="covbox" style="margin-top:12px"></div></div>
      <div class="card" id="lab"></div></div>`;
  document.querySelectorAll(".seg [data-m]").forEach(b => b.onclick = () => { mode = b.dataset.m; document.querySelectorAll(".seg [data-m]").forEach(x => x.setAttribute("aria-pressed", x === b)); draw(); });
  const toCode = () => {
    const lines = [`from ${modName} import ${fnName}`, "import pytest", "", ""];
    rows.filter(r => r.inputs !== "" || r.expected !== "").forEach((r, i) => {
      lines.push(`def test_${fnName}_${i + 1}():` + (r.why ? `  # ${r.why}` : ""));
      if (/^raises/i.test(r.expected)) lines.push(`    with pytest.raises(${(r.expected.slice(6).trim().split(":")[0] || "Exception")}):`, `        ${fnName}(${r.inputs})`);
      else if (r.expected) lines.push(`    assert ${fnName}(${r.inputs}) == ${/\d\.\d/.test(r.expected) ? `pytest.approx(${r.expected})` : r.expected}`);
      else lines.push(`    ${fnName}(${r.inputs})`);
      lines.push("", "");
    });
    return lines.join("\n").trim() + "\n";
  };
  let script = "";
  const draw = () => {
    const lab = $("#lab");
    if (mode === "code") {
      script = script || toCode();
      lab.innerHTML = `<h2>Code mode <small>pytest · the project folder is importable</small></h2>
        <textarea id="pyc" class="codeed" rows="18" spellcheck="false">${esc(script)}</textarea>
        <div class="abtns"><button class="btn" id="regen">Rebuild from the table</button><button class="btn primary" id="pyrun">Run with pytest</button>${isQA() ? `<button class="btn" id="pysave">Save as test case</button>` : ""}</div>
        <p class="err" id="laberr" role="alert"></p><pre class="out" id="pyout" hidden></pre>`;
      $("#pyc").oninput = e => script = e.target.value;
      $("#regen").onclick = () => { script = toCode(); draw(); };
      $("#pyrun").onclick = async () => { $("#laberr").textContent = ""; $("#pyrun").disabled = true; $("#pyrun").textContent = "Running…";
        try { const r = await jpost(`/api/code/${cid}/pytest`, {script}); $("#pyout").hidden = false; $("#pyout").className = "out " + r.status; $("#pyout").textContent = r.output; }
        catch (e) { $("#laberr").textContent = e.message; } $("#pyrun").disabled = false; $("#pyrun").textContent = "Run with pytest"; };
      if ($("#pysave")) $("#pysave").onclick = async () => { const t = prompt("Test case title", `${fnName}: unit tests`); if (!t) return;
        try { const tc = await jpost("/api/testcases", {title: t, type: "code", codebase_id: cid, function: f.id, script, priority: "medium"}); location.hash = "#/test/" + tc.id; } catch (e) { $("#laberr").textContent = e.message; } };
      return;
    }
    lab.innerHTML = `<h2>Test cases for this function <small>No-code: write inputs exactly as you'd pass them in Python</small></h2>
      <div class="params">${f.params.map(p => `<span class="mono"><b>${esc(p.name)}</b>${p.type ? ": " + esc(p.type) : ""}${p.default != null ? " = " + esc(p.default) : ""}</span>`).join("") || `<span class="muted">No parameters</span>`}</div>
      <table class="pt inrows"><thead><tr><th style="width:30px">#</th><th style="width:36%">Inputs <span class="muted" style="font-weight:500">e.g. 5, "staff"</span></th><th style="width:24%">Expected <span class="muted" style="font-weight:500">10 · "Gold" · raises ValueError</span></th><th>Result</th><th></th></tr></thead>
      <tbody>${rows.map((r, i) => { const res = last && last.results[i];
        return `<tr><td class="muted">${i + 1}</td><td><input class="mono" data-i="${i}" data-k="inputs" value="${esc(r.inputs)}">${r.why ? `<div class="why">${esc(r.why)}</div>` : ""}</td>
          <td><input class="mono" data-i="${i}" data-k="expected" value="${esc(r.expected)}"></td>
          <td style="white-space:normal;min-width:130px">${res ? `${tcPill(res.status)}<div class="mono" style="font-size:.74rem;margin-top:3px;word-break:break-word">${esc(res.actual.length > 90 ? res.actual.slice(0, 90) + "…" : res.actual)}</div>${res.status !== "pass" && res.detail && !res.actual.startsWith("raises") ? `<div class="muted" style="font-size:.72rem">${esc(res.detail)}</div>` : ""}` : ""}</td>
          <td><button class="x" data-del="${i}" aria-label="Remove row">×</button></td></tr>`; }).join("")}</tbody></table>
      <div class="abtns"><button class="btn" id="addrow">+ Add row</button><button class="btn" id="sugg" title="Boundary value analysis + equivalence partitioning">Suggest inputs (BVA + EP)</button>
        <button class="btn primary" id="runlab">Run ${rows.length} test${rows.length === 1 ? "" : "s"}</button>${canWhite() ? `<button class="btn" id="savelab">Save rows as test cases</button>` : ""}</div>
      <p class="err" id="laberr" role="alert"></p>
      ${last ? `<div class="sumline">${["pass", "fail", "error"].map(s => { const n = last.results.filter(r => r.status === s).length; return n ? `${tcPill(s)} <b>${n}</b>` : ""; }).join(" ")}
        ${last.results.some(r => r.status === "fail") && isQA() ? `<button class="btn" id="bugfail" style="margin-left:auto">Report failures as a bug</button>` : ""}</div>` : ""}
      <p class="muted" style="font-size:.78rem;margin-top:10px">Tip: suggested rows fill the inputs. You add the expected value from the requirement (the function's doc), not from what the code does.</p>`;
    lab.querySelectorAll("input[data-i]").forEach(inp => inp.oninput = () => { rows[+inp.dataset.i][inp.dataset.k] = inp.value; });
    lab.querySelectorAll("[data-del]").forEach(b => b.onclick = () => { rows.splice(+b.dataset.del, 1); if (!rows.length) rows.push({inputs: "", expected: ""}); last = null; draw(); });
    $("#addrow").onclick = () => { rows.push({inputs: "", expected: ""}); last = null; draw(); };
    $("#sugg").onclick = async () => { const s = await api(`/api/code/${cid}/suggest?id=${encodeURIComponent(f.id)}`);
      rows = rows.filter(r => r.inputs || r.expected).concat(s.suggestions.map(x => ({inputs: x.inputs, expected: "", why: x.why}))); last = null; draw(); };
    $("#runlab").onclick = async () => { $("#laberr").textContent = ""; $("#runlab").disabled = true; $("#runlab").textContent = "Running…";
      try { last = await jpost(`/api/code/${cid}/try`, {function: f.id, cases: rows}); if (last.error) $("#laberr").textContent = last.error; showCov(last); }
      catch (e) { $("#laberr").textContent = e.message; } draw(); };
    if ($("#savelab")) $("#savelab").onclick = async () => {
      const keep = rows.filter(r => r.inputs !== "" || r.expected !== "");
      if (!keep.length) { $("#laberr").textContent = "Fill in at least one row."; return; }
      const r = await jpost("/api/testcases/bulk", {cases: keep.map(x => ({title: `${fnName}(${x.inputs})${x.why ? " · " + x.why : ""}`.slice(0, 140), type: "whitebox", codebase_id: cid, function: f.id, inputs: x.inputs, expected: x.expected, priority: "medium", module: modName}))});
      $("#laberr").style.color = "var(--pass)"; $("#laberr").innerHTML = `Saved ${r.created.length} test case${r.created.length === 1 ? "" : "s"}. <a href="#/tests">Open test cases →</a>`; };
    if ($("#bugfail")) $("#bugfail").onclick = () => { const bad = last.results.map((r, i) => [r, rows[i]]).filter(([r]) => r.status === "fail");
      bugForm({title: `${fnName}() returns wrong results`, severity: "serious", description: `White-box test of ${f.id} (${f.file}:${f.line}) failed for ${bad.length} input(s).`,
        steps: bad.map(([r, x]) => `${fnName}(${x.inputs}) → expected ${x.expected}, got ${r.actual}`).join("\n"), expected: bad[0][1].expected, actual: bad[0][0].actual, selector: `${f.file}:${f.line}`, snippet: `def ${fnName}(…)`}); };
  };
  const showCov = r => { if (!r || !r.coverage) return; $("#srcbox").innerHTML = sourceHTML(r.source, r.start_line, r.coverage); $("#covbox").innerHTML = covBlock(r.coverage); };
  draw();
}

// ------------------------------------------------------------------ test cases
async function testsView() {
  gnav("tests");
  const here = location.hash;
  const st = await api("/api/testcases/stats");
  if (location.hash !== here) return;
  const draw = async () => {
    const qs = new URLSearchParams(Object.entries(tcFilter).filter(([, v]) => v));
    const rows = await api("/api/testcases?" + qs);
    $("#tlist").innerHTML = rows.length ? `<table class="pt"><thead><tr><th><input type="checkbox" id="tall" aria-label="Select all"></th><th>ID</th><th>Title</th><th>Type</th><th>Priority</th><th>What it tests</th><th>Result</th><th>Last run</th><th>Bug</th></tr></thead><tbody>
      ${rows.map(r => `<tr><td onclick="event.stopPropagation()"><input type="checkbox" class="tsel" value="${r.id}" aria-label="Select ${esc(r.code)}"></td>
        <td class="mono" onclick="location.hash='#/test/${r.id}'"><b>${esc(r.code)}</b></td><td onclick="location.hash='#/test/${r.id}'" style="white-space:normal;min-width:220px"><b>${esc(r.title)}</b></td>
        <td onclick="location.hash='#/test/${r.id}'">${typePill(r.type)}</td><td onclick="location.hash='#/test/${r.id}'"><span class="prio ${r.priority}">${esc(r.priority)}</span></td>
        <td class="mono" style="font-size:.76rem;max-width:280px;overflow:hidden;text-overflow:ellipsis" onclick="location.hash='#/test/${r.id}'">${r.type === "whitebox" ? esc(`${(r.function || "").split(":")[1]}(${r.inputs || ""}) → ${r.expected || "?"}`) : r.type === "blackbox" ? esc(`${r.steps.length} steps on ${r.base_url || "practice site"}`) : "pytest"}</td>
        <td onclick="location.hash='#/test/${r.id}'">${tcPill(r.status)}</td><td class="muted" onclick="location.hash='#/test/${r.id}'">${r.last_run ? ago(r.last_run) : "–"}</td>
        <td>${r.bug_id ? `<a href="#/bug/${r.bug_id}">#${r.bug_id}</a>` : "–"}</td></tr>`).join("")}</tbody></table>` : `<div class="empty">No test cases match. ${isQA() ? "Write one, upload a CSV, or create them from a function in White box." : ""}</div>`;
    if ($("#tall")) $("#tall").onchange = e => document.querySelectorAll(".tsel").forEach(x => x.checked = e.target.checked);
  };
  const k = st.by_status;
  $("#main").innerHTML = `<div class="top"><div><h1>Test cases</h1><div class="sub">Testers write or upload test cases, run them, and report failures as bugs. Developers can run them to check their fixes.</div></div>
    <div class="actions"><a class="btn" href="/api/testcase-report" target="_blank" rel="noopener">Test case report</a><a class="btn" href="/api/testcase-report.pdf">Report PDF</a>
      <button class="btn" id="timp">Upload test cases</button><button class="btn primary" onclick="tcForm({})">New test case</button></div></div>
    <div class="grid k6" style="margin-bottom:16px">${[["Test cases", st.total, ""], ["Passed", k.pass, "pass"], ["Failed", k.fail, "fail"], ["Errors", k.error, "warn"], ["Not run yet", k.not_run, ""],
      ["Pass rate", st.pass_rate == null ? "–" : st.pass_rate + "%", ""]].map(([l, v, c]) => `<div class="kpi ${c}"><b>${v}</b><span>${l}</span></div>`).join("")}</div>
    <div class="filters" role="toolbar" aria-label="Filter test cases">
      ${[["", "All types"], ["blackbox", "Black box"], ["whitebox", "White box"], ["code", "Code"]].map(([v, l]) => `<button class="fchip" data-ty="${v}" aria-pressed="${tcFilter.type === v}">${l}</button>`).join("")}
      <select id="tst" aria-label="Result"><option value="">Any result</option>${Object.entries(TC_ST).map(([v, [l]]) => `<option value="${v}" ${tcFilter.status === v ? "selected" : ""}>${l}</option>`).join("")}</select>
      <input type="search" id="tq" placeholder="Search test cases" value="${esc(tcFilter.q)}" aria-label="Search test cases">
      <span style="margin-left:auto;display:flex;gap:8px"><button class="btn" id="trunsel">Run selected</button><button class="btn primary" id="trunall">Run all shown</button></span></div>
    <p class="err" id="terr2" role="alert"></p><div id="tlist" class="tablewrap" style="padding:4px 6px"></div>`;
  document.querySelectorAll("[data-ty]").forEach(b => b.onclick = () => { tcFilter.type = b.dataset.ty; document.querySelectorAll("[data-ty]").forEach(x => x.setAttribute("aria-pressed", x === b)); draw(); });
  $("#tst").onchange = e => { tcFilter.status = e.target.value; draw(); };
  let t; $("#tq").oninput = e => { clearTimeout(t); t = setTimeout(() => { tcFilter.q = e.target.value; draw(); }, 300); };
  const runIds = async (ids, btn) => {
    if (!ids.length) { $("#terr2").textContent = "Tick the test cases to run first."; return; }
    $("#terr2").textContent = ""; const old = btn.textContent; btn.disabled = true; btn.textContent = `Running ${ids.length}…`;
    try { const r = await jpost("/api/testcases/run", {ids}); const f = r.filter(x => x.status !== "pass").length;
      $("#terr2").style.color = f ? "var(--fail)" : "var(--pass)"; $("#terr2").textContent = `Ran ${r.length}: ${r.length - f} passed, ${f} failed or errored.`; }
    catch (e) { $("#terr2").style.color = ""; $("#terr2").textContent = e.message; }
    btn.disabled = false; btn.textContent = old; testsViewRefresh(draw);
  };
  $("#trunsel").onclick = e => runIds([...document.querySelectorAll(".tsel:checked")].map(x => +x.value), e.target);
  $("#trunall").onclick = e => runIds([...document.querySelectorAll(".tsel")].map(x => +x.value), e.target);
  if ($("#timp")) $("#timp").onclick = importForm;
  draw();
}
async function testsViewRefresh(draw) {
  const st = await api("/api/testcases/stats"), k = st.by_status;
  document.querySelectorAll("#main .kpi b").forEach((b, i) => b.textContent = [st.total, k.pass, k.fail, k.error, k.not_run, st.pass_rate == null ? "–" : st.pass_rate + "%"][i]);
  draw();
}

async function importForm() {
  const codes = await api("/api/code"), d = $("#bugdlg");
  d.innerHTML = `<form method="dialog" id="impf" class="bform"><header><h2>Upload test cases</h2><button type="button" class="btn" id="ix">Cancel</button></header>
    <p class="muted" style="font-size:.86rem">A CSV, JSON or TXT file. Two CSV layouts are understood:</p>
    <div class="row2"><div class="card" style="padding:12px"><b>Black box</b> (one row per step)<pre class="out">case_id,title,action,target,value
TC01,Login works,goto,,/login
TC01,,fill,#user,student
TC01,,click,#submit,
TC01,,expect_text,#message,Welcome</pre><a href="/static/samples/test_cases.csv" download>Sample file</a></div>
    ${canWhite() ? `<div class="card" style="padding:12px"><b>White box</b> (one row per test)<pre class="out">case_id,title,function,inputs,expected
WB01,1 day late,calculate_fine,"1, 'public'",10
WB02,Negative,calculate_fine,-1,raises ValueError</pre><a href="/static/samples/whitebox_cases.csv" download>Sample file</a></div>` : ""}</div>
    <label class="lbl" for="ifile">File</label><input type="file" id="ifile" accept=".csv,.json,.txt" required>
    <div class="row2"><div ${canWhite() ? "" : "hidden"}><label class="lbl" for="icb">Code (for white-box rows)</label><select id="icb"><option value="">–</option>${codes.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></div>
      <div><label class="lbl" for="ibase">Website (for black-box rows)</label><input id="ibase" placeholder="${esc(location.origin)}/demo/"></div></div>
    <p class="err" id="ierr" role="alert"></p><div style="display:flex;justify-content:flex-end"><button class="btn primary">Upload</button></div></form>`;
  d.showModal(); $("#ix").onclick = () => d.close();
  $("#impf").onsubmit = async e => { e.preventDefault(); const fd = new FormData(); fd.append("file", $("#ifile").files[0]); fd.append("codebase_id", $("#icb").value); fd.append("base_url", $("#ibase").value);
    try { const r = await api("/api/testcases/import", {method: "POST", body: fd});
      $("#ierr").style.color = r.problems.length ? "var(--warn)" : "var(--pass)";
      $("#ierr").innerHTML = `Created ${r.created.length} test case${r.created.length === 1 ? "" : "s"}.` + (r.problems.length ? `<br>Skipped: ${r.problems.map(esc).join("<br>")}` : "");
      if (!r.problems.length) setTimeout(() => { d.close(); route(); }, 700); }
    catch (err) { $("#ierr").textContent = err.message; } };
}

async function tcForm(tc) {
  if (!canCase(tc.type || "blackbox")) return;
  const [codes] = await Promise.all([canWhite() ? api("/api/code") : [], loadTeam()]);
  let type = tc.type || "blackbox", steps = (tc.steps && tc.steps.length) ? tc.steps.map(s => ({...s})) : [{action: "goto", target: "", value: "/"}, {action: "expect_text", target: "body", value: ""}];
  let fns = [];
  const d = $("#bugdlg");
  const loadFns = async id => { fns = id ? (await api("/api/code/" + id)).analysis.functions.filter(f => f.testable) : []; };
  if (tc.codebase_id || codes[0]) await loadFns(tc.codebase_id || codes[0].id);
  const draw = () => {
    d.innerHTML = `<form method="dialog" id="tcf" class="bform"><header><h2>${tc.id ? "Edit " + esc(tc.code) : "New test case"}</h2><button type="button" class="btn" id="tx">Cancel</button></header>
      <div class="seg" style="margin-top:4px">${Object.entries({blackbox: "Black box · website steps", whitebox: "White box · a function", code: "Code · pytest"}).filter(([k]) => canCase(k)).map(([k, l]) => `<button type="button" data-t="${k}" aria-pressed="${type === k}">${l}</button>`).join("")}</div>
      <label class="lbl" for="tt">Title</label><input id="tt" value="${esc(tc.title || "")}" required placeholder="What should happen">
      <div class="row3"><div><label class="lbl" for="tp">Priority</label><select id="tp">${["high", "medium", "low"].map(p => `<option ${p === (tc.priority || "medium") ? "selected" : ""}>${p}</option>`).join("")}</select></div>
        <div><label class="lbl" for="tm">Module / feature</label><input id="tm" value="${esc(tc.module || "")}" placeholder="e.g. Login"></div>
        <div><label class="lbl" for="tas">Assigned tester</label><select id="tas"><option value="">–</option>${TEAM.filter(u => u.active).map(u => `<option value="${u.id}" ${u.id === tc.assignee_id ? "selected" : ""}>${esc(u.name)}</option>`).join("")}</select></div></div>
      <label class="lbl" for="tdsc">Description / preconditions</label><textarea id="tdsc" rows="2">${esc(tc.description || "")}</textarea>
      ${type === "blackbox" ? `<label class="lbl" for="tbase">Website</label><input id="tbase" value="${esc(tc.base_url || "")}" placeholder="Leave empty for the practice site (${esc(location.origin)}/demo/)">
        <label class="lbl">Steps <span class="muted" style="font-weight:500">target = CSS selector or text="Label"</span></label>
        <table class="pt inrows"><thead><tr><th>#</th><th>Action</th><th>Target</th><th>Value</th><th></th></tr></thead><tbody>${steps.map((s, i) => `<tr><td class="muted">${i + 1}</td>
          <td><select data-s="${i}" data-k="action">${STEP_ACTIONS.map(a => `<option ${a === s.action ? "selected" : ""}>${a}</option>`).join("")}</select></td>
          <td><input class="mono" data-s="${i}" data-k="target" value="${esc(s.target)}"></td><td><input class="mono" data-s="${i}" data-k="value" value="${esc(s.value)}"></td>
          <td><button type="button" class="x" data-sd="${i}" aria-label="Remove step">×</button></td></tr>`).join("")}</tbody></table>
        <button type="button" class="btn" id="addst" style="margin-top:6px">+ Add step</button>`
      : type === "whitebox" ? `<div class="row2"><div><label class="lbl" for="tcb">Code</label><select id="tcb">${codes.map(c => `<option value="${c.id}" ${c.id === (tc.codebase_id || (codes[0] || {}).id) ? "selected" : ""}>${esc(c.name)}</option>`).join("") || `<option value="">Upload code first</option>`}</select></div>
        <div><label class="lbl" for="tfn">Function</label><select id="tfn">${fns.map(f => `<option value="${esc(f.id)}" ${f.id === tc.function ? "selected" : ""}>${esc(f.id.replace(":", "."))}(${esc(f.params.map(p => p.name).join(", "))})</option>`).join("")}</select></div></div>
        <div class="row2"><div><label class="lbl" for="tin">Inputs</label><input id="tin" class="mono" value="${esc(tc.inputs || "")}" placeholder='5, "staff"'></div>
        <div><label class="lbl" for="tex">Expected</label><input id="tex" class="mono" value="${esc(tc.expected || "")}" placeholder='10   or   "Gold"   or   raises ValueError'></div></div>`
      : `<div class="row2"><div><label class="lbl" for="tcb">Code to import (optional)</label><select id="tcb"><option value="">None (e.g. a Playwright test)</option>${codes.map(c => `<option value="${c.id}" ${c.id === tc.codebase_id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></div>
        <div><label class="lbl" for="tbase">BASE_URL for website tests</label><input id="tbase" value="${esc(tc.base_url || "")}" placeholder="${esc(location.origin)}/demo/"></div></div>
        <label class="lbl" for="tscr">pytest code</label><textarea id="tscr" class="codeed" rows="12" spellcheck="false">${esc(tc.script || "import os\nfrom playwright.sync_api import sync_playwright\n\nBASE_URL = os.environ.get(\"BASE_URL\", \"\")\n\n\ndef test_home_page_has_title():\n    with sync_playwright() as p:\n        b = p.chromium.launch()\n        page = b.new_page()\n        page.goto(BASE_URL)\n        assert page.title() != \"\"\n        b.close()\n")}</textarea>`}
      <p class="err" id="tcerr" role="alert"></p><div style="display:flex;justify-content:flex-end;gap:8px"><button class="btn primary">${tc.id ? "Save" : "Create test case"}</button></div></form>`;
    if (!d.open) d.showModal();
    $("#tx").onclick = () => d.close();
    const keep = () => { tc = {...tc, title: $("#tt").value, priority: $("#tp").value, module: $("#tm").value, description: $("#tdsc").value, assignee_id: +$("#tas").value || null};
      if ($("#tbase")) tc.base_url = $("#tbase").value; if ($("#tin")) { tc.inputs = $("#tin").value; tc.expected = $("#tex").value; tc.function = $("#tfn").value; }
      if ($("#tcb")) tc.codebase_id = +$("#tcb").value || null; if ($("#tscr")) tc.script = $("#tscr").value; };
    d.querySelectorAll("[data-t]").forEach(b => b.onclick = () => { keep(); type = b.dataset.t; draw(); });
    d.querySelectorAll("[data-s]").forEach(x => x.oninput = x.onchange = () => { steps[+x.dataset.s][x.dataset.k] = x.value; });
    d.querySelectorAll("[data-sd]").forEach(b => b.onclick = () => { keep(); steps.splice(+b.dataset.sd, 1); draw(); });
    if ($("#addst")) $("#addst").onclick = () => { keep(); steps.push({action: "click", target: "", value: ""}); draw(); };
    if ($("#tcb") && type === "whitebox") $("#tcb").onchange = async e => { keep(); await loadFns(+e.target.value); tc.function = ""; draw(); };
    $("#tcf").onsubmit = async e => { e.preventDefault(); keep();
      const body = {title: tc.title, type, priority: tc.priority, module: tc.module, description: tc.description, assignee_id: tc.assignee_id, base_url: tc.base_url || "",
        steps: type === "blackbox" ? steps : [], codebase_id: tc.codebase_id, function: type === "whitebox" ? tc.function : (tc.function || ""), inputs: tc.inputs || "", expected: tc.expected || "", script: type === "code" ? tc.script : ""};
      try { const r = tc.id ? await jpost("/api/testcases/" + tc.id, body, "PUT") : await jpost("/api/testcases", body); d.close(); location.hash = "#/test/" + r.id; if (tc.id) testView(r.id); }
      catch (err) { $("#tcerr").textContent = err.message; } };
  };
  draw();
}

async function testView(id) {
  gnav("tests");
  let t; try { t = await api("/api/testcases/" + id); } catch { $("#main").innerHTML = `<div class="card empty">Test case doesn't exist.</div>`; return; }
  const run = t.runs[0], det = run ? run.detail : {};
  const what = t.type === "whitebox" ? `<dt>Function</dt><dd class="mono">${esc((t.function || "").replace(":", "."))} <span class="muted">in ${esc(t.codebase || "deleted code")}</span> ${t.codebase_id ? `<a href="#/code/${t.codebase_id}/fn/${encodeURIComponent(t.function)}">open in function lab</a>` : ""}</dd>
      <dt>Inputs</dt><dd class="mono">${esc(t.inputs || "(none)")}</dd><dt>Expected</dt><dd class="mono">${esc(t.expected || "(no error)")}</dd>`
    : t.type === "blackbox" ? `<dt>Website</dt><dd class="mono">${esc(t.base_url || location.origin + "/demo/ (practice site)")}</dd><dt>Steps</dt><dd><ol class="steps">${t.steps.map(s => `<li><b>${esc(s.action)}</b> <code>${esc(s.target)}</code> ${esc(s.value)}</li>`).join("")}</ol></dd>`
    : `<dt>Code</dt><dd><pre class="out">${esc(t.script)}</pre></dd>`;
  $("#main").innerHTML = `<div class="top"><div><div class="sub" style="margin:0 0 4px"><a href="#/tests">Test cases</a> / ${esc(t.code)}</div><h1>${esc(t.title)}</h1>
      <div class="sub">${tcPill(t.status)} ${typePill(t.type)} <span class="prio ${t.priority}">${esc(t.priority)}</span><span>Written by ${esc(t.author || "–")} ${ago(t.created)}</span>${t.assignee ? `<span>· tester ${esc(t.assignee)}</span>` : ""}
      ${t.bug_id ? `<span>· bug <a href="#/bug/${t.bug_id}">#${t.bug_id}</a> (${esc(ST_LABEL[t.bug_status] || t.bug_status || "")})</span>` : ""}</div></div>
      <div class="actions"><button class="btn" id="tcode">View as code</button>${canCase(t.type) ? `<button class="btn" id="tedit">Edit</button><button class="btn" id="tdel" style="color:var(--fail)">Delete</button>` : ""}<button class="btn primary" id="trun">Run now</button></div></div>
    <p class="err" id="terr" role="alert"></p>
    <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start">
      <div class="grid"><div class="card"><h2>Test case</h2><dl class="dl">${t.module ? `<dt>Module</dt><dd>${esc(t.module)}</dd>` : ""}${t.description ? `<dt>Description</dt><dd style="white-space:pre-wrap">${esc(t.description)}</dd>` : ""}${what}</dl></div>
        <div class="card"><h2>Run history <small>${t.runs.length}</small></h2><ul class="feed">${t.runs.map(r => `<li><span>${tcPill(r.status)} <b>${esc(r.user || "")}</b> <span class="muted">${esc((r.actual || "").slice(0, 90))}</span></span><span class="muted" style="white-space:nowrap">${ago(r.created)}</span></li>`).join("") || `<li class="muted">Never run.</li>`}</ul></div></div>
      <div class="grid"><div class="card" style="border-left:4px solid ${(TC_ST[t.status] || TC_ST.not_run)[1]}"><h2>Latest result ${run ? `<small>${esc(run.created.slice(0, 16))} by ${esc(run.user || "")}</small>` : ""}</h2>
        ${run ? `<dl class="dl"><dt>Result</dt><dd>${tcPill(run.status)}</dd><dt>Actual</dt><dd class="mono" style="white-space:pre-wrap">${esc(run.actual || "")}</dd>${det.detail && det.detail !== run.actual ? `<dt>Detail</dt><dd>${esc(det.detail)}</dd>` : ""}
          ${det.printed ? `<dt>Printed</dt><dd><pre class="out">${esc(det.printed)}</pre></dd>` : ""}</dl>
          ${det.steps ? `<ol class="stepres">${det.steps.map(s => `<li class="${s.status}"><div><b>${esc(s.action)}</b> <code>${esc(s.target)}</code> ${esc(s.value)} <span class="muted">· ${esc(s.detail)}</span></div>${s.shot ? `<img src="/testruns/${esc(s.shot)}" alt="Screenshot after step" loading="lazy" onclick="zoom(this.src)">` : ""}</li>`).join("")}</ol>` : ""}
          ${det.output ? `<pre class="out ${run.status}">${esc(det.output)}</pre>` : ""}
          ${run.status !== "pass" && isQA() && !(t.bug_id && t.bug_status !== "closed") ? `<button class="btn primary" id="tbug" style="margin-top:12px">Report bug from this failure</button>` : ""}` : `<p class="muted">Not run yet. Click <b>Run now</b>.</p>`}</div>
        ${det.coverage ? `<div class="card"><h2>Coverage of ${esc((t.function || "").split(":")[1] || "")}() <small>lines: this test case · numbers: all cases of this function run together</small></h2>${sourceHTML(det.source, det.start_line, {hit: det.lines, missed: [...det.coverage.hit, ...det.coverage.missed].filter(l => !det.lines.includes(l)), branch_detail: []})}<div style="margin-top:12px">${covBlock(det.coverage)}</div></div>` : ""}</div></div>`;
  $("#trun").onclick = async () => { $("#trun").disabled = true; $("#trun").textContent = "Running…"; $("#terr").textContent = "";
    try { await jpost("/api/testcases/run", {ids: [t.id]}); testView(t.id); } catch (e) { $("#terr").textContent = e.message; $("#trun").disabled = false; $("#trun").textContent = "Run now"; } };
  $("#tcode").onclick = async () => { const c = await api(`/api/testcases/${t.id}/code`); const d = $("#bugdlg");
    d.innerHTML = `<div class="bform"><header><h2>${esc(t.code)} as pytest code</h2><span style="display:flex;gap:8px"><button class="btn" id="cdl">Download ${esc(c.filename)}</button><button class="btn" id="cx">Close</button></span></header><pre class="out code">${esc(c.code)}</pre></div>`;
    d.showModal(); $("#cx").onclick = () => d.close();
    $("#cdl").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([c.code], {type: "text/x-python"})); a.download = c.filename; a.click(); }; };
  if ($("#tedit")) $("#tedit").onclick = () => tcForm(t);
  if ($("#tdel")) $("#tdel").onclick = async () => { if (!confirm(`Delete ${t.code}?`)) return; await api("/api/testcases/" + t.id, {method: "DELETE"}); location.hash = "#/tests"; };
  if ($("#tbug")) $("#tbug").onclick = () => bugForm({title: `${t.code} failed: ${t.title}`, severity: t.priority === "high" ? "serious" : "moderate", testcase_id: t.id,
    page_url: t.type === "blackbox" ? (det.base || t.base_url || "") : "", description: `Test case ${t.code} (${TC_TYPE[t.type]}) failed on ${run.created.slice(0, 16)}.${t.description ? "\n\n" + t.description : ""}`,
    steps: t.type === "whitebox" ? `Call ${(t.function || "").replace(":", ".")}(${t.inputs})` : t.type === "blackbox" ? t.steps.map((s, i) => `${i + 1}. ${s.action} ${s.target} ${s.value}`.trim()).join("\n") : "Run the pytest code in the test case",
    expected: t.expected || (t.type === "blackbox" ? "All steps pass" : "Tests pass"), actual: run.actual || det.detail || "",
    selector: t.type === "whitebox" ? (t.function || "") : "", images: [], scan_id: ""});
}

// ------------------------------------------------------------------ routes found in the code + API tests on the running site + route coverage
const API_RES = {pass: ["Pass", "var(--pass)"], warn: ["Warning", "var(--warn)"], fail: ["Fail", "var(--fail)"], error: ["No answer", "var(--minor)"], skip: ["Skipped", "var(--minor)"]};
const apiPill = r => `<span class="spill" style="background:${(API_RES[r] || API_RES.skip)[1]}">${(API_RES[r] || API_RES.skip)[0]}</span>`;
async function routesTab(c, box) {
  const routes = c.analysis.routes || [];
  if (!routes.length) { box.innerHTML = `<div class="card empty">No web routes found. Validex looks for Flask (@app.route, @bp.get…), FastAPI (@app.get…) and Django (urls.py path()) routes.</div>`; return; }
  const isDemo = /demo_code$/i.test(c.source_path || "");
  const base = (c.api && c.api.base_url) || (isDemo ? location.origin : "http://localhost:5000");
  const cov = await api(`/api/code/${c.id}/coverage`);
  const draw = (cov) => {
    const api_ = c.api, sm = cov.summary;
    const byRoute = {}; ((api_ && api_.results) || []).forEach(r => (byRoute[r.route] = byRoute[r.route] || []).push(r));
    box.innerHTML = `<div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);align-items:start;margin-bottom:20px">
              <div class="card"><h2>Route coverage</h2>
          <div class="covgrid" style="grid-template-columns:1fr"><div><b>${sm.pct ?? "–"}%</b><span>of ${sm.routes} routes reached by black-box testing</span>
            <div class="track" style="height:8px"><i style="width:${sm.pct || 0}%;background:var(--pass)"></i></div>
            <small>${sm.by_scan} by the website scan · ${sm.by_api} by the API tests</small></div></div>
          <label class="lbl" for="covscan">Website scan to compare</label>
          <select id="covscan">${cov.scans.length ? cov.scans.map(s => `<option value="${esc(s.id)}" ${cov.scan && s.id === cov.scan.id ? "selected" : ""}>${esc(s.url)} · ${esc(s.started.slice(5, 16))}</option>`).join("") : `<option>No finished website scans yet</option>`}</select>
          ${!cov.scans.length ? `<p class="muted" style="font-size:.8rem">Run a website scan (Black box) of the same app to see which routes the crawler reaches.</p>` : ""}</div>
        <div class="card" style="padding:12px 14px"><h2 style="margin-bottom:8px">Routes in the code <small>Scan · API</small></h2>
          <ul class="routel" style="columns:1">${cov.routes.map(r => `<li><span class="rm m-${r.method.toLowerCase()}">${esc(r.method)}</span><span class="mono rp" title="${esc(r.function)}() · ${esc(r.file)}:${r.line}">${esc(r.path)}</span>
            <span class="rc" title="Reached by the website scan">${r.by_scan ? "✓" : "<i>–</i>"}</span><span class="rc" title="Reached by the API tests">${r.by_api ? "✓" : "<i>–</i>"}</span></li>`).join("")}</ul>
          <p class="muted" style="font-size:.74rem;margin:8px 0 0">Columns: reached by the website scan · called by the API tests</p></div></div>
      <div class="grid">
        <div class="card"><h2>API tests on the running site <small>${api_ ? `last run ${ago(api_.ran)} on ${esc(api_.base_url)}` : "not run yet"}</small></h2>
          <p class="muted" style="margin:-6px 0 12px;font-size:.88rem">Each route found in the code is called on the live app: a normal request, numbers replaced with text, missing parameters, unknown ids, empty and malformed bodies. Server errors (5xx) fail; accepting bad input is a warning. Routes that change data (PUT, PATCH, DELETE) are not called.</p>
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center"><input id="apibase" class="mono" style="flex:1;min-width:260px" value="${esc(base)}" aria-label="Address the app is running at">
            <button class="btn primary" id="apirun">Run API tests</button></div>
          ${isDemo ? `<p class="muted" style="font-size:.8rem;margin:8px 0 0">The practice app runs inside Validex, so its address is this server (${esc(location.origin)}).</p>` : ""}
          <p class="err" id="apierr" role="alert"></p>
          ${api_ ? `<div class="sumline" style="margin-bottom:12px">${Object.entries(api_.summary).filter(([, n]) => n).map(([k, n]) => `${apiPill(k)} <b>${n}</b>`).join(" ")}</div>
            <div class="tablewrap" style="box-shadow:none"><table class="pt"><thead><tr><th>Route</th><th>Check</th><th>Status</th><th>Time</th><th>Result</th><th></th></tr></thead><tbody>
            ${Object.entries(byRoute).map(([route, rows]) => rows.map((r, i) => `<tr style="cursor:default">${i === 0 ? `<td rowspan="${rows.length}" class="mono" style="vertical-align:top;white-space:normal;font-size:.82rem"><b>${esc(route)}</b><div class="muted" style="font-size:.74rem">${esc(r.function)}() · ${esc(r.file)}:${r.line}</div></td>` : ""}
              <td style="white-space:normal;font-size:.86rem">${esc(r.check)}<div class="muted mono" style="font-size:.72rem;word-break:break-all">${esc(r.method)} ${esc(r.url.replace(api_.base_url, ""))}</div></td>
              <td class="mono">${r.status ?? "–"}</td><td class="mono">${r.ms != null ? r.ms + " ms" : "–"}</td>
              <td style="white-space:normal;min-width:180px">${apiPill(r.result)}<div class="muted" style="font-size:.76rem;margin-top:3px">${esc(r.detail)}</div></td>
              <td>${r.result === "fail" && isQA() ? `<button class="btn" style="padding:5px 10px;font-size:.78rem" data-bug='${esc(JSON.stringify({title: `${r.route} crashes: ${r.check}`, severity: "serious",
                page_url: r.url, description: `API test of ${r.route} (${r.function}() in ${r.file}:${r.line}) got HTTP ${r.status}.\n\n${r.detail}`,
                steps: `${r.method} ${r.url}`, expected: r.expect === "4xx" ? "A 400-range error reply" : "A normal reply (no server error)", actual: `HTTP ${r.status}`, selector: `${r.file}:${r.line}`}))}'>Report bug</button>` : ""}</td></tr>`).join("")).join("")}</tbody></table></div>` : ""}
        </div></div>`;
    $("#apirun").onclick = async () => { $("#apierr").textContent = ""; $("#apirun").disabled = true; $("#apirun").textContent = "Testing…";
      try { c.api = await jpost(`/api/code/${c.id}/api-test`, {base_url: $("#apibase").value}); draw(await api(`/api/code/${c.id}/coverage` + (cov.scan ? "?scan=" + cov.scan.id : ""))); }
      catch (e) { $("#apierr").textContent = e.message; $("#apirun").disabled = false; $("#apirun").textContent = "Run API tests"; } };
    $("#covscan").onchange = async e => draw(await api(`/api/code/${c.id}/coverage?scan=${encodeURIComponent(e.target.value)}`));
    box.querySelectorAll("[data-bug]").forEach(b => b.onclick = () => bugForm(JSON.parse(b.dataset.bug)));
  };
  draw(cov);
}
