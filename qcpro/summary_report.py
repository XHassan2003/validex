"""Summary report: the whole picture in one document, built from the same numbers as the Dashboard.
For all websites, or for one website (its scans, its test cases and its bugs only).

1 Summary · 2 Scope · 3 Websites (black box) · 4 Code (white box) · 5 Test cases · 6 Bugs · 7 Recommendations · 8 Appendix
"""
from . import dashboard, report_kit as K
from .report_kit import e, sev, SEVERITIES

MODE = {"ui": "UI", "functional": "Functional", "both": "UI + Functional"}
TC = {"pass": ("Passed", "#2A8F5C"), "fail": ("Failed", "#C2453A"), "error": ("Error", "#C27C2C"), "not_run": ("Not run", "#6B7C82")}
BUG = {"new": "New", "assigned": "Assigned", "in_progress": "In progress", "fixed": "Fixed, awaiting re-test", "reopened": "Reopened", "closed": "Closed"}


def overall_verdict(d):
    t, tc = d["totals"], d["testcases"]
    crit, serious = t["severity"]["critical"], t["severity"]["serious"]
    if not (t["scans"] or t["code_projects"] or tc["total"]):
        return "Nothing tested yet", "Run a website or code test to fill in this report.", "#6B7C82"
    if crit:
        return "Not ready", f"{crit} critical problem{'s' if crit != 1 else ''} must be fixed first.", "#C2453A"
    if serious or (t["avg_score"] or 100) < 75 or (tc["pass_rate"] if tc["pass_rate"] is not None else 100) < 80:
        return "Needs work", f"No critical problems, but {serious} serious problem{'s' if serious != 1 else ''} and other fixes remain.", "#C27C2C"
    return "In good shape", "No critical or serious problems were found.", "#2A8F5C"


def recommendations(d):
    t, tc, b = d["totals"], d["testcases"], d["bugs"]
    recs = []
    worst = [p for p in d["code_problems"] if p["severity"] in ("critical", "serious")][:3]
    for p in worst:
        recs.append(f"Fix the code problem <b>{e(p['title'])}</b> ({sev(p['severity'])}, found {p['count']}×). The code report says where and how.")
    for p in [p for p in d["web_problems"] if p["severity"] in ("critical", "serious")][:3]:
        recs.append(f"Fix <b>{e(p['title'])}</b> ({sev(p['severity'])}) on {p['pages']} page{'s' if p['pages'] != 1 else ''} across {p['sites']} website{'s' if p['sites'] != 1 else ''}.")
    if b["by_status"].get("fixed"):
        recs.append(f"Re-test the {b['by_status']['fixed']} bug{'s' if b['by_status']['fixed'] != 1 else ''} marked fixed, then close or reopen {'them' if b['by_status']['fixed'] != 1 else 'it'}.")
    if tc["by_status"]["fail"] or tc["by_status"]["error"]:
        recs.append(f"Look at the {tc['by_status']['fail'] + tc['by_status']['error']} failing test case{'s' if tc['by_status']['fail'] + tc['by_status']['error'] != 1 else ''} and report each real failure as a bug.")
    if tc["by_status"]["not_run"]:
        recs.append(f"Run the {tc['by_status']['not_run']} test case{'s' if tc['by_status']['not_run'] != 1 else ''} that {'have' if tc['by_status']['not_run'] != 1 else 'has'} never been run.")
    focused = [w for w in d["websites"] if w["focused"]]
    if focused:
        recs.append(f"{len(focused)} website{'s were' if len(focused) != 1 else ' was'} last tested for specific requirements only. Run a full test to score {'them' if len(focused) != 1 else 'it'} on everything.")
    if not t["code_projects"] and not d["site"]:
        recs.append("No code has been tested. Run a white-box test to find problems a website test can't see.")
    if not t["websites"]:
        recs.append("No website has been tested. Run a black-box test to check what users actually see.")
    if not recs:
        recs.append("Keep testing after every change. Use <b>Scan again</b> and compare results to catch anything that breaks.")
    return "<ol class=recs>" + "".join(f"<li>{r}</li>" for r in recs) + "</ol>"


def build(site=None, default_base=""):
    d = dashboard.data(site, default_base)
    site = d["site"]
    t, tc, b = d["totals"], d["testcases"], d["bugs"]
    title, text, color = overall_verdict(d)

    summary = K.verdict(title, text, color) + K.kpis([
        (t["avg_score"] if t["avg_score"] is not None else "–", "average website score"),
        (t["code_issues"], "code problems"),
        (f"{tc['pass_rate']}%" if tc["pass_rate"] is not None else "–", "test case pass rate"),
        (t["severity"]["critical"], "critical problems"),
        (b["open"], "open bugs"),
        (t["scans"] + t["case_runs"], "tests run"),
    ]) + K.table(["Severity", "Websites", "Code", "Total"], [
        [sev(s), str(sum(w["severity"][s] for w in d["websites"])), str(sum(c["severity"][s] for c in d["code"])), f"<b>{t['severity'][s]}</b>"] for s in SEVERITIES])

    intro = (f"<p>This report covers one website, <b>{e(site)}</b>: its scans, the black-box test cases that run against it and the bugs found on it. "
             f"Other websites and code projects are left out.</p>") if site else \
        "<p>This report covers the latest test of each website and each code project, every saved test case and every bug in Validex.</p>"
    scope = (intro
             + K.table(["What", "Count", "Notes"], [
                 ["Websites (black box)", str(t["websites"]), e(f"{t['scans']} scans in total")],
                 ["Code projects (white box)", str(t["code_projects"]), e(f"{sum(c['functions'] for c in d['code'])} functions, {sum(c['lines'] for c in d['code'])} lines")],
                 ["Test cases", str(tc["total"]), e(f"{t['case_runs']} runs in total")],
                 ["Bugs", str(b["total"]), e(f"{b['open']} open")]]))

    web = K.table(["Website", "Test", "Score", "Change", "Tests passed", "Critical", "Serious", "Moderate", "Minor", "Last tested"], [
        [f"<b>{e(w['site'])}</b><div class='small muted'>{e(w['url'])}</div>", e(MODE.get(w["mode"], w["mode"]) + (" · focused" if w["focused"] else "")),
         f"<b>{w['overall']}</b> {e(w['grade'] or '')}", ("±0" if w["previous"] == w["overall"] else f"{w['overall'] - w['previous']:+d}") if w["previous"] is not None else "first",
         f"{w['passed']}/{w['tests']}", *[str(w["severity"][s]) for s in SEVERITIES], e(w["started"][:16])] for w in d["websites"]],
        "No website has been tested yet.")
    if d["web_problems"]:
        web += "<h3>Most common website problems</h3>" + K.table(["Severity", "Problem", "Category", "Websites", "Pages"], [
            [sev(p["severity"]), e(p["title"]), e(p["category"]), str(p["sites"]), str(p["pages"])] for p in d["web_problems"]])

    code = K.table(["Project", "Files", "Lines", "Functions", "Routes", "Avg / max complexity", "Critical", "Serious", "Moderate", "Minor", "Last tested"], [
        [f"<b>{e(c['name'])}</b>", str(c["files"]), str(c["lines"]), str(c["functions"]), str(c["routes"]), f"{c['avg_complexity'] or '–'} / {c['max_complexity'] or '–'}",
         *[str(c["severity"][s]) for s in SEVERITIES], e(c["created"][:16])] for c in d["code"]],
        "Code projects aren't tied to a website, so they are in the all-websites report." if site else "No code has been tested yet.")
    if d["code_problems"]:
        code += "<h3>Most common code problems</h3>" + K.table(["Severity", "Problem", "Found"], [
            [sev(p["severity"]), e(p["title"]), f"{p['count']}×"] for p in d["code_problems"]])

    total = tc["total"] or 1
    cases = K.table(["Result", "Cases", "Share"], [[f"<span class=pill style='background:{TC[k][1]}'>{TC[k][0]}</span>", str(n), K.bar(100 * n / total, TC[k][1])]
                                                  for k, n in tc["by_status"].items()], "No test cases yet.") if tc["total"] else "<p class=empty>No test cases yet.</p>"
    if tc["total"]:
        cases += "<h3>By type</h3>" + K.table(["Type", "Passed", "Failed", "Error", "Not run"], [
            [e({"blackbox": "Black box (website steps)", "whitebox": "White box (function)", "code": "Code (pytest)"}[k]), *[str(v[s]) for s in ("pass", "fail", "error", "not_run")]]
            for k, v in tc["by_type"].items() if sum(v.values())])

    bugs = K.table(["Status", "Bugs"], [[e(BUG[k]), str(v)] for k, v in b["by_status"].items()], "No bugs yet.") if b["total"] else "<p class=empty>No bugs reported yet.</p>"
    if b["total"]:
        bugs += "<h3>Open bugs by severity</h3>" + K.table(["Severity", "Open"], [[sev(s), str(b["by_severity"][s])] for s in SEVERITIES])
        bugs += f"<p class=muted>Average time to fix: {b['avg_fix_hours'] if b['avg_fix_hours'] is not None else '–'} h · reopen rate: {b['reopen_rate'] if b['reopen_rate'] is not None else '–'}% · closed this week: {b['closed_week']}</p>"

    appendix = ("<h3>Severity levels</h3>" + K.severity_key()
                + "<h3>How the numbers are worked out</h3><ul>"
                  "<li><b>Website score</b> (0 to 100): the average of the category scores (accessibility, performance, SEO, mobile, security, functionality) for the latest scan. Grade A is 90 or more.</li>"
                  "<li><b>Focused</b> tests only checked specific requirements, so their score covers those checks only.</li>"
                  "<li><b>Code problems</b> come from reading the source code (white box), without running it.</li>"
                  "<li><b>Test case pass rate</b> is passed cases divided by cases that have been run.</li></ul>"
                  "<h3>More detail</h3><p>Each website scan, code project, the test cases and the bugs have their own report on the Reports page in Validex.</p>")

    if site:
        w = d["websites"][0]
        hist = [p for s in d["trend"] for p in s["points"]]
        web += ("<h3>Score over time</h3>" + K.table(["Scan", "Score"], [[e(p["started"][:16]), f"{K.bar(p['overall'])} <b>{p['overall']}</b>"] for p in hist[-12:]])
                + "<h3>Category scores (latest scan)</h3>" + K.table(["Category", "Score"], [[e(k), f"{K.bar(v)} <b>{v}</b>"] for k, v in w["categories"].items()]))
    meta = [("Website", site), ("Scans", t["scans"]), ("Test cases", tc["total"])] if site else            [("Websites", t["websites"]), ("Code projects", t["code_projects"]), ("Test cases", tc["total"])]
    return K.page(f"Summary report: {site}" if site else "Summary report",
                  "One website: its scans, test cases and bugs" if site else "Every website, code project, test case and bug in one place", meta,
                  [("Summary", summary), ("Scope", scope), ("Website (black box)" if site else "Websites (black box)", web), ("Code (white box)", code),
                   ("Test cases", cases), ("Bugs", bugs), ("Recommendations", recommendations(d)), ("Appendix", appendix)])


def pdf(out_path, site=None, default_base=""):
    return K.pdf(build(site, default_base), out_path)
