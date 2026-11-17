"""
Decides, for every requirement, whether it was met, and gathers the evidence
(pages, elements, screenshots, metrics, scenario steps) for the requirements
report.

Statuses: met, not_met, not_tested (nothing to check, e.g. no forms found),
not_understood, applied (scope rules like "only test /blog").
"""
from collections import defaultdict
from urllib.parse import urlparse

from . import db
from .rules import SEVERITIES, info

METRIC = {"slow-load": ("load_ms", "Full load"), "slow-server": ("ttfb", "Server response"), "lcp": ("lcp", "Main content (LCP)"),
          "page-weight": ("bytes", "Page size")}


def _matches(path, req):
    if req.get("paths"):
        return any(path == p or path.rstrip("/") == p.rstrip("/") or path.endswith(p.rstrip("/")) or (len(p) > 1 and p in path) for p in req["paths"])
    if req.get("hint"):
        return req["hint"] in path.lower()
    return True


def evaluate(scan_id, reqs, scenarios):
    pages = {p["id"]: p for p in db.q("SELECT id, url, path, status, title, load_ms, ttfb, lcp, bytes, shots FROM pages WHERE scan_id=?", (scan_id,))}
    results = db.q("SELECT page_id, rule, status FROM results WHERE scan_id=?", (scan_id,))
    issues = defaultdict(list)
    for i in db.q("SELECT page_id, rule, severity, title, selector, snippet, detail, crop FROM issues WHERE scan_id=?", (scan_id,)):
        issues[(i["page_id"], i["rule"])].append(i)
    rows = []
    for pos, r in enumerate(reqs):
        status, tests, ev = "not_understood", [], {}
        if r["kind"] == "scope":
            status = "applied"
            ev = {"note": r["understood"], "pages": len(pages)}
        elif r["kind"] == "scenario":
            res = scenarios.get(r["id"])
            tests = [{"type": "step", "action": s["action"], "target": s.get("target", ""), "value": s.get("value", "")} for s in r["steps"]]
            if res:
                status = "met" if res["status"] == "pass" else "not_met"
                failed = next((s for s in res["steps"] if s["status"] == "fail"), None)
                ev = {"steps": res["steps"], "ms": res["ms"], "errors": res["errors"],
                      "summary": "All steps passed" if not failed else f"Failed at step “{failed['action']} {failed['target'] or failed['value']}”: {failed['detail']}"}
            else:
                status = "not_tested"
        elif r["kind"] == "checks":
            rules = set(r["rules"])
            tests = [{"type": "rule", "rule": x, "title": info(x)["title"], "category": info(x)["category"]} for x in r["rules"]]
            chosen = [pid for pid, p in pages.items() if _matches(p["path"] or "/", r)]
            fallback = False
            if (r.get("paths") or r.get("hint")) and not chosen:
                chosen, fallback = list(pages), True
            scope = set(chosen) | {None}
            rel = [x for x in results if x["rule"] in rules and x["page_id"] in scope]
            if not rel:
                status = "not_tested"
                opened = [p for p in pages.values() if p["status"] and p["status"] < 400]
                ev = {"note": "None of the pages could be opened, so this couldn't be checked. Is the site reachable?" if not opened else
                      "Nothing on the scanned pages could be checked for this (for example, no forms or no images were found)."}
            else:
                bad = [x for x in rel if x["status"] != "pass"]
                status = "met" if not bad else "not_met"
                tested_pages = sorted({x["page_id"] for x in rel if x["page_id"]}, key=lambda i: pages[i]["path"] or "")
                failing = defaultdict(list)
                for x in bad:
                    for i in issues.get((x["page_id"], x["rule"]), [])[:6]:
                        failing[x["page_id"]].append({k: i[k] for k in ("rule", "severity", "title", "selector", "snippet", "detail", "crop")})
                worst = min((i["severity"] for l in failing.values() for i in l), key=SEVERITIES.index, default=None)
                fail_pages = [{"page_id": pid, "path": pages[pid]["path"] if pid else "Whole site", "url": pages[pid]["url"] if pid else "",
                               "shot": (pages[pid]["shots"] or {}).get("desktop") if pid else None, "issues": l} for pid, l in failing.items()]
                pass_pages = [pages[i]["path"] for i in tested_pages if i not in failing]
                metrics = []
                for rule in rules & set(METRIC):
                    col, label = METRIC[rule]
                    vals = sorted(((pages[i][col], pages[i]["path"]) for i in tested_pages if pages[i][col]), reverse=True)[:6]
                    if vals:
                        metrics.append({"label": label, "unit": "bytes" if col == "bytes" else "ms", "values": [{"path": p, "value": v} for v, p in vals]})
                sample = [{"path": pages[i]["path"], "shot": (pages[i]["shots"] or {}).get("desktop")} for i in tested_pages if i not in failing][:3]
                ev = {"tested": len(rel), "failed": len(bad), "pages_checked": len(tested_pages), "worst": worst,
                      "failing": fail_pages[:12], "passing": pass_pages[:40], "metrics": metrics, "samples": sample,
                      "note": "The page named in the requirement wasn't found, so every scanned page was checked." if fallback else ""}
        rows.append((scan_id, pos, r["id"], r["text"], r.get("source", "text"), r["kind"], status, r.get("understood", ""),
                     r.get("problem", ""), db.dumps(tests), db.dumps(ev)))
    db.many("INSERT INTO reqs (scan_id,position,rid,text,source,kind,status,understood,problem,tests,evidence) VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)


def summary(scan_id):
    rows = db.q("SELECT status FROM reqs WHERE scan_id=?", (scan_id,))
    c = defaultdict(int)
    for r in rows:
        c[r["status"]] += 1
    judged = c["met"] + c["not_met"]
    return {"total": len(rows), "met": c["met"], "not_met": c["not_met"], "not_tested": c["not_tested"],
            "not_understood": c["not_understood"], "applied": c["applied"], "rate": round(100 * c["met"] / judged) if judged else None}


def listing(scan_id):
    return db.q("SELECT rid, text, source, kind, status, understood, problem, tests, evidence FROM reqs WHERE scan_id=? ORDER BY position", (scan_id,))
