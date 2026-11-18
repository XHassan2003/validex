"""
Grey-box API testing: routes are found in the code (white box), then called on the running site (black box).

  find_routes()     Flask (@app.route / @bp.get …), FastAPI (@app.get / @router.post …) and Django (urls.py path())
                    with blueprint / router prefixes and the query parameters each route reads
  test_api()        calls every route on the live site: valid request, bad input, unknown id, empty/malformed body
  route_coverage()  which routes the black-box side reached (website scan pages + API tests)
"""
import ast
import re
import time
from datetime import datetime
from urllib.parse import urlparse

from . import db

HTTP = ("get", "post", "put", "patch", "delete")
PARAM = re.compile(r"<(?:(\w+):)?(\w+)>|\{(\w+)(?::\w+)?\}")
SLOW_MS = 1000          # trade-off: a local dev server should answer well under 1 s; anything slower is worth a look
MAX_ROUTES = 80         # keeps one API run under a minute even for bigger apps


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _const(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


# ------------------------------------------------------------------ discovery
def find_routes(rel, text, routes, prefixes):
    """Adds the routes defined in one Python file to `routes`; records blueprint/router prefixes in `prefixes`."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        # bp = Blueprint("x", __name__, url_prefix="/x")   router = APIRouter(prefix="/x")
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            for kw in node.value.keywords:
                if kw.arg in ("url_prefix", "prefix") and _const(kw.value) is not None:
                    prefixes.setdefault(node.targets[0].id, _const(kw.value))
        # app.register_blueprint(bp, url_prefix="/x")   app.include_router(router, prefix="/x")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("register_blueprint", "include_router") and node.args:
            a = node.args[0]
            owner = a.id if isinstance(a, ast.Name) else a.attr if isinstance(a, ast.Attribute) else ""
            for kw in node.keywords:
                if kw.arg in ("url_prefix", "prefix") and _const(kw.value) is not None:
                    prefixes[owner] = _const(kw.value)
        # Django: path("books/<int:id>/", views.book)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("path", "re_path") \
                and node.args and _const(node.args[0]) is not None and rel.endswith("urls.py"):
            routes.append({"method": "GET", "path": "/" + _const(node.args[0]).lstrip("/"), "file": rel, "line": node.lineno,
                           "function": ast.unparse(node.args[1]) if len(node.args) > 1 else "", "doc": "", "query": [],
                           "owner": "", "framework": "Django"})
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        # query parameters the view reads: request.args.get("q"), request.args["q"], request.query_params.get("q")
        query = set()
        for c in ast.walk(node):
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == "get" and c.args and _const(c.args[0]) \
                    and isinstance(c.func.value, ast.Attribute) and c.func.value.attr in ("args", "values", "query_params"):
                query.add(_const(c.args[0]))
            if isinstance(c, ast.Subscript) and isinstance(c.value, ast.Attribute) and c.value.attr in ("args", "values") and _const(c.slice):
                query.add(_const(c.slice))
        # parameters the code turns into numbers (int(request.args...)): those get the "bad input" test
        numeric = set()
        for c in ast.walk(node):
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in ("int", "float"):
                for inner in ast.walk(c):
                    if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) and inner.func.attr == "get" and inner.args and _const(inner.args[0]) in query:
                        numeric.add(_const(inner.args[0]))
                    if isinstance(inner, ast.Subscript) and _const(inner.slice) in query:
                        numeric.add(_const(inner.slice))
        for d in node.decorator_list:
            if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.args and _const(d.args[0]) is not None):
                continue
            attr = d.func.attr
            owner = d.func.value.id if isinstance(d.func.value, ast.Name) else ""
            if attr == "route":
                methods = ["GET"]
                for kw in d.keywords:
                    if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                        methods = [str(_const(e)).upper() for e in kw.value.elts if _const(e)] or ["GET"]
            elif attr in HTTP:
                methods = [attr.upper()]
            else:
                continue
            for m in methods:
                routes.append({"method": m, "path": _const(d.args[0]) or "/", "file": rel, "line": node.lineno, "function": node.name,
                               "doc": (ast.get_docstring(node) or "").split("\n")[0][:160], "query": sorted(query),
                               "numeric": sorted(numeric), "owner": owner,
                               "framework": "Flask/FastAPI"})


def apply_prefixes(routes, prefixes):
    for rt in routes:
        pre = prefixes.get(rt.pop("owner", ""), "")
        joined = "/".join(x for x in (pre.strip("/"), rt["path"].strip("/")) if x)
        rt["path"] = "/" + joined + ("/" if rt["path"].endswith("/") and joined else "")
    # same route registered twice (e.g. "/" and "/<path:name>" on one view) stays; exact duplicates go
    seen, out = set(), []
    for rt in routes:
        k = (rt["method"], rt["path"])
        if k not in seen:
            seen.add(k)
            out.append(rt)
    return out


def route_regex(path):
    """/books/<int:id> -> matches /books/7 and /books/7/"""
    parts, pos = [], 0
    for m in PARAM.finditer(path):
        parts.append(re.escape(path[pos:m.start()]))
        parts.append(".+" if (m.group(1) or "") == "path" else "[^/]+")
        pos = m.end()
    parts.append(re.escape(path[pos:]))
    return re.compile("^" + "".join(parts).rstrip("/") + "/?$")


def fill(path, num="1", text="test"):
    return PARAM.sub(lambda m: num if (m.group(1) or "") in ("int", "float") else text, path)


# ------------------------------------------------------------------ API tests on the running site
def test_api(cb, base_url, timeout=8):
    """Calls every route. Server errors (5xx) fail, accepted bad input warns, PUT/PATCH/DELETE are skipped."""
    import requests
    base = (base_url or "").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("Enter the address the app is running at, e.g. http://localhost:5000")
    s = requests.Session()
    s.headers["User-Agent"] = "Validex API tester"
    results = []

    def call(rt, check, method, url, expect, **kw):
        row = {"route": f"{rt['method']} {rt['path']}", "check": check, "method": method, "url": url, "expect": expect,
               "function": rt["function"], "file": rt["file"], "line": rt["line"]}
        try:
            t0 = time.perf_counter()
            r = s.request(method, url, timeout=timeout, allow_redirects=False, **kw)
            ms = round((time.perf_counter() - t0) * 1000)
            ctype = r.headers.get("Content-Type", "").split(";")[0]
            row.update(status=r.status_code, ms=ms, type=ctype)
            if r.status_code >= 500:
                row.update(result="fail", detail=f"Server error {r.status_code}: the route crashed" + ("" if check == "valid request" else ". Bad input should get a 400 reply"))
            elif expect == "4xx" and r.status_code < 400:
                row.update(result="warn", detail=f"Accepted invalid input with {r.status_code}; expected a 4xx error")
            elif ms > SLOW_MS:
                row.update(result="warn", detail=f"Slow: {ms} ms")
            elif ctype == "application/json":
                try:
                    r.json()
                    row.update(result="pass", detail=f"{r.status_code}, valid JSON")
                except ValueError:
                    row.update(result="fail", detail="Says JSON but the body isn't valid JSON")
            else:
                row.update(result="pass", detail=f"{r.status_code} {ctype}".strip())
        except requests.RequestException as e:
            row.update(status=None, ms=None, type="", result="error", detail=f"Couldn't connect ({type(e).__name__}). Is the app running at {base}?")
        results.append(row)

    for rt in cb["analysis"].get("routes", [])[:MAX_ROUTES]:
        m = rt["method"]
        if m in ("PUT", "PATCH", "DELETE"):
            results.append({"route": f"{m} {rt['path']}", "check": "skipped", "method": m, "url": base + rt["path"], "expect": "",
                            "status": None, "ms": None, "result": "skip", "detail": "Not called: it would change data",
                            "function": rt["function"], "file": rt["file"], "line": rt["line"]})
            continue
        url = base + fill(rt["path"])
        valid = {q: "1" for q in rt.get("query", [])}
        if m == "GET":
            call(rt, "valid request", "GET", url, "2xx", params=valid)
            for q in rt.get("numeric", []):
                call(rt, f"bad input: {q}=abc (should be a number)", "GET", url, "4xx", params={**valid, q: "abc"})
            for q in rt.get("query", []):
                call(rt, f"missing {q}", "GET", url, "any", params={k: v for k, v in valid.items() if k != q})
            if PARAM.search(rt["path"]) and "<path:" not in rt["path"]:
                call(rt, "unknown id", "GET", base + fill(rt["path"], "999999", "does-not-exist"), "4xx")
        elif m == "POST":
            call(rt, "empty body", "POST", url, "any", json={})
            call(rt, "malformed JSON", "POST", url, "any", data="{not json", headers={"Content-Type": "application/json"})
    out = {"base_url": base, "ran": now(), "results": results,
           "summary": {k: sum(1 for r in results if r["result"] == k) for k in ("pass", "warn", "fail", "error", "skip")}}
    db.x("UPDATE codebases SET api=? WHERE id=?", (db.dumps(out), cb["id"]))
    return out


# ------------------------------------------------------------------ route coverage
def route_coverage(cb, scan_id=None):
    routes = cb["analysis"].get("routes", [])
    scans = db.q("SELECT id, url, started FROM scans WHERE status='done' ORDER BY started DESC LIMIT 30")
    scan = next((x for x in scans if x["id"] == scan_id), scans[0] if scans else None)
    paths = [urlparse(p["url"]).path for p in db.q("SELECT url FROM pages WHERE scan_id=?", (scan["id"],))] if scan else []
    api = cb.get("api") or {}
    api_ok = {r["route"] for r in api.get("results", []) if r.get("status") and r["status"] < 500}
    rows = []
    for rt in routes:
        rx = route_regex(rt["path"])
        hits = [p for p in paths if rx.match(p)]
        rows.append({**rt, "by_scan": len(hits), "scan_example": hits[0] if hits else "", "by_api": f"{rt['method']} {rt['path']}" in api_ok})
    n, either = len(rows), sum(1 for r in rows if r["by_scan"] or r["by_api"])
    return {"scan": scan, "scans": scans, "routes": rows, "api_ran": api.get("ran"),
            "summary": {"routes": n, "by_scan": sum(1 for r in rows if r["by_scan"]), "by_api": sum(1 for r in rows if r["by_api"]),
                        "either": either, "pct": round(100 * either / n) if n else None}}
