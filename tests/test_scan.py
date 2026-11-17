"""
Runs a full QuickCheck Pro scan in pytest (for CI) and turns every check on
every page into a test, so pytest-html shows exactly what failed and where.

    SCAN_URL=https://your-site.com SCAN_MODE=both SCAN_DEPTH=standard pytest --html=report.html --self-contained-html

Critical and serious problems fail the build. Moderate and minor ones are
reported as expected failures (xfail). MIN_SCORE=80 also fails the build if
the overall score drops below 80.

Requirements: REQUIREMENTS=requirements.txt (or .csv / .json) runs a focused
scan instead, and every requirement becomes its own test (met = pass,
not met = fail, not understood = skipped).
"""
import os

import pytest

from qcpro import db, verdicts, views
from qcpro import requirements as reqmod
from qcpro.scanner import Scan

URL = os.environ.get("SCAN_URL", "http://localhost:8080/demo/")
REQ_FILE = os.environ.get("REQUIREMENTS")
REQS = reqmod.from_file(open(REQ_FILE, encoding="utf-8").read(), REQ_FILE) if REQ_FILE else []
SCAN = Scan(URL, os.environ.get("SCAN_MODE", "both"), os.environ.get("SCAN_DEPTH", "standard"), {"requirements": REQS} if REQS else {})
SCAN.run()
SID = SCAN.id
INFO = views.scan(SID)
PAGES = {p["id"]: p["path"] for p in views.pages(SID)}
RESULTS = db.q("SELECT page_id, rule, category, status FROM results WHERE scan_id=?", (SID,))
ISSUES = {}
for i in db.q("SELECT page_id, rule, severity, title, selector, snippet, detail FROM issues WHERE scan_id=?", (SID,)):
    ISSUES.setdefault((i["page_id"], i["rule"]), []).append(i)


def test_scan_finished():
    assert INFO["status"] == "done", INFO["error"]


def test_overall_score():
    minimum = int(os.environ.get("MIN_SCORE", 0))
    score = (INFO["scores"] or {}).get("overall") or 0
    assert score >= minimum, f"Overall score {score} is below {minimum}"


@pytest.mark.parametrize("r", RESULTS, ids=lambda r: f"{r['category']}|{PAGES.get(r['page_id'], 'site')}|{r['rule']}")
def test_check(r):
    if r["status"] == "pass":
        return
    found = ISSUES.get((r["page_id"], r["rule"]), [])
    lines = [f"{i['title']} ({i['severity']})"] if (i := (found or [None])[0]) else [r["rule"]]
    lines += [f"  {x['selector'] or ''} {x['snippet'] or ''} {x['detail'] or ''}".rstrip() for x in found[:10]]
    if r["status"] == "fail":
        pytest.fail("\n".join(lines))
    pytest.xfail("\n".join(lines))


REQ_RESULTS = verdicts.listing(SID) if REQS else []


@pytest.mark.parametrize("r", REQ_RESULTS, ids=lambda r: f"requirement|{r['rid']}|{r['text'][:60]}")
def test_requirement(r):
    ev = r["evidence"] or {}
    if r["status"] in ("not_understood", "not_tested", "applied"):
        pytest.skip(r["problem"] or ev.get("note") or r["status"])
    if r["status"] == "not_met":
        where = "; ".join(f"{p['path']}: " + ", ".join(i["title"] for i in p["issues"][:3]) for p in ev.get("failing", [])[:5])
        pytest.fail(f"{r['rid']} not met: {r['text']}\n  {ev.get('summary') or where}")
