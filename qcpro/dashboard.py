"""Quality dashboard: one summary of every kind of testing in Validex, for all websites or for one.

Used by the Dashboard page (/api/dashboard) and by the summary report, so both always show the same numbers.
A website is its host plus starting folder (views.site_of), so two apps on one host stay apart.
Websites and code projects are counted once each, using their latest run.

With a website chosen, everything is limited to it: its scans, the black-box test cases that point at it,
and the bugs found on it. Code projects aren't tied to a website, so they only show for all websites.
"""
from collections import Counter, defaultdict
from datetime import datetime

from . import bugs, db, testcases, views, whitebox

SEVERITIES = ("critical", "serious", "moderate", "minor")
TC_STATUSES = ("pass", "fail", "error", "not_run")


def _scans():
    return [s for s in views.scans(1000) if s["status"] != "running" and s["scores"]]


def _websites(scans):
    """Latest finished scan per website, with the change since the scan before it."""
    focused = {r["id"] for r in db.q("""SELECT id FROM scans WHERE settings LIKE '%"requirements"%'""")}
    by_site = defaultdict(list)
    for s in scans:                                  # newest first
        by_site[s["site"]].append(s)
    out = []
    for site, rows in by_site.items():
        s, prev = rows[0], (rows[1] if len(rows) > 1 else None)
        sm = s["summary"] or {}
        out.append({"id": s["id"], "site": site, "host": s["host"], "url": s["url"], "mode": s["mode"], "started": s["started"],
                    "first": rows[-1]["started"], "overall": s["scores"].get("overall"), "grade": s["scores"].get("grade"),
                    "categories": s["scores"].get("categories", {}),
                    "previous": prev and prev["scores"].get("overall"), "scans": len(rows),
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


def _case_stats(rows, runs):
    by_status = {s: sum(1 for r in rows if r["status"] == s) for s in TC_STATUSES}
    by_type = {t: {s: sum(1 for r in rows if r["type"] == t and r["status"] == s) for s in TC_STATUSES} for t in testcases.TYPES}
    executed = len(rows) - by_status["not_run"]
    return {"total": len(rows), "by_status": by_status, "by_type": by_type, "runs": runs,
            "pass_rate": round(100 * by_status["pass"] / executed) if executed else None,
            "executed_pct": round(100 * executed / len(rows)) if rows else None}


def _bug_stats(rows):
    by_status = {s: sum(1 for r in rows if r["status"] == s) for s in bugs.STATUSES}
    fix = [(datetime.fromisoformat(r["fixed_at"]) - datetime.fromisoformat(r["created"])).total_seconds() / 3600 for r in rows if r["fixed_at"]]
    ever_fixed = [r for r in rows if r["fixed_at"] or r["status"] in ("fixed", "closed", "reopened")]
    return {"total": len(rows), "open": sum(by_status[s] for s in bugs.OPEN), "by_status": by_status,
            "by_severity": {s: sum(1 for r in rows if r["severity"] == s and r["status"] != "closed") for s in SEVERITIES},
            "avg_fix_hours": round(sum(fix) / len(fix), 2) if fix else None,
            "reopen_rate": round(100 * sum(1 for r in rows if r["reopen_count"]) / len(ever_fixed)) if ever_fixed else None,
            "closed_week": sum(1 for r in rows if r["closed_at"] and (datetime.now() - datetime.fromisoformat(r["closed_at"])).days < 7)}


def data(site=None, default_base=""):
    """site: limit everything to one website (a key from views.site_of). default_base: where black-box
    test cases without their own address run (the practice site), so they can be matched to a website."""
    scans_all = _scans()
    all_sites = _websites(scans_all)
    site = site if site and any(w["site"] == site for w in all_sites) else None
    scans = [s for s in scans_all if not site or s["site"] == site]
    sites = [w for w in all_sites if not site or w["site"] == site]
    code = [] if site else _code()

    # Test cases and bugs, matched to a website by their address.
    cases = db.q("SELECT id, type, status, base_url FROM test_cases")
    scan_site = {s["id"]: s["site"] for s in scans_all}
    bug_rows = db.q("SELECT * FROM bugs")
    if site:
        cases = [c for c in cases if c["type"] == "blackbox" and views.site_of(c["base_url"] or default_base) == site]
        bug_rows = [b for b in bug_rows if views.site_of(b["page_url"]) == site or scan_site.get(b["scan_id"]) == site]
    ids = [c["id"] for c in cases]
    runs = db.q(f"SELECT COUNT(*) n FROM test_runs WHERE case_id IN ({','.join('?' * len(ids))})", tuple(ids), one=True)["n"] if ids else 0
    tc, bg = _case_stats(cases, runs), _bug_stats(bug_rows)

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

    # Score over time: one series per website, so websites are never mixed on one line.
    series = defaultdict(list)
    for s in reversed(scans):                        # oldest first
        series[s["site"]].append({"started": s["started"], "overall": s["scores"].get("overall"), "id": s["id"]})
    order = [w["site"] for w in sorted(all_sites, key=lambda w: w["first"])]   # colour follows the website: oldest first, stable

    total_sev = {k: sum(w["severity"][k] for w in sites) + sum(c["severity"][k] for c in code) for k in SEVERITIES}
    scores = [w["overall"] for w in sites if w["overall"] is not None]
    return {
        "site": site,
        "sites": [{"site": w["site"], "overall": w["overall"], "started": w["started"]} for w in sorted(all_sites, key=lambda w: w["site"])],
        "totals": {"websites": len(sites), "scans": len(scans), "code_projects": len(code), "test_cases": tc["total"], "case_runs": runs,
                   "avg_score": round(sum(scores) / len(scores)) if scores else None,
                   "code_issues": sum(c["issues"] for c in code), "open_bugs": bg["open"], "pass_rate": tc["pass_rate"],
                   "severity": total_sev},
        "websites": sites,
        "code": code,
        "trend": [{"site": k, "slot": order.index(k), "points": series[k][-30:]} for k in order if k in series],
        "testcases": tc,
        "bugs": bg,
        "web_problems": sorted(({"title": t, "severity": s, "category": c, **v} for (t, s, c), v in web_top.items()),
                               key=lambda x: (rank[x["severity"]], -x["sites"], -x["pages"]))[:10],
        "code_problems": sorted(({"title": t, "severity": s, "count": n} for (t, s), n in code_top.items()),
                                key=lambda x: (rank[x["severity"]], -x["count"]))[:10],
    }
