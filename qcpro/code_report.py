"""Code (white-box) report for one code project.

1 Summary · 2 Scope · 3 Problems found · 4 Complexity · 5 Tests (test cases, coverage, API tests) · 6 Recommendations · 7 Appendix
"""
import json
from collections import defaultdict

from . import db, report_kit as K, testcases, whitebox
from .report_kit import e, sev, SEVERITIES

TC = {"pass": ("Passed", "#2A8F5C"), "fail": ("Failed", "#C2453A"), "error": ("Error", "#C27C2C"), "not_run": ("Not run", "#6B7C82")}
API = {"pass": ("Passed", "#2A8F5C"), "warn": ("Warning", "#C27C2C"), "fail": ("Failed", "#C2453A"), "error": ("Error", "#C2453A"), "skip": ("Skipped", "#6B7C82")}


def _coverage(case_rows):
    """Latest statement and branch coverage per function, from the white-box test case runs."""
    cov = {}
    for r in case_rows:
        if r["type"] != "whitebox" or r["status"] == "not_run":
            continue
        run = db.q("SELECT detail, created FROM test_runs WHERE case_id=? ORDER BY id DESC LIMIT 1", (r["id"],), one=True)
        c = run and (json.loads(run["detail"] or "{}") or {}).get("coverage")
        if c and (r["function"] not in cov or run["created"] > cov[r["function"]][1]):
            cov[r["function"]] = (c, run["created"])
    return {f: c for f, (c, _) in cov.items()}


def build(cid):
    cb = whitebox.get(cid)
    if not cb:
        raise ValueError("Code project not found")
    a = cb["analysis"] or {}
    sm, issues, fns, routes, files = a.get("summary", {}), a.get("issues", []), a.get("functions", []), a.get("routes", []), a.get("files", [])
    by_sev = {s: sum(1 for i in issues if i["severity"] == s) for s in SEVERITIES}
    cases = testcases.listing(codebase=cid)
    cov = _coverage(cases)
    complex_fns = sorted(fns, key=lambda f: -f.get("complexity", 0))
    risky = [f for f in fns if f.get("complexity", 0) > 10]
    tc_counts = {k: sum(1 for c in cases if c["status"] == k) for k in TC}
    api = cb.get("api") or {}

    # 1 Summary
    if by_sev["critical"]:
        v = ("Not ready", f"{by_sev['critical']} critical problem{'s' if by_sev['critical'] != 1 else ''} in the code must be fixed first.", "#C2453A")
    elif by_sev["serious"] or risky:
        v = ("Needs work", f"No critical problems, but {by_sev['serious']} serious problem{'s' if by_sev['serious'] != 1 else ''}"
             + (f" and {len(risky)} very complex function{'s' if len(risky) != 1 else ''}" if risky else "") + ".", "#C27C2C")
    else:
        v = ("In good shape", "No critical or serious problems were found in the code.", "#2A8F5C")
    summary = K.verdict(*v) + K.kpis([(len(issues), "problems"), (by_sev["critical"], "critical"), (by_sev["serious"], "serious"),
                                      (sm.get("functions", 0), "functions"), (sm.get("avg_complexity") or "–", "average complexity"),
                                      (f"{round(100 * tc_counts['pass'] / max(1, len(cases) - tc_counts['not_run']))}%" if len(cases) > tc_counts["not_run"] else "–", "test case pass rate")])

    # 2 Scope
    scope = K.table(["Item", "Value"], [
        ["Project", f"<b>{e(cb['name'])}</b>"], ["Source", f"<code>{e(cb['filename'] or '')}</code> ({'linked folder' if cb['linked'] else 'uploaded copy'})"],
        ["Added by", e(cb.get("uploader") or "–")], ["Analysed", e((cb.get("analysed") or cb["created"] or "")[:16])],
        ["Size", e(f"{sm.get('files', 0)} files, {sm.get('lines', 0)} lines")], ["Found", e(f"{len(fns)} functions, {len(routes)} web routes")],
        ["Method", "White box: the source code is read and checked for known problem patterns; Python functions can be run with test inputs to measure coverage."]])

    # 3 Problems, grouped by type, worst first
    groups = defaultdict(list)
    for i in issues:
        groups[(i["severity"], i["title"])].append(i)
    rank = {s: n for n, s in enumerate(SEVERITIES)}
    probs = K.table(["Severity", "Problems"], [[sev(s), str(by_sev[s])] for s in SEVERITIES])
    for (s, title), items in sorted(groups.items(), key=lambda kv: (rank[kv[0][0]], -len(kv[1]))):
        probs += (f"<h3>{sev(s)} {e(title)} <span class='muted small'>({len(items)}×)</span></h3><div class=fix><b>How to fix:</b> {e(items[0].get('fix', ''))}</div>"
                  + K.table(["Where", "Detail"], [[f"<code>{e(i['file'])}:{i['line']}</code>", e(i.get("detail", ""))] for i in items[:25]]))
    if not issues:
        probs = "<p>No problems found in the code.</p>"

    # 4 Complexity
    cx = ("<p>Cyclomatic complexity counts the independent paths through a function: it is also the smallest number of test cases that covers every path. "
          "Above 10 is hard to test and change safely.</p>"
          + K.table(["Function", "File", "Complexity", "Branches", "Parameters"], [
              [f"<code>{e(f['name'])}</code>", f"<code>{e(f['file'])}:{f['line']}</code>", f"<b style='color:{'#C2453A' if f['complexity'] > 10 else '#C27C2C' if f['complexity'] > 5 else '#1D2F36'}'>{f['complexity']}</b>",
               str(f.get("branches", 0)), e(", ".join(p["name"] for p in f.get("params", [])))] for f in complex_fns[:15]], "No Python functions found."))

    # 5 Tests
    tests = K.table(["Result", "Test cases"], [[f"<span class=pill style='background:{TC[k][1]}'>{TC[k][0]}</span>", str(n)] for k, n in tc_counts.items()],
                    "No test cases are linked to this code yet.") if cases else "<p class=empty>No test cases are linked to this code yet. Open a function in Validex and save test cases from it.</p>"
    if cases:
        tests += "<h3>Test cases</h3>" + K.table(["ID", "Title", "Type", "Function", "Expected", "Actual (last run)", "Result"], [
            [f"<b>{e(c['code'])}</b>", e(c["title"]), e(c["type"]), f"<code>{e((c['function'] or '').replace(':', '.'))}</code>", e(c["expected"] or ""),
             e((c["last_actual"] or "")[:120]), f"<span class=pill style='background:{TC[c['status']][1]}'>{TC[c['status']][0]}</span>"] for c in cases])
    if cov:
        tests += "<h3>Coverage (latest run per function)</h3>" + K.table(["Function", "Statements", "Statement coverage", "Branches", "Branch coverage", "Lines never run"], [
            [f"<code>{e(f.replace(':', '.'))}</code>", f"{c['covered']}/{c['statements']}", f"{K.bar(c['statement_pct'])} <b>{c['statement_pct']}%</b>",
             f"{c['branches_taken']}/{c['branches']}", f"{K.bar(c['branch_pct'])} <b>{c['branch_pct']}%</b>", e(", ".join(map(str, c["missed"])) or "–")] for f, c in sorted(cov.items())])
    if api.get("results"):
        s = api["summary"]
        tests += (f"<h3>API tests on the running app</h3><p class=muted>Run against {e(api['base_url'])} on {e(api['ran'][:16])}: "
                  + ", ".join(f"{s[k]} {API[k][0].lower()}" for k in API if s.get(k)) + ".</p>"
                  + K.table(["Route", "Check", "Expected", "Got", "Result"], [
                      [f"<code>{e(r['route'])}</code>", e(r["check"]), e(r.get("expect") or ""), e(str(r.get("status") or "–")),
                       f"<span class=pill style='background:{API[r['result']][1]}'>{API[r['result']][0]}</span>"] for r in api["results"][:60]]))

    # 6 Recommendations
    recs = [f"Fix <b>{e(t)}</b> ({sev(s)}, {len(items)}×) first: {e(items[0].get('fix', ''))}"
            for (s, t), items in sorted(groups.items(), key=lambda kv: (rank[kv[0][0]], -len(kv[1]))) if s in ("critical", "serious")][:5]
    names = lambda fs: ", ".join("<code>" + e(f["name"]) + "</code>" for f in fs)
    if risky:
        recs.append(f"Split or simplify {names(risky[:5])}: complexity above 10 makes {'them' if len(risky) != 1 else 'it'} hard to test.")
    untested = [f for f in fns if f.get("testable") and f["id"] not in cov][:5]
    if untested:
        recs.append(f"Add test cases for functions that have none yet, such as {names(untested)}.")
    weak = [f for f, c in cov.items() if c["branch_pct"] < 100]
    if weak:
        recs.append(f"Add inputs that reach the untaken branches in {len(weak)} function{'s' if len(weak) != 1 else ''} (see coverage above).")
    if routes and not api.get("results"):
        recs.append(f"Run the API tests on the {len(routes)} route{'s' if len(routes) != 1 else ''} while the app is running.")
    if tc_counts["fail"] or tc_counts["error"]:
        recs.append("Report each failing test case as a bug so a developer picks it up.")
    if not recs:
        recs.append("Keep the test cases up to date and re-run them after every change.")
    rec_html = "<ol class=recs>" + "".join(f"<li>{r}</li>" for r in recs) + "</ol>"

    # 7 Appendix
    appendix = ("<h3>Severity levels</h3>" + K.severity_key()
                + "<h3>Files analysed</h3>" + K.table(["File", "Language", "Lines", "Functions"], [
                    [f"<code>{e(f['path'])}</code>", e(f.get("lang", "")), str(f["lines"]), str(f.get("functions", 0))] for f in files])
                + ("<h3>Web routes found</h3>" + K.table(["Method", "Path", "Handler"], [
                    [e(r["method"]), f"<code>{e(r['path'])}</code>", f"<code>{e(r['function'])}()</code> <span class='muted small'>{e(r['file'])}:{r['line']}</span>"] for r in routes]) if routes else ""))

    return K.page(f"Code report: {cb['name']}", "White-box testing of the source code",
                  [("Project", cb["name"]), ("Files", sm.get("files", 0)), ("Problems", len(issues))],
                  [("Summary", summary), ("Scope", scope), ("Problems found", probs), ("Complexity", cx),
                   ("Tests", tests), ("Recommendations", rec_html), ("Appendix", appendix)])


def pdf(cid, out_path):
    return K.pdf(build(cid), out_path)
