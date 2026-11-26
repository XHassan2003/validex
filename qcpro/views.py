"""Read-side queries used by the API, the report and the code generator."""
from collections import defaultdict
from urllib.parse import urlparse

from . import db
from .rules import CATEGORY_LABEL, SEVERITIES, WEIGHT, info


def site_of(url):
    """Which website a URL belongs to: host plus starting folder, e.g. "localhost:8080/demo" or "example.com".
    Two apps on one host (localhost:8080/demo and localhost:8080/shop) stay separate; a file name
    like /index.html, and www., don't make a new site."""
    if not url:
        return ""
    p = urlparse(url if "://" in url else "http://" + url)
    host = p.netloc.lower().removeprefix("www.")
    parts = [x for x in p.path.split("/") if x]
    if parts and "." in parts[-1]:            # a page, not a folder
        parts = parts[:-1]
    return host + ("/" + parts[0] if parts else "")


def scan(sid):
    s = db.q("SELECT * FROM scans WHERE id=?", (sid,), one=True)
    if s:
        s["site"] = site_of(s["url"])
    if s and s["status"] == "running":
        c = db.q("""SELECT COUNT(*) n, SUM(status='pass') p, SUM(status='warn') w, SUM(status='fail') f
                    FROM results WHERE scan_id=?""", (sid,), one=True)
        i = db.q("SELECT severity, COUNT(*) n FROM issues WHERE scan_id=? GROUP BY severity", (sid,))
        s["live"] = {"tests": c["n"] or 0, "passed": c["p"] or 0, "warnings": c["w"] or 0, "failed": c["f"] or 0,
                     "severity": {r["severity"]: r["n"] for r in i}}
    return s


def scans(limit=50):
    """Scans for the list; one-page re-test scans made by the bug tracker are left out."""
    rows = db.q("""SELECT id,url,host,mode,depth,status,started,finished,scores,summary FROM scans
                   WHERE settings NOT LIKE '%"retest_of"%' ORDER BY started DESC LIMIT ?""", (limit,))
    for r in rows:
        r["site"] = site_of(r["url"])
    return rows


def pages(sid):
    rows = db.q("SELECT id,url,path,status,title,depth,parent,source,load_ms,ttfb,lcp,cls,bytes,requests,scores,shots,error FROM pages WHERE scan_id=? ORDER BY path", (sid,))
    counts = defaultdict(lambda: {s: 0 for s in SEVERITIES})
    for r in db.q("SELECT page_id, severity, COUNT(*) n FROM issues WHERE scan_id=? GROUP BY page_id, severity", (sid,)):
        counts[r["page_id"]][r["severity"]] = r["n"]
    tests = {r["page_id"]: r for r in db.q("""SELECT page_id, COUNT(*) n, SUM(status='pass') p FROM results WHERE scan_id=? GROUP BY page_id""", (sid,))}
    for p in rows:
        p["issues"] = counts[p["id"]]
        sc = list((p["scores"] or {}).values())
        p["score"] = round(sum(sc) / len(sc)) if sc else None
        t = tests.get(p["id"])
        p["tests"], p["passed"] = (t["n"], t["p"]) if t else (0, 0)
    return rows


def page(sid, pid):
    p = db.q("SELECT * FROM pages WHERE scan_id=? AND id=?", (sid, pid), one=True)
    if not p:
        return None
    p["issues"] = db.q("SELECT * FROM issues WHERE scan_id=? AND page_id=? ORDER BY id", (sid, pid))
    p["results"] = db.q("SELECT rule, category, status FROM results WHERE scan_id=? AND page_id=?", (sid, pid))
    for r in p["results"]:
        r["title"] = info(r["rule"])["title"]
    return p


def issues(sid):
    """Grouped by rule, most important first: each with every page and element affected."""
    rows = db.q("""SELECT i.*, p.path, p.url FROM issues i LEFT JOIN pages p ON p.id = i.page_id
                   WHERE i.scan_id=? ORDER BY i.id""", (sid,))
    groups = {}
    for r in rows:
        g = groups.setdefault(r["rule"], {"rule": r["rule"], "title": r["title"], "fix": r["fix"], "category": r["category"],
                                          "category_label": CATEGORY_LABEL.get(r["category"], r["category"]),
                                          "severity": r["severity"], "pages": {}, "instances": 0})
        g["severity"] = min(g["severity"], r["severity"], key=SEVERITIES.index)
        g["instances"] += 1
        pg = g["pages"].setdefault(r["path"] or "Whole site", {"path": r["path"] or "Whole site", "url": r["url"], "page_id": r["page_id"], "items": []})
        pg["items"].append({k: r[k] for k in ("selector", "snippet", "detail", "crop", "severity")})
    out = []
    for g in groups.values():
        g["pages"] = list(g["pages"].values())
        g["page_count"] = len(g["pages"])
        g["impact"] = WEIGHT[g["severity"]] * (1 + 0.15 * (g["page_count"] - 1))
        out.append(g)
    return sorted(out, key=lambda g: (SEVERITIES.index(g["severity"]), -g["impact"], -g["instances"]))


def compare(sid, other):
    """What changed between scan `other` (older) and scan `sid` (newer)."""
    def keyset(x):
        rows = db.q("SELECT i.rule, i.title, i.severity, i.selector, i.snippet, p.path FROM issues i LEFT JOIN pages p ON p.id=i.page_id WHERE i.scan_id=?", (x,))
        return {(r["rule"], r["path"] or "Whole site", r["selector"] or r["snippet"]): r for r in rows}
    a, b = keyset(sid), keyset(other)
    sa, sb = scan(sid), scan(other)
    def pack(keys, src):
        out = defaultdict(list)
        for k in keys:
            out[k[0]].append({"path": k[1], "where": k[2]})
        return sorted(({"rule": r, "title": info(r)["title"], "severity": info(r)["severity"], "items": v} for r, v in out.items()),
                      key=lambda g: SEVERITIES.index(g["severity"]))
    pa = {urlparse(p["url"]).path for p in db.q("SELECT url FROM pages WHERE scan_id=?", (sid,))}
    pb = {urlparse(p["url"]).path for p in db.q("SELECT url FROM pages WHERE scan_id=?", (other,))}
    return {"new": pack(a.keys() - b.keys(), a), "fixed": pack(b.keys() - a.keys(), b), "still": len(a.keys() & b.keys()),
            "scores": {"now": sa["scores"], "before": sb["scores"]}, "now": {"id": sid, "started": sa["started"]},
            "before": {"id": other, "started": sb["started"]}, "pages_added": sorted(pa - pb), "pages_removed": sorted(pb - pa)}


def trend(sid):
    s = scan(sid)
    rows = db.q("SELECT id, url, started, scores FROM scans WHERE host=? AND status='done' AND started<=? AND settings NOT LIKE '%\"retest_of\"%' ORDER BY started DESC LIMIT 200",
                (s["host"], s["started"]))
    rows = [r for r in rows if site_of(r["url"]) == s["site"]][:12]      # same website only, not just the same host
    return [{"id": r["id"], "started": r["started"], "overall": (r["scores"] or {}).get("overall"),
             "categories": (r["scores"] or {}).get("categories", {})} for r in reversed(rows)]


def previous(sid):
    s = scan(sid)
    rows = db.q("SELECT id, url FROM scans WHERE host=? AND status='done' AND started<? AND settings NOT LIKE '%\"retest_of\"%' ORDER BY started DESC LIMIT 200", (s["host"], s["started"]))
    r = next((r for r in rows if site_of(r["url"]) == s["site"]), None)
    return r["id"] if r else None
