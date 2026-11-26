"""Quality dashboard: one summary of every kind of testing in Validex.

Used by the Dashboard page (/api/dashboard) and by the summary report, so both always show the same numbers.
Websites and code projects are counted once each, using their latest run.
"""
from collections import Counter, defaultdict

from . import bugs, db, testcases, views, whitebox

SEVERITIES = ("critical", "serious", "moderate", "minor")


def _websites():
    """Latest finished scan per host, with the change since the scan before it."""
    rows = [s for s in views.scans(500) if s["status"] != "running" and s["scores"]]
    focused = {r["id"] for r in db.q("""SELECT id FROM scans WHERE settings LIKE '%"requirements"%'""")}
    by_host = defaultdict(list)
    for s in rows:                                   # newest first
        by_host[s["host"]].append(s)
    out = []
    for host, scans in by_host.items():
        s, prev = scans[0], (scans[1] if len(scans) > 1 else None)
        sm = s["summary"] or {}
        out.append({"id": s["id"], "host": host, "url": s["url"], "mode": s["mode"], "started": s["started"],
                    "overall": s["scores"].get("overall"), "grade": s["scores"].get("grade"),
                    "previous": prev and prev["scores"].get("overall"), "scans": len(scans),
                    "pages": sm.get("pages", 0), "tests": sm.get("tests", 0), "passed": sm.get("passed", 0), "failed": sm.get("failed", 0),
                    "issues": sm.get("issues", 0), "severity": {k: (sm.get("severity") or {}).get(k, 0) for k in SEVERITIES},
                    "top_issues": sm.get("top_issues", [])[:10], "focused": s["id"] in focused})
    return sorted(out, key=lambda w: w["started"], reverse=True)


def _code():
    """Latest upload of each code project, with its problems by severity."""
    seen, out = set(), []
    for c in whitebox.listing():                     # newest first
        if c["name"] in seen:
            continue
        seen.add(c["name"])
        a = (whitebox.get(c["id"]) or {}).get("analysis", {})
        sm, iss = a.get("summary", {}), a.get("issues", [])
        out.append({"id": c["id"], "name": c["name"], "created": c["created"] or "", "files": sm.get("files", 0), "lines": sm.get("lines", 0),
                    "functions": sm.get("functions", 0), "routes": len(a.get("routes", [])),
                    "avg_complexity": sm.get("avg_complexity"), "max_complexity": sm.get("max_complexity"),
                    "issues": len(iss), "severity": {k: sum(1 for i in iss if i["severity"] == k) for k in SEVERITIES},
                    "problems": Counter((i["title"], i["severity"]) for i in iss)})
    return out


def data():
    sites, code = _websites(), _code()
    tc, bg = testcases.stats(), bugs.stats()
    scans_all = [s for s in views.scans(500) if s["status"] != "running" and s["scores"]]

    # The most common problems: website issues across the latest scans, code issues across the latest uploads.
    web_top = defaultdict(lambda: {"sites": 0, "pages": 0})
    for w in sites:
        for t in w["top_issues"]:
            k = (t["title"], t["severity"], t["category"])
            web_top[k]["sites"] += 1
            web_top[k]["pages"] += t.get("pages", 0)
    code_top = Counter()
    for c in code:
        code_top.update(c.pop("problems"))
    rank = {s: i for i, s in enumerate(SEVERITIES)}

    runs = db.q("SELECT COUNT(*) n FROM test_runs", one=True)["n"]
    total_sev = {k: sum(w["severity"][k] for w in sites) + sum(c["severity"][k] for c in code) for k in SEVERITIES}
    scores = [w["overall"] for w in sites if w["overall"] is not None]
    return {
        "totals": {"websites": len(sites), "scans": len(scans_all), "code_projects": len(code), "test_cases": tc["total"], "case_runs": runs,
                   "avg_score": round(sum(scores) / len(scores)) if scores else None,
                   "code_issues": sum(c["issues"] for c in code), "open_bugs": bg["open"], "pass_rate": tc["pass_rate"],
                   "severity": total_sev},
        "websites": sites,
        "code": code,
        "trend": [{"started": s["started"], "host": s["host"], "overall": s["scores"].get("overall")} for s in reversed(scans_all)][-40:],
        "testcases": tc,
        "bugs": {k: bg[k] for k in ("total", "open", "by_status", "by_severity", "avg_fix_hours", "reopen_rate", "closed_week")},
        "web_problems": sorted(({"title": t, "severity": s, "category": c, **v} for (t, s, c), v in web_top.items()),
                               key=lambda x: (rank[x["severity"]], -x["sites"], -x["pages"]))[:10],
        "code_problems": sorted(({"title": t, "severity": s, "count": n} for (t, s), n in code_top.items()),
                                key=lambda x: (rank[x["severity"]], -x["count"]))[:10],
    }
