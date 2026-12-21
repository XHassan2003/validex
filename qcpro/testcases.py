"""
Test case management: QA writes or uploads test cases, runs them, and failures become bugs.

One test case, three ways to define it:
  type "blackbox"  steps in the browser on a website (no code needed)
  type "whitebox"  one function from uploaded code: inputs -> expected output (no code needed)
  type "code"      pytest code, for anything else (white box or Playwright black box)

"No-code" cases can be shown as the equivalent pytest code at any time (to_code).
Every run is saved in test_runs, so each case has a history.
"""
import builtins
import csv
import io
import json
import re
from datetime import datetime, timedelta

from . import db, whitebox
from .requirements import from_file as parse_req_file
from .steps import ACTIONS, run_scenarios

TYPES = {"blackbox": "Black box (website steps)", "whitebox": "White box (function)", "code": "Code (pytest)"}
PRIORITIES = ["high", "medium", "low"]

db._conn.executescript("""
CREATE TABLE IF NOT EXISTS test_cases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, title TEXT, type TEXT, priority TEXT, module TEXT,
  description TEXT, preconditions TEXT, base_url TEXT, steps TEXT, codebase_id INTEGER, function TEXT,
  inputs TEXT, expected TEXT, script TEXT, status TEXT DEFAULT 'not_run', last_run TEXT, last_actual TEXT,
  created_by INTEGER, assignee_id INTEGER, bug_id INTEGER, created TEXT, updated TEXT
);
CREATE TABLE IF NOT EXISTS test_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, user_id INTEGER, status TEXT, actual TEXT,
  detail TEXT, created TEXT
);
CREATE INDEX IF NOT EXISTS ix_test_runs ON test_runs(case_id);
""")

FIELDS = ("title", "type", "priority", "module", "description", "preconditions", "base_url", "steps", "codebase_id",
          "function", "inputs", "expected", "script", "assignee_id")


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Denied(Exception):
    pass


def _row(r):
    if not r:
        return None
    r["steps"] = json.loads(r["steps"]) if r.get("steps") else []
    return r


def _next_code():
    n = db.q("SELECT COUNT(*) n FROM test_cases", one=True)["n"] + 1
    while db.q("SELECT id FROM test_cases WHERE code=?", (f"TC-{n:03d}",), one=True):
        n += 1
    return f"TC-{n:03d}"


def _clean(data):
    d = {k: data[k] for k in FIELDS if k in data}
    if "type" in d and d["type"] not in TYPES:
        raise ValueError("Type must be blackbox, whitebox or code.")
    if "priority" in d and d["priority"] not in PRIORITIES:
        d["priority"] = "medium"
    if "steps" in d:
        steps = d["steps"] if isinstance(d["steps"], list) else json.loads(d["steps"] or "[]")
        steps = [{"action": (s.get("action") or "").strip().lower(), "target": s.get("target") or "", "value": str(s.get("value") or "")}
                 for s in steps if (s.get("action") or "").strip()]
        bad = [s["action"] for s in steps if s["action"] not in ACTIONS]
        if bad:
            raise ValueError(f"Unknown step action “{bad[0]}”. Use: {', '.join(ACTIONS)}")
        d["steps"] = db.dumps(steps)
    for k in ("codebase_id", "assignee_id"):
        if k in d:
            d[k] = int(d[k]) if str(d[k] or "").isdigit() else None
    return d


def _check(d, existing=None):
    full = {**(existing or {}), **d}
    if not (full.get("title") or "").strip():
        raise ValueError("Give the test case a title.")
    t = full.get("type")
    if t == "blackbox":
        steps = json.loads(full["steps"]) if isinstance(full.get("steps"), str) else full.get("steps") or []
        if not steps:
            raise ValueError("Add at least one step.")
    elif t == "whitebox":
        if not full.get("codebase_id") or not full.get("function"):
            raise ValueError("Pick the uploaded code and the function to test.")
    elif t == "code":
        if "def test" not in (full.get("script") or ""):
            raise ValueError("Write at least one pytest function (def test_…).")


def _may(user, type_, verb="write"):
    """Black-box cases test the website, so every role may write and run them.
    White-box and code cases need the source code, so only developers and admins may."""
    if type_ in ("whitebox", "code") and user["role"] not in ("dev", "admin"):
        raise Denied(f"Only developers and admins can {verb} white-box and code test cases.")


def create(user, data):
    _may(user, data.get("type") or "blackbox")
    d = _clean(data)
    d.setdefault("type", "blackbox")
    d.setdefault("priority", "medium")
    _check(d)
    d.update(code=(data.get("code") or "").strip()[:20] or _next_code(), created_by=user["id"], created=now(), updated=now(), status="not_run")
    if db.q("SELECT id FROM test_cases WHERE code=?", (d["code"],), one=True):
        d["code"] = _next_code()
    cols = ",".join(d)
    tid = db.x(f"INSERT INTO test_cases ({cols}) VALUES ({','.join('?' * len(d))})", tuple(d.values()))
    return get(tid)


def update(user, tid, data):
    old = db.q("SELECT * FROM test_cases WHERE id=?", (tid,), one=True)
    if not old:
        raise ValueError("Test case not found.")
    _may(user, old["type"], "edit")
    _may(user, data.get("type") or old["type"], "edit")
    d = _clean(data)
    _check(d, old)
    d["updated"] = now()
    db.x(f"UPDATE test_cases SET {', '.join(k + '=?' for k in d)} WHERE id=?", (*d.values(), tid))
    return get(tid)


def delete(user, tid):
    old = db.q("SELECT type FROM test_cases WHERE id=?", (tid,), one=True)
    if old:
        _may(user, old["type"], "delete")
    db.x("DELETE FROM test_runs WHERE case_id=?", (tid,))
    db.x("DELETE FROM test_cases WHERE id=?", (tid,))


def _names():
    return {u["id"]: u["name"] for u in db.q("SELECT id, name FROM users")}


def get(tid):
    r = _row(db.q("SELECT * FROM test_cases WHERE id=?", (tid,), one=True))
    if not r:
        return None
    names = _names()
    r["author"], r["assignee"] = names.get(r["created_by"]), names.get(r["assignee_id"])
    cb = db.q("SELECT name FROM codebases WHERE id=?", (r["codebase_id"],), one=True) if r["codebase_id"] else None
    r["codebase"] = cb and cb["name"]
    runs = db.q("SELECT * FROM test_runs WHERE case_id=? ORDER BY id DESC LIMIT 20", (tid,))
    for x in runs:
        x["detail"] = json.loads(x["detail"] or "{}")
        x["user"] = names.get(x["user_id"])
    r["runs"] = runs
    if r["bug_id"]:
        b = db.q("SELECT status FROM bugs WHERE id=?", (r["bug_id"],), one=True)
        r["bug_status"] = b and b["status"]
    return r


def listing(type_=None, status=None, q=None, codebase=None):
    sql, args = "SELECT * FROM test_cases WHERE 1=1", []
    if type_:
        sql += " AND type=?"; args.append(type_)
    if status:
        sql += " AND status=?"; args.append(status)
    if codebase:
        sql += " AND codebase_id=?"; args.append(codebase)
    if q:
        sql += " AND (title LIKE ? OR code LIKE ? OR function LIKE ? OR module LIKE ?)"; args += [f"%{q}%"] * 4
    rows = [_row(r) for r in db.q(sql + " ORDER BY id", args)]
    names = _names()
    for r in rows:
        r["author"], r["assignee"] = names.get(r["created_by"]), names.get(r["assignee_id"])
    return rows


# ------------------------------------------------------------------ import
def import_file(user, content, filename, defaults=None):
    """CSV/JSON/TXT. Columns understood:
       black box  case_id,title,action,target,value          (one row per step, same case_id = same case)
       white box  case_id,title,function,inputs,expected     (function as module:name or just name)
       either     + optional priority, module, description"""
    defaults = defaults or {}             # each row is checked by create(): testers can upload black-box rows only
    content = content.lstrip("﻿")
    made, problems = [], []
    first = content.splitlines()[0].lower() if content.strip() else ""
    if (filename or "").lower().endswith(".csv") or "," in first:
        rows = list(csv.DictReader(io.StringIO(content)))
        if rows:
            keys = {k.strip().lower(): k for k in rows[0].keys() if k}
            g = lambda row, k: (row.get(keys.get(k, ""), "") or "").strip()
            if "function" in keys or "inputs" in keys:
                cb = defaults.get("codebase_id")
                fns = {}
                if cb:
                    for f in (whitebox.get(cb) or {}).get("analysis", {}).get("functions", []):
                        fns[f["id"]] = f["id"]; fns.setdefault(f["name"], f["id"])
                for i, row in enumerate(rows, 2):
                    fn = g(row, "function")
                    fid = fns.get(fn) or fns.get(fn.split(":")[-1]) if fns else fn
                    try:
                        if not cb:
                            raise ValueError("pick the uploaded code first")
                        if not fid:
                            raise ValueError(f"function “{fn}” isn't in the uploaded code")
                        made.append(create(user, {"code": g(row, "case_id") or g(row, "id"), "title": g(row, "title") or f"{fn}({g(row, 'inputs')})",
                                                  "type": "whitebox", "codebase_id": cb, "function": fid, "inputs": g(row, "inputs"),
                                                  "expected": g(row, "expected"), "priority": g(row, "priority") or "medium",
                                                  "module": g(row, "module"), "description": g(row, "description")}))
                    except (ValueError, Denied) as e:
                        problems.append(f"Row {i}: {e}")
                return {"created": made, "problems": problems}
    # black-box step cases (and plain requirement lines that are scenarios) via the requirements parser
    for item in parse_req_file(content, filename):
        if item.get("kind") != "scenario":
            problems.append(f"{item.get('id', '?')}: {item.get('problem') or 'not a step-by-step test case'}")
            continue
        try:
            made.append(create(user, {"code": item["id"], "title": item.get("text") or item["id"], "type": "blackbox",
                                      "steps": item["steps"], "base_url": defaults.get("base_url", ""), "priority": "medium"}))
        except (ValueError, Denied) as e:
            problems.append(f"{item.get('id')}: {e}")
    return {"created": made, "problems": problems}


# ------------------------------------------------------------------ run
def _save_run(user, case, status, actual, detail):
    db.x("INSERT INTO test_runs (case_id,user_id,status,actual,detail,created) VALUES (?,?,?,?,?,?)",
         (case["id"], user["id"], status, (actual or "")[:2000], db.dumps(detail), now()))
    db.x("UPDATE test_cases SET status=?, last_run=?, last_actual=? WHERE id=?", (status, now(), (actual or "")[:2000], case["id"]))


def run(user, ids, default_base="", site=""):
    """site: an address the user chose for this run; it wins over each case's own base URL.
    default_base: used only for cases that have no address of their own."""
    cases = [c for c in (get(i) for i in ids) if c]
    if not cases:
        raise ValueError("Pick at least one test case to run.")
    for c in cases:
        _may(user, c["type"], "run")
    out = []
    # white box: group by function so each function runs once with all its inputs (one coverage report)
    groups = {}
    for c in cases:
        if c["type"] == "whitebox":
            groups.setdefault((c["codebase_id"], c["function"]), []).append(c)
    for (cb, fid), cs in groups.items():
        try:
            res = whitebox.run_cases(cb, fid, [{"key": c["id"], "inputs": c["inputs"] or "", "expected": c["expected"] or ""} for c in cs])
        except ValueError as e:
            res = {"error": str(e), "results": [{"key": c["id"], "status": "error", "actual": "", "detail": str(e)} for c in cs], "coverage": None}
        by = {r["key"]: r for r in res["results"]}
        for c in cs:
            r = by.get(c["id"], {"status": "error", "actual": "", "detail": res.get("error", "")})
            detail = {"detail": r.get("detail") or res.get("error", ""), "printed": r.get("printed", ""), "lines": r.get("lines", []),
                      "coverage": res.get("coverage"), "source": res.get("source"), "start_line": res.get("start_line")}
            _save_run(user, c, r["status"], r.get("actual", ""), detail)
            out.append({"id": c["id"], "code": c["code"], "status": r["status"]})
    # black box: one browser for all scenarios
    bb = [c for c in cases if c["type"] == "blackbox"]
    if bb:
        out_dir = db.DATA / "testruns"
        out_dir.mkdir(exist_ok=True)
        by_base = {}
        for c in bb:
            by_base.setdefault(site or c["base_url"] or default_base, []).append(c)
        for base, cs in by_base.items():
            if not base:
                for c in cs:
                    _save_run(user, c, "error", "", {"detail": "No website address: set the base URL on this test case."})
                    out.append({"id": c["id"], "code": c["code"], "status": "error"})
                continue
            try:
                res = run_scenarios(base, [{"rid": f"tc{c['id']}_{datetime.now().strftime('%H%M%S')}", "steps": c["steps"]} for c in cs], out_dir)
            except Exception as e:
                res = {}
                for c in cs:
                    _save_run(user, c, "error", "", {"detail": f"Browser failed: {e}"})
                    out.append({"id": c["id"], "code": c["code"], "status": "error"})
                continue
            for c, (rid, r) in zip(cs, res.items()):
                failed = next((s for s in r["steps"] if s["status"] == "fail"), None)
                actual = failed["detail"] if failed else "All steps passed"
                _save_run(user, c, r["status"], actual, {"steps": r["steps"], "ms": r["ms"], "errors": r["errors"],
                                                         "detail": actual, "base": base})
                out.append({"id": c["id"], "code": c["code"], "status": r["status"]})
    # code: pytest
    for c in cases:
        if c["type"] == "code":
            r = whitebox.run_pytest(c["codebase_id"], c["script"] or "", site or c["base_url"] or default_base)
            last = [l for l in r["output"].splitlines() if l.strip()]
            _save_run(user, c, r["status"], last[-1] if last else "", {"output": r["output"], "detail": last[-1] if last else ""})
            out.append({"id": c["id"], "code": c["code"], "status": r["status"]})
    return out


# ------------------------------------------------------------------ "view as code"
def _py(v):
    return json.dumps(v, ensure_ascii=False)


STEP_CODE = {
    "goto": lambda t, v: f"page.goto(BASE_URL + {_py(v or t or '/')})" if not (v or t).startswith("http") else f"page.goto({_py(v or t)})",
    "click": lambda t, v: f"page.locator({_py(t)}).first.click()",
    "fill": lambda t, v: f"page.locator({_py(t)}).first.fill({_py(v)})",
    "press": lambda t, v: f"page.keyboard.press({_py(v or 'Enter')})" if t in ("", "body") else f"page.locator({_py(t)}).first.press({_py(v or 'Enter')})",
    "select": lambda t, v: f"page.locator({_py(t)}).first.select_option(label={_py(v)})",
    "check": lambda t, v: f"page.locator({_py(t)}).first.check()",
    "hover": lambda t, v: f"page.locator({_py(t)}).first.hover()",
    "wait": lambda t, v: f"page.wait_for_timeout({int(float(v or 1000))})",
    "expect_text": lambda t, v: f"expect(page.locator({_py(t or 'body')}).first).to_contain_text({_py(v)}, ignore_case=True)",
    "expect_visible": lambda t, v: f"expect(page.locator({_py(t)}).first).to_be_visible()",
    "expect_hidden": lambda t, v: f"expect(page.locator({_py(t)}).first).to_be_hidden()",
    "expect_title": lambda t, v: f"expect(page).to_have_title(re.compile({_py(re.escape(v))}, re.I))",
    "expect_url": lambda t, v: f"expect(page).to_have_url(re.compile({_py(re.escape(v))}))",
    "expect_count": lambda t, v: f"expect(page.locator({_py(t)})).to_have_count({int(v or 0)})",
}


def _name(c):
    return "test_" + re.sub(r"\W+", "_", f"{c['code']}_{c['title']}".lower()).strip("_")[:60]


def to_code(c):
    if c["type"] == "code":
        return c["script"] or ""
    if c["type"] == "whitebox":
        module, fn = (c["function"] or ":").split(":", 1)
        exp = (c["expected"] or "").strip()
        head = f'"""{c["code"]}: {c["title"]}\nRun with:  pytest {c["code"].lower().replace("-", "_")}.py   (from the project folder)\n"""\n'
        if exp.lower().startswith("raises"):
            exc = exp[6:].strip().split(":")[0].strip() or "Exception"
            imp = "" if hasattr(builtins, exc) else f", {exc}"
            return head + f"import pytest\n\nfrom {module} import {fn}{imp}\n\n\ndef {_name(c)}():\n    with pytest.raises({exc}):\n        {fn}({c['inputs'] or ''})\n"
        body = f"    assert {fn}({c['inputs'] or ''}) == {exp}\n" if exp else f"    {fn}({c['inputs'] or ''})  # no expected value: passes if it doesn't raise\n"
        if re.search(r"\d\.\d", exp):
            body = f"    assert {fn}({c['inputs'] or ''}) == pytest.approx({exp})\n"
            return head + f"import pytest\n\nfrom {module} import {fn}\n\n\ndef {_name(c)}():\n" + body
        return head + f"from {module} import {fn}\n\n\ndef {_name(c)}():\n" + body
    lines = [f'"""{c["code"]}: {c["title"]}\nNeeds:  pip install pytest-playwright   Run:  BASE_URL={c["base_url"] or "https://your-site"} pytest\n"""',
             "import os", "import re", "", "from playwright.sync_api import Page, expect", "",
             f'BASE_URL = os.environ.get("BASE_URL", {_py((c["base_url"] or "").rstrip("/"))})', "", "",
             f"def {_name(c)}(page: Page):"]
    for s in c["steps"]:
        lines.append("    " + STEP_CODE.get(s["action"], lambda t, v: f"# unknown step {s['action']}")(s.get("target", ""), s.get("value", "")))
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ dashboard numbers
def stats():
    rows = db.q("SELECT type, status, priority, last_run FROM test_cases")
    by_status = {s: sum(1 for r in rows if r["status"] == s) for s in ("pass", "fail", "error", "not_run")}
    by_type = {t: {s: sum(1 for r in rows if r["type"] == t and r["status"] == s) for s in ("pass", "fail", "error", "not_run")} for t in TYPES}
    week = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    runs = db.q("SELECT COUNT(*) n FROM test_runs WHERE created>=?", (week,), one=True)["n"]
    executed = len(rows) - by_status["not_run"]
    return {"total": len(rows), "by_status": by_status, "by_type": by_type, "runs_week": runs,
            "pass_rate": round(100 * by_status["pass"] / executed) if executed else None,
            "executed_pct": round(100 * executed / len(rows)) if rows else None}
