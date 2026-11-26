// Validex: one "Start testing" wizard.
// 1) Black box or white box  2) what to test  3) anything specific? (yes: only that, no: everything)  4) run.
// Uses the existing APIs: POST /api/scans (black box) and POST /api/code (white box).
const WZ_EXPLAIN = {
  ui: "Looks and accessibility: alt text, contrast, layout on mobile, page speed, SEO and security headers.",
  functional: "Does it work: links, forms (empty, wrong and right input), buttons, JavaScript errors and the 404 page.",
  both: "Everything: how it looks and whether it works.",
};

let WZ_CASES = null;
function startView(pref) {
  WZ_CASES = null;   // reload saved cases each time: their results change
  gnav("start");
  const canW = canWhite();   // everyone tests websites; testing code is for developers and admins
  const kind = !canW ? "black" : pref === "black" ? "black" : pref === "white" ? "white" : USER.role === "dev" ? "white" : "black";
  const depth = META.presets || {};
  $("#main").innerHTML = `<form class="newscan wz" id="wz" novalidate>
    <h1>Start testing</h1>
    <p class="lead">Answer three questions and Validex does the rest.</p>

    <section class="wzstep"><h2><span class="wzn">1</span>What do you want to test?</h2>
      <div class="wzpick" role="radiogroup" aria-label="Kind of testing">
        <label><input type="radio" name="kind" value="black" ${kind === "black" ? "checked" : ""}>
          <b>Black box</b><span>Test a website from the outside, the way a user would. No code needed.</span>
          </label>
        <label class="${canW ? "" : "off"}"><input type="radio" name="kind" value="white" ${kind === "white" ? "checked" : ""} ${canW ? "" : "disabled"}>
          <b>White box</b><span>Test the code itself: functions, routes, coverage and code problems.</span>
          ${canW ? "" : `<small>Testing code needs the source code, so it is for developers and admins.</small>`}</label>
      </div></section>

    <section class="wzstep" data-for="black"><h2><span class="wzn">2</span>Which website, and what kind of test?</h2>
      <div class="urlbox"><label for="wurl" class="sr">Website address</label>
        <input id="wurl" type="url" placeholder="https://your-website.com" autocomplete="url"></div>
      <button type="button" class="link" id="wdemo" style="margin-top:8px">Use the practice site</button>
      <div class="seg wzseg" role="radiogroup" aria-label="Kind of black-box test" style="margin-top:14px">
        <label><input type="radio" name="mode" value="ui">UI</label>
        <label><input type="radio" name="mode" value="functional">Functional</label>
        <label><input type="radio" name="mode" value="both" checked>Both</label></div>
      <div class="what" id="wwhat"></div></section>

    <section class="wzstep" data-for="white" hidden><h2><span class="wzn">2</span>Where is the code?</h2>
      <div class="seg wzseg" role="radiogroup" aria-label="Where the code is">
        <label><input type="radio" name="src" value="path" checked>Folder on this computer</label>
        <label><input type="radio" name="src" value="file">Upload a file</label>
        <label><input type="radio" name="src" value="demo">Practice code</label></div>
      <div data-src="path"><label class="lbl" for="wpath">Path</label><input id="wpath" class="mono" placeholder="C:\\Users\\you\\projects\\my_app"></div>
      <div data-src="file" hidden><label class="lbl" for="wfile">A .zip of the project, or one .py / .js / .html file</label><input type="file" id="wfile" accept=".zip,.py,.js,.html,.htm,.ts"></div>
      <div data-src="demo" hidden><div class="wzpractice" role="radiogroup" aria-label="Practice code set">
          <label><input type="radio" name="practice" value="shop" checked><b>Corner Shop</b><span>Plain Python functions with deliberate bugs: boundary values, branches, loops, code review. Best for learning white box.</span>
            <a href="/api/practice/shop.zip">Download it (includes the answer key)</a></label>
          <label><input type="radio" name="practice" value="library"><b>Greenfield Library</b><span>A small web app, also served at /demo, so you can test the same app both ways: functions, routes and API tests.</span>
            <a href="/api/practice/library.zip">Download it</a></label></div></div>
    </section>

    <section class="wzstep"><h2><span class="wzn">3</span>Anything specific to test?</h2>
      <div class="seg wzseg" role="radiogroup" aria-label="Test everything or something specific">
        <label><input type="radio" name="spec" value="no" checked>No, test everything</label>
        <label><input type="radio" name="spec" value="yes">Yes, something specific</label></div>
      <div id="wspec" hidden>
        <div data-for="black"><label class="lbl" for="wreq">What should be checked? One thing per line.</label>
          <textarea id="wreq" rows="5" spellcheck="false" placeholder='All images must have alt text
Pages must load in under 2 seconds
The contact form must reject an empty submission
On /search, type "karachi" into "Book title", press Enter, then see "Karachi"'></textarea>
          <div id="wprev" class="reqprev" aria-live="polite"></div></div>
        <div data-for="white" hidden><label class="lbl" for="wtarget">A function, route or file name</label>
          <input id="wtarget" class="mono" placeholder="e.g. add_book, /search or app.py"></div>
        <div class="wzcases"><div class="lbl">…and/or run saved test cases <a href="#/tests" style="font-weight:600">manage test cases</a></div>
          <div id="wcases" class="wzcl"><p class="muted">Loading…</p></div>
          <p class="muted" data-for="black" style="font-size:.8rem;margin:6px 0 0">Cases without their own address run against the website above.</p>
          <p class="muted" data-for="white" hidden style="font-size:.8rem;margin:6px 0 0">Saved cases run against the code they were written for, so you don't need step 2 for them.</p></div>
      </div></section>

    <details class="adv" data-for="black"><summary>More options</summary><div class="in">
      <div class="full"><h4 style="margin:0 0 8px">How many pages</h4><div class="seg" role="radiogroup" aria-label="Scan depth">
        ${Object.entries(depth).map(([k, v]) => `<label><input type="radio" name="depth" value="${k}" ${k === "standard" ? "checked" : ""}>${k[0].toUpperCase() + k.slice(1)}<small>up to ${v.pages} pages</small></label>`).join("")}</div></div>
      <p class="full muted" style="font-size:.84rem;margin:4px 0 0">Need to log in first, limit which paths are scanned, tick checks from a list or import a requirements file?
        <a href="#/new">Use the full scan form</a>.</p></div></details>

    <button class="btn primary wzgo" id="wgo">Start testing</button>
    <div class="err" id="werr" role="alert"></div></form>`;

  const val = n => (document.querySelector(`input[name=${n}]:checked`) || {}).value;
  const sync = () => {
    const k = val("kind"), spec = val("spec") === "yes";
    document.querySelectorAll("#wz [data-for]").forEach(el => el.hidden = el.dataset.for !== k);
    $("#wspec").hidden = !spec;
    document.querySelectorAll("#wz [data-src]").forEach(el => el.hidden = el.dataset.src !== val("src"));
    $("#wwhat").textContent = WZ_EXPLAIN[val("mode")];
    if (spec && $("#wcases").dataset.kind !== k) wzCases(k);
    $("#werr").textContent = "";
  };
  document.querySelectorAll("#wz input[type=radio]").forEach(r => r.onchange = sync);
  sync();
  $("#wdemo").onclick = () => { $("#wurl").value = location.origin + "/demo/"; };
  let t = null;
  $("#wreq").oninput = () => { clearTimeout(t); t = setTimeout(wzPreview, 500); };
  $("#wz").onsubmit = e => { e.preventDefault(); (val("kind") === "black" ? wzBlack : wzWhite)(val); };
  (kind === "black" ? $("#wurl") : $("#wpath")).focus();
}

async function wzPreview() {
  const text = $("#wreq").value.trim();
  if (!text) { $("#wprev").innerHTML = ""; return []; }
  const d = await api("/api/requirements/preview", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({text})});
  const bad = d.requirements.filter(r => r.kind === "unknown");
  $("#wprev").innerHTML = bad.length ? `<p class="muted" style="font-size:.82rem;margin:8px 0 0">Not understood, so these won't be tested: ${bad.map(r => `<b>${esc(r.text)}</b>`).join(", ")}.
    Name a check (links, images, forms, load time…) or describe steps with quoted text.</p>` : "";
  return d.requirements;
}

// Saved test cases that fit the chosen kind: black box -> website steps; white box -> function and pytest cases.
async function wzCases(kind) {
  const box = $("#wcases"); box.dataset.kind = kind;
  try { WZ_CASES = WZ_CASES || await api("/api/testcases"); } catch (e) { box.innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  if (wzGone() || box.dataset.kind !== kind) return;
  const mine = WZ_CASES.filter(c => kind === "black" ? c.type === "blackbox" : c.type !== "blackbox");
  box.innerHTML = mine.length ? mine.slice(0, 60).map(c => `<label><input type="checkbox" value="${c.id}"><b class="mono">${esc(c.code)}</b><span>${esc(c.title)}</span>${tcPill(c.status)}</label>`).join("")
    : `<p class="muted" style="margin:0">No saved ${kind === "black" ? "black-box" : "white-box"} test cases yet. <a href="#/tests">Write one</a>.</p>`;
}
const wzPicked = () => [...document.querySelectorAll("#wcases input:checked")].map(i => +i.value);

async function wzRunCases(ids, base) {
  wzBusy(true, `Running ${ids.length} test case${ids.length === 1 ? "" : "s"}…`);
  return jpost("/api/testcases/run", base ? {ids, base_url: base} : {ids});
}

// Results of saved test cases, shown in place of the wizard.
function wzResults(runs, links = "") {
  const n = s => runs.filter(r => r.status === s).length, title = id => ((WZ_CASES || []).find(c => c.id === id) || {}).title || "";
  $("#main").innerHTML = `<div class="newscan"><h1>Test case results</h1>
    <p class="lead">${runs.length} run · <b style="color:var(--pass)">${n("pass")} passed</b> · <b style="color:var(--fail)">${n("fail")} failed</b>${n("error") ? ` · <b style="color:var(--warn)">${n("error")} errors</b>` : ""}</p>
    <div class="card"><ul class="toplist">${runs.map(r => `<li style="cursor:pointer" onclick="location.hash='#/test/${r.id}'">${tcPill(r.status)}<b class="mono">${esc(r.code)}</b>
      <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(title(r.id))}</span><span class="muted" style="font-size:.8rem">details →</span></li>`).join("")}</ul></div>
    <div class="actions" style="margin-top:16px;display:flex;gap:8px;flex-wrap:wrap">${links}<a class="btn" href="/api/testcase-report.pdf">Test case report (PDF)</a><a class="btn primary" href="#/start">Test something else</a></div></div>`;
}

// The user may leave the wizard while a request is still running, so updates after an await check the form is still there.
const wzGone = () => !$("#wz");
function wzBusy(on, text) { const b = $("#wgo"); if (b) { b.disabled = on; b.textContent = on ? text || "Starting…" : "Start testing"; } }
function wzFail(html) { wzBusy(false); const e = $("#werr"); if (e) e.innerHTML = html; }

async function wzBlack(val) {
  const url = $("#wurl").value.trim();
  const body = {url, mode: val("mode"), depth: val("depth") || "standard"}, spec = val("spec") === "yes", picked = spec ? wzPicked() : [];
  // An address is needed unless only saved cases run and each has its own address.
  const ownAddress = id => ((WZ_CASES || []).find(c => c.id === id) || {}).base_url;
  const onlyCases = picked.length && !$("#wreq").value.trim();
  if (!url && !(onlyCases && picked.every(ownAddress))) {
    $("#werr").textContent = onlyCases ? "Enter the website address: some of the picked test cases don't have their own." : "Enter the website address, or use the practice site.";
    $("#wurl").focus(); return;
  }
  wzBusy(true);
  try {
    let scan = null, runs = null;
    if (spec) {
      const reqs = (await wzPreview()).filter(r => r.kind !== "unknown");
      if (!reqs.length && !picked.length) return wzFail("Write at least one thing Validex understands, pick a saved test case, or choose \"No, test everything\".");
      if (reqs.length) body.requirements = reqs;
    }
    if (!spec || body.requirements) scan = await jpost("/api/scans", body);
    if (wzGone()) return;
    if (picked.length) runs = await wzRunCases(picked, url);
    if (wzGone()) return;
    if (!runs) { location.hash = `#/scan/${scan.id}`; return; }
    wzResults(runs, scan ? `<a class="btn" href="#/scan/${scan.id}">See the website scan</a>` : "");
  } catch (e) { wzFail(esc(e.message)); }
}

async function wzWhite(val) {
  const spec = val("spec") === "yes", target = spec ? $("#wtarget").value.trim() : "", picked = spec ? wzPicked() : [];
  if (spec && !target && !picked.length) { $("#werr").textContent = "Name a function, route or file, pick a saved test case, or choose \"No, test everything\"."; return; }
  if (picked.length && !target) {   // saved cases know their own code: no upload needed
    try { const runs = await wzRunCases(picked); if (!wzGone()) wzResults(runs); } catch (e) { wzFail(esc(e.message)); }
    return;
  }
  const fd = new FormData(), src = val("src");
  if (src === "demo") fd.append("demo", val("practice") || "shop");
  else if (src === "path") { const p = $("#wpath").value.trim(); if (!p) { $("#werr").textContent = "Enter the folder or file path."; return; } fd.append("path", p); }
  else { const f = $("#wfile").files[0]; if (!f) { $("#werr").textContent = "Choose a file first."; return; } fd.append("file", f); }
  let runs = null;
  if (picked.length) { try { runs = await wzRunCases(picked); } catch (e) { return wzFail(esc(e.message)); } if (wzGone()) return; }
  wzBusy(true, "Analysing the code…");
  let c, full;
  try { c = await api("/api/code", {method: "POST", body: fd}); } catch (e) { return wzFail(esc(e.message)); }
  if (wzGone()) return;
  if (!target) { location.hash = `#/code/${c.id}`; return; }
  // Something specific: jump straight to it.
  try { full = await api("/api/code/" + c.id); } catch (e) { return wzFail(esc(e.message)); }
  if (wzGone()) return;
  const a = full.analysis || {}, q = target.toLowerCase();
  const fn = (a.functions || []).find(f => f.name.toLowerCase() === q || f.name.toLowerCase().endsWith("." + q))
          || (a.functions || []).find(f => f.name.toLowerCase().includes(q));
  const file = (a.files || []).find(f => f.path.toLowerCase().endsWith(q.replace(/\\/g, "/")));
  const where = fn ? `#/code/${c.id}/fn/${encodeURIComponent(fn.id)}`
    : (a.routes || []).some(r => (r.path || "").toLowerCase() === q || (r.path || "").toLowerCase().startsWith(q)) ? `#/code/${c.id}/routes`
    : file ? `#/code/${c.id}/files` : null;
  if (runs) return wzResults(runs, where ? `<a class="btn" href="${where}">Open ${esc(target)}</a>` : `<a class="btn" href="#/code/${c.id}">See the code (nothing called ${esc(target)} was found)</a>`);
  if (!where) return wzFail(`The code was analysed, but nothing called <b>${esc(target)}</b> was found. <a href="#/code/${c.id}">See everything that was found</a>.`);
  location.hash = where;
  if (file && !fn) setTimeout(() => showFile(c.id, file.path), 300);
}

// Clicking "Start testing" while already on the wizard starts it fresh.
document.getElementById("newscan").addEventListener("click", () => { if (location.hash.startsWith("#/start")) { location.hash = "#/start"; startView(); } });
