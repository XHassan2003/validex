"""
Scores out of 100 for each category, per page and for the whole site.

Site category score = 70% average page + 30% worst page, minus site-wide problems.

A page starts at 100 in each category it was tested for. Every rule it fails
costs points by severity (critical 25, serious 12, moderate 6, minor 2), plus a
little more for repeat instances. The site score for a category is the
average of its pages, minus site-wide problems (headers, 404 handling).
"""
from collections import defaultdict

from . import db
from .rules import CATEGORIES, SEVERITIES, WEIGHT, info


def grade(score):
    if score is None:
        return "–"
    return "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 70 else "D" if score >= 60 else "F"


def compute(scan_id):
    pages = db.q("SELECT id, url, path, status, title, load_ms FROM pages WHERE scan_id=?", (scan_id,))
    results = db.q("SELECT page_id, rule, category, status FROM results WHERE scan_id=?", (scan_id,))
    issues = db.q("SELECT page_id, rule, category, severity FROM issues WHERE scan_id=?", (scan_id,))

    tested = defaultdict(set)                         # page_id -> categories
    for r in results:
        tested[r["page_id"]].add(r["category"])
    fails = defaultdict(lambda: defaultdict(list))    # page_id -> (rule) -> [severity...]
    for i in issues:
        fails[i["page_id"]][(i["rule"], i["category"])].append(i["severity"])

    def penalty(rules, scale=1.0):
        per = defaultdict(float)
        for (rid, cat), sevs in rules.items():
            sev = min(sevs, key=SEVERITIES.index)
            per[cat] += (WEIGHT[sev] + min(len(sevs) - 1, 4) * WEIGHT[sev] * 0.15) * scale
        return per

    page_scores = {}
    for p in pages:
        if p["id"] not in tested:
            continue
        pen = penalty(fails.get(p["id"], {}))
        page_scores[p["id"]] = {c: max(0, round(100 - pen.get(c, 0))) for c in tested[p["id"]]}
        db.update_page(p["id"], scores=page_scores[p["id"]])

    site_pen = penalty(fails.get(None, {}), 0.6)
    cats = {}
    for c in CATEGORIES:
        vals = [s[c] for s in page_scores.values() if c in s]
        site_tested = any(r["page_id"] is None and r["category"] == c for r in results)
        if vals or site_tested:
            # mostly the average page, but the worst page pulls the score down too
            base = (0.7 * sum(vals) / len(vals) + 0.3 * min(vals)) if vals else 100
            cats[c] = max(0, round(base - site_pen.get(c, 0)))
    overall = round(sum(cats.values()) / len(cats)) if cats else None

    # summary numbers for the dashboard
    st = defaultdict(int)
    for r in results:
        st[r["status"]] += 1
    sev = {s: sum(1 for i in issues if i["severity"] == s) for s in SEVERITIES}
    by_cat = {c: {"pass": 0, "warn": 0, "fail": 0} for c in cats}
    for r in results:
        if r["category"] in by_cat:
            by_cat[r["category"]][r["status"]] += 1
    top = defaultdict(lambda: {"pages": set(), "instances": 0})
    for i in issues:
        top[i["rule"]]["pages"].add(i["page_id"])
        top[i["rule"]]["instances"] += 1
    top_list = sorted(({"rule": k, "title": info(k)["title"], "category": info(k)["category"],
                        "severity": min((i["severity"] for i in issues if i["rule"] == k), key=SEVERITIES.index),
                        "pages": len(v["pages"]), "instances": v["instances"]} for k, v in top.items()),
                      key=lambda t: (SEVERITIES.index(t["severity"]), -t["pages"], -t["instances"]))
    loads = [p["load_ms"] for p in pages if p["load_ms"]]
    summary = {
        "pages": len(pages), "pages_ok": sum(1 for p in pages if p["status"] and p["status"] < 400),
        "pages_error": sum(1 for p in pages if not p["status"] or p["status"] >= 400),
        "tests": len(results), "passed": st["pass"], "warnings": st["warn"], "failed": st["fail"],
        "issues": len(issues), "severity": sev, "by_category": by_cat,
        "avg_load_ms": round(sum(loads) / len(loads)) if loads else None,
        "pass_rate": round(100 * st["pass"] / len(results)) if results else None,
        "top_issues": top_list[:15],
        "rules_failed": len(top_list),
    }
    scores = {"overall": overall, "grade": grade(overall), "categories": cats}
    db.update_scan(scan_id, summary=summary, scores=scores)
    return summary, scores
