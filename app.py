"""
Validex - black-box (website) and white-box (code) testing portal with test cases, bugs and reports.

    python app.py      -> http://localhost:8080   (PORT=xxxx to change)
"""
import os
import re

from datetime import datetime, timedelta

from flask import Flask, Response, abort, jsonify, redirect, request, send_file, send_from_directory

from qcpro import apitest, auth, bug_report, bugs, codegen, db, report, req_report, scanner, testcase_report, testcases, verdicts, views, whitebox
from qcpro import code_report, summary_report
from qcpro import dashboard as quality
from qcpro import requirements as reqmod
from qcpro.rules import CATEGORY_LABEL, R

ROOT = os.path.dirname(os.path.abspath(__file__))
whitebox.merge_duplicates()     # one project per linked folder (older databases could have copies)
app = Flask(__name__, static_folder=None)
app.json.sort_keys = False
app.secret_key = auth.secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                  MAX_CONTENT_LENGTH=25 * 1024 * 1024)

# ---------------- hosting settings (environment variables; a local run needs none of them)
#   HOST=0.0.0.0            listen on every interface (inside a container), not just this computer
#   VALIDEX_BEHIND_PROXY=1  trust the host's proxy for the real scheme and address (https://…)
#   VALIDEX_EMBEDDED=1      the app is shown inside another site's frame (Hugging Face Spaces):
#                           the login cookie must then be SameSite=None and HTTPS-only
#   ADMIN_USERNAME / ADMIN_PASSWORD   create the admin at start-up when there are no users yet
#   VALIDEX_NO_WEB_SETUP=1  turn off the first-run setup page, so a stranger can't make themselves admin
if os.environ.get("VALIDEX_BEHIND_PROXY") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
if os.environ.get("VALIDEX_EMBEDDED") == "1":
    app.config.update(SESSION_COOKIE_SAMESITE="None", SESSION_COOKIE_SECURE=True)
WEB_SETUP = os.environ.get("VALIDEX_NO_WEB_SETUP") != "1"


def _admin_from_environment():
    password = os.environ.get("ADMIN_PASSWORD", "")
    if password and not auth.has_users():
        auth.create_user(os.environ.get("ADMIN_USERNAME") or "admin", "Administrator", "admin", password)
        print("  Admin account created from ADMIN_USERNAME / ADMIN_PASSWORD.")


_admin_from_environment()
SAFE = re.compile(r"^[\w-]+$")


def scan_or_404(sid):
    if not SAFE.match(sid):
        abort(404)
    s = views.scan(sid)
    if not s:
        abort(404)
    return s


@app.get("/")
def dashboard():
    if not auth.has_users():
        return redirect("/login?setup=1")
    if not auth.current():
        return redirect("/login")
    return send_from_directory(os.path.join(ROOT, "static"), "index.html")


@app.get("/login")
def login_page():
    return send_from_directory(os.path.join(ROOT, "static"), "login.html")


@app.get("/static/<path:name>")
def static_files(name):
    return send_from_directory(os.path.join(ROOT, "static"), name)


@app.get("/api/meta")
@auth.require()
def meta():
    return jsonify(categories=CATEGORY_LABEL, presets=scanner.PRESETS, axe=scanner.AXE.exists(), rules=len(R))


@app.get("/api/rules")
@auth.require()
def rules():
    """For the checklist: every rule grouped by category."""
    out = {c: [] for c in CATEGORY_LABEL}
    for rid, r in R.items():
        if not rid.startswith("axe:") and r["category"] in out:
            out[r["category"]].append({"id": rid, "title": r["title"], "severity": r["severity"]})
    return jsonify(out)


@app.post("/api/requirements/preview")
@auth.require()
def preview_requirements():
    """Turns text + checklist + an optional file into requirements, so the user can confirm before scanning."""
    if request.files or request.form:
        text, checklist = request.form.get("text", ""), [c for c in request.form.get("checklist", "").split(",") if c]
        f = request.files.get("file")
    else:
        b = request.get_json(silent=True) or {}
        text, checklist, f = b.get("text", ""), b.get("checklist", []), None
    try:
        from_text = reqmod.from_text(text)
        from_file = reqmod.from_file(f.read().decode("utf-8", "replace"), f.filename or "", len(from_text) + 1) if f and f.filename else []
    except Exception as e:
        return jsonify(error=f"Couldn't read the file: {e}"), 400
    reqs = reqmod.combine(from_text, from_file, reqmod.from_checklist(checklist))
    return jsonify(requirements=reqs, plan=reqmod.plan(reqs))


def _clean_reqs(items):
    good = []
    for r in items or []:
        if not isinstance(r, dict) or r.get("kind") not in ("checks", "scenario", "scope", "unknown"):
            continue
        if r["kind"] == "checks":
            r["rules"] = [x for x in r.get("rules", []) if x in R]
        if r["kind"] == "scenario":
            r["steps"] = [st for st in r.get("steps", []) if st.get("action") in reqmod.ACTIONS][:30]
        good.append(r)
    return good[:100]


@app.post("/api/scans")
@auth.require("qa", "dev", "admin")
def start_scan():
    b = request.get_json(silent=True) or {}
    url = (b.get("url") or "").strip()
    if not url:
        return jsonify(error="Enter the website address to scan."), 400
    running = db.q("SELECT COUNT(*) n FROM scans WHERE status='running'", one=True)["n"]
    if running >= 2:
        return jsonify(error="Two scans are already running. Wait for one to finish."), 429
    settings = {k: b.get(k) for k in ("include", "exclude", "max_pages", "respect_robots", "login_url", "username", "password",
                                      "user_selector", "pass_selector", "submit_selector") if b.get(k) not in (None, "")}
    settings.setdefault("respect_robots", True)
    settings["started_by"] = request.user["name"]
    reqs = _clean_reqs(b.get("requirements"))
    if reqs:
        settings["requirements"] = reqs
    sid = scanner.start(url, b.get("mode", "both"), b.get("depth", "standard"), settings)
    return jsonify(id=sid), 202


@app.get("/api/scans")
@auth.require()
def list_scans():
    return jsonify(views.scans())


@app.get("/api/scans/<sid>")
@auth.require()
def get_scan(sid):
    s = scan_or_404(sid)
    s["settings"] = {k: v for k, v in (s["settings"] or {}).items() if k != "password"}
    s["previous"] = views.previous(sid)
    s["requirements"] = verdicts.summary(sid) if (s["settings"] or {}).get("requirements") else None
    return jsonify(s)


@app.delete("/api/scans/<sid>")
@auth.require("admin")
def delete_scan(sid):
    s = scan_or_404(sid)
    if s["status"] == "running":
        return jsonify(error="This scan is still running."), 409
    db.delete_scan(sid)
    import shutil
    shutil.rmtree(db.DATA / "scans" / sid, ignore_errors=True)
    return jsonify(deleted=sid)


@app.get("/api/scans/<sid>/requirements")
@auth.require()
def scan_requirements(sid):
    scan_or_404(sid)
    return jsonify(summary=verdicts.summary(sid), requirements=verdicts.listing(sid))


@app.get("/api/scans/<sid>/requirements-report")
@auth.require()
def requirements_report_html(sid):
    scan_or_404(sid)
    return req_report.build(sid)


@app.get("/api/scans/<sid>/requirements-report.pdf")
@auth.require()
def requirements_report_pdf(sid):
    s = scan_or_404(sid)
    out = db.DATA / "scans" / sid / "requirements-report.pdf"
    req_report.pdf(sid, out)
    return send_file(out, as_attachment=True, download_name=f"requirements-{s['host'].replace(':', '_')}-{sid}.pdf")


@app.get("/api/scans/<sid>/pages")
@auth.require()
def pages(sid):
    scan_or_404(sid)
    return jsonify(views.pages(sid))


@app.get("/api/scans/<sid>/pages/<int:pid>")
@auth.require()
def page(sid, pid):
    scan_or_404(sid)
    p = views.page(sid, pid)
    return (jsonify(p), 200) if p else (jsonify(error="Page not found"), 404)


@app.get("/api/scans/<sid>/issues")
@auth.require()
def issues(sid):
    scan_or_404(sid)
    return jsonify(views.issues(sid))


@app.get("/api/scans/<sid>/trend")
@auth.require()
def trend(sid):
    scan_or_404(sid)
    return jsonify(views.trend(sid))


@app.get("/api/scans/<sid>/compare/<other>")
@auth.require()
def compare(sid, other):
    scan_or_404(sid)
    scan_or_404(other)
    return jsonify(views.compare(sid, other))


@app.get("/api/scans/<sid>/report")
@auth.require()
def report_html(sid):
    scan_or_404(sid)
    return report.build(sid)


@app.get("/api/scans/<sid>/report.pdf")
@auth.require()
def report_pdf(sid):
    s = scan_or_404(sid)
    out = db.DATA / "scans" / sid / "report.pdf"
    report.pdf(sid, out)
    return send_file(out, as_attachment=True, download_name=f"validex-{s['host'].replace(':', '_')}-{sid}.pdf")


@app.get("/api/scans/<sid>/tests.py")
@auth.require()
def tests_py(sid):
    s = scan_or_404(sid)
    name = "test_" + re.sub(r"\W", "_", s["host"]) + ".py"
    return Response(codegen.generate(sid), mimetype="text/x-python",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/shots/<sid>/<path:name>")
def shots(sid, name):
    if not SAFE.match(sid) or not auth.current():
        abort(404)
    return send_from_directory(db.DATA / "scans" / sid, name)


# ---------------- login and users
@app.get("/api/auth/state")
def auth_state():
    return jsonify(setup_needed=not auth.has_users(), user=auth.current(), roles=auth.ROLES)


@app.post("/api/auth/setup")
def auth_setup():
    """First run only: creates the admin, and optionally demo QA and developer accounts."""
    if auth.has_users():
        return jsonify(error="Setup is already done. Log in instead."), 400
    if not WEB_SETUP:
        return jsonify(error="Setup from the web is turned off here. Set the ADMIN_PASSWORD secret on the server and restart it."), 403
    if request.headers.get("X-Requested-With") != "QuickCheck":
        return jsonify(error="Request blocked: missing app header."), 400
    b = request.get_json(silent=True) or {}
    try:
        admin = auth.create_user(b.get("username"), b.get("name"), "admin", b.get("password"))
        if b.get("demo_accounts"):
            auth.create_user("qa", "Quality Analyst (demo)", "qa", "qa12345")
            auth.create_user("dev", "Developer (demo)", "dev", "dev12345")
    except ValueError as e:
        return jsonify(error=str(e)), 400
    auth.login(b.get("username"), b.get("password"))
    return jsonify(user=admin)


@app.post("/api/auth/login")
def auth_login():
    if request.headers.get("X-Requested-With") != "QuickCheck":
        return jsonify(error="Request blocked: missing app header."), 400
    b = request.get_json(silent=True) or {}
    u = auth.login(b.get("username"), b.get("password"))
    return (jsonify(user=u), 200) if u else (jsonify(error="Wrong username or password, or the account is turned off."), 401)


@app.post("/api/auth/logout")
def auth_logout():
    from flask import session
    session.clear()
    return jsonify(ok=True)


@app.get("/api/me")
@auth.require()
def me():
    return jsonify(user=request.user, roles=auth.ROLES, stats=bugs.stats(request.user))


@app.get("/api/users")
@auth.require()
def list_users():
    us = auth.users()
    if request.user["role"] != "admin":         # others only need names for assigning
        us = [{k: u[k] for k in ("id", "name", "role", "active")} for u in us]
    return jsonify(us)


@app.post("/api/users")
@auth.require("admin")
def add_user():
    b = request.get_json(silent=True) or {}
    try:
        return jsonify(auth.create_user(b.get("username"), b.get("name"), b.get("role"), b.get("password"))), 201
    except ValueError as e:
        return jsonify(error=str(e)), 400


@app.put("/api/users/<int:uid>")
@auth.require("admin")
def edit_user(uid):
    b = request.get_json(silent=True) or {}
    try:
        return jsonify(auth.update_user(uid, **{k: b[k] for k in ("name", "role", "password", "active") if k in b}))
    except ValueError as e:
        return jsonify(error=str(e)), 400


# ---------------- bugs
def _bug_call(fn, *a, **kw):
    try:
        return jsonify(fn(*a, **kw))
    except bugs.Denied as e:
        return jsonify(error=str(e)), 403
    except ValueError as e:
        return jsonify(error=str(e)), 400


@app.get("/api/bugs")
@auth.require()
def list_bugs():
    a = request.args
    assignee = request.user["id"] if a.get("mine") else a.get("assignee")
    return jsonify(bugs.listing(a.get("status"), a.get("severity"), assignee, a.get("q"), a.get("scan")))


@app.post("/api/bugs")
@auth.require("qa", "admin")
def new_bug():
    data = dict(request.form) if request.form else (request.get_json(silent=True) or {})
    if request.form:
        data["scan_images"] = request.form.getlist("scan_images")
    resp = _bug_call(bugs.create, request.user, data, request.files.getlist("files"))
    tc = str(data.get("testcase_id") or "")
    if tc.isdigit() and resp.status_code == 200:
        db.x("UPDATE test_cases SET bug_id=? WHERE id=?", (resp.get_json()["id"], int(tc)))
    return resp


@app.get("/api/bugs/stats")
@auth.require()
def bug_stats():
    return jsonify(bugs.stats(request.user))


@app.get("/api/bugs/existing")
@auth.require()
def bug_existing():
    r = bugs.existing_for(request.args.get("scan"), request.args.get("rule"), request.args.get("page"))
    return jsonify(r)


@app.get("/api/bugs/<int:bid>")
@auth.require()
def get_bug(bid):
    b = bugs.get(bid)
    if b:
        b["retest"] = bugs.RETESTS.get(bid)
    return (jsonify(b), 200) if b else (jsonify(error="Bug not found"), 404)


@app.post("/api/bugs/<int:bid>/<action>")
@auth.require()
def bug_action(bid, action):
    if action == "retest":
        return _bug_call(bugs.retest, request.user, bid)
    f = request.form
    fields = {k: f.get(k) for k in ("title", "description", "steps", "expected", "actual", "severity", "page_url") if k in f}
    return _bug_call(bugs.act, request.user, bid, action, f.get("text", ""), request.files.getlist("files"), f.get("assignee_id"), fields)


@app.delete("/api/bugs/<int:bid>")
@auth.require("admin")
def delete_bug(bid):
    return _bug_call(lambda: (bugs.delete(request.user, bid), {"deleted": bid})[1])


@app.get("/uploads/<int:bid>/<path:name>")
def uploads(bid, name):
    if not auth.current():
        abort(404)
    return send_from_directory(bugs.UPLOADS / str(bid), name)


@app.get("/api/bug-report")
@auth.require()
def bug_report_html():
    return bug_report.build()


@app.get("/api/bug-report.pdf")
@auth.require()
def bug_report_pdf():
    out = db.DATA / "bug-report.pdf"
    bug_report.pdf(out)
    return send_file(out, as_attachment=True, download_name="bug-report.pdf")


# ---------------- white box: uploaded code
def _call(fn, *a, **kw):
    try:
        return jsonify(fn(*a, **kw))
    except (bugs.Denied, testcases.Denied) as e:
        return jsonify(error=str(e)), 403
    except (ValueError, SyntaxError) as e:
        return jsonify(error=str(e)), 400


@app.get("/api/code")
@auth.require()
def code_list():
    return jsonify(whitebox.listing())


@app.post("/api/code")
@auth.require("dev", "admin")
def code_upload():
    if request.form.get("demo"):
        which = request.form["demo"]
        return _call(whitebox.demo, request.user, "library" if which == "1" else which)
    if request.form.get("path"):
        return _call(whitebox.link, request.user, request.form["path"], request.form.get("name", ""))
    f = request.files.get("file")
    if not f:
        return jsonify(error="Choose a .zip, .py, .js or .html file to upload."), 400
    return _call(whitebox.upload, request.user, f, request.form.get("name", ""))


@app.get("/api/practice/<name>.zip")
@auth.require()
def practice_zip(name):
    """The practice code sets as a zip, to read the answer key or practise uploading code."""
    if name not in whitebox.PRACTICE:
        abort(404)
    import io, zipfile
    folder, title, _ = whitebox.PRACTICE[name]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f"{folder.name}/{f.relative_to(folder).as_posix()}")
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name=f"validex-practice-{name}.zip")


@app.get("/api/code/<int:cid>")
@auth.require("dev", "admin")
def code_get(cid):
    c = whitebox.get(cid)
    return (jsonify(c), 200) if c else (jsonify(error="Code upload not found"), 404)


@app.delete("/api/code/<int:cid>")
@auth.require("dev", "admin")
def code_delete(cid):
    whitebox.delete(cid)
    return jsonify(deleted=cid)


@app.post("/api/code/<int:cid>/reanalyse")
@auth.require("dev", "admin")
def code_reanalyse(cid):
    return _call(whitebox.reanalyse, cid)


@app.post("/api/code/<int:cid>/api-test")
@auth.require("dev", "admin")
def code_api_test(cid):
    cb = whitebox.get(cid)
    if not cb:
        abort(404)
    base = (request.get_json(silent=True) or {}).get("base_url") or request.host_url.rstrip("/")
    return _call(apitest.test_api, cb, base)


@app.get("/api/code/<int:cid>/coverage")
@auth.require("dev", "admin")
def code_route_coverage(cid):
    cb = whitebox.get(cid)
    if not cb:
        abort(404)
    return _call(apitest.route_coverage, cb, request.args.get("scan"))


@app.get("/api/code/<int:cid>/source")
@auth.require("dev", "admin")
def code_source(cid):
    return _call(lambda: {"path": request.args.get("path", ""), "text": whitebox.source(cid, request.args.get("path", ""))})


@app.get("/api/code/<int:cid>/function")
@auth.require("dev", "admin")
def code_function(cid):
    return _call(whitebox.function, cid, request.args.get("id", ""))


@app.get("/api/code/<int:cid>/suggest")
@auth.require("dev", "admin")
def code_suggest(cid):
    return _call(whitebox.suggest, cid, request.args.get("id", ""))


@app.post("/api/code/<int:cid>/try")
@auth.require("dev", "admin")
def code_try(cid):
    """Runs a function with inputs straight away (nothing saved): the quick 'try it' table."""
    b = request.get_json(silent=True) or {}
    cases = [{"key": i, "inputs": c.get("inputs", ""), "expected": c.get("expected", "")} for i, c in enumerate(b.get("cases", [])[:60])]
    return _call(whitebox.run_cases, cid, b.get("function", ""), cases)


@app.post("/api/code/<int:cid>/pytest")
@auth.require("dev", "admin")
def code_pytest(cid):
    """Runs pytest code written in Code mode (nothing saved)."""
    b = request.get_json(silent=True) or {}
    return _call(whitebox.run_pytest, cid, b.get("script", ""), b.get("base_url", ""))


# ---------------- test cases
@app.get("/api/testcases")
@auth.require()
def tc_list():
    a = request.args
    kind = "blackbox" if request.user["role"] == "qa" else a.get("type")    # testers work from the website only
    return jsonify(testcases.listing(kind, a.get("status"), a.get("q"), a.get("codebase")))


@app.get("/api/dashboard")
@auth.require()
def dashboard_data():
    return jsonify(quality.data(request.args.get("site"), _practice_base()))


def _practice_base():
    """Where black-box test cases without their own address run: the practice site."""
    return request.host_url.rstrip("/") + "/demo/"


@app.get("/api/testcases/stats")
@auth.require()
def tc_stats():
    return jsonify(testcases.stats())


@app.post("/api/testcases")
@auth.require()
def tc_create():
    return _call(testcases.create, request.user, request.get_json(silent=True) or {})


@app.post("/api/testcases/bulk")
@auth.require()
def tc_bulk():
    b = request.get_json(silent=True) or {}
    out, problems = [], []
    for c in b.get("cases", [])[:100]:
        try:
            out.append(testcases.create(request.user, c))
        except testcases.Denied as e:
            return jsonify(error=str(e)), 403
        except ValueError as e:
            problems.append(str(e))
    return jsonify(created=out, problems=problems)


@app.post("/api/testcases/import")
@auth.require()
def tc_import():
    f = request.files.get("file")
    if not f:
        return jsonify(error="Choose a .csv, .json or .txt file."), 400
    content = f.read().decode("utf-8", errors="replace")
    return _call(testcases.import_file, request.user, content, f.filename,
                 {"codebase_id": request.form.get("codebase_id"), "base_url": request.form.get("base_url", "")})


@app.post("/api/testcases/run")
@auth.require()
def tc_run():
    b = request.get_json(silent=True) or {}
    ids = [int(i) for i in b.get("ids", []) if str(i).isdigit()][:100]
    site = (b.get("base_url") or "").strip()        # the start wizard sends the address the user typed
    return _call(testcases.run, request.user, ids, request.host_url.rstrip("/") + "/demo/", site)


@app.get("/api/testcases/<int:tid>")
@auth.require()
def tc_get(tid):
    c = testcases.get(tid)
    return (jsonify(c), 200) if c else (jsonify(error="Test case not found"), 404)


@app.put("/api/testcases/<int:tid>")
@auth.require()
def tc_update(tid):
    return _call(testcases.update, request.user, tid, request.get_json(silent=True) or {})


@app.delete("/api/testcases/<int:tid>")
@auth.require()
def tc_delete(tid):
    return _call(lambda: (testcases.delete(request.user, tid), {"deleted": tid})[1])


@app.get("/api/testcases/<int:tid>/code")
@auth.require()
def tc_code(tid):
    c = testcases.get(tid)
    if not c:
        abort(404)
    return jsonify(code=testcases.to_code(c), filename=f"test_{c['code'].lower().replace('-', '_')}.py")


@app.get("/testruns/<path:name>")
def testrun_shots(name):
    if not auth.current():
        abort(404)
    return send_from_directory(db.DATA / "testruns", name)


@app.get("/api/testcase-report")
@auth.require()
def tc_report_html():
    return testcase_report.build()


@app.get("/api/testcase-report.pdf")
@auth.require()
def tc_report_pdf():
    out = db.DATA / "testcase-report.pdf"
    testcase_report.pdf(out)
    return send_file(out, as_attachment=True, download_name="validex-test-case-report.pdf")


@app.get("/api/summary-report")
@auth.require()
def summary_report_html():
    return summary_report.build(request.args.get("site"), _practice_base())


@app.get("/api/summary-report.pdf")
@auth.require()
def summary_report_pdf():
    site = request.args.get("site")
    out = db.DATA / "summary-report.pdf"
    summary_report.pdf(out, site, _practice_base())
    label = "".join(ch if ch.isalnum() else "-" for ch in site).strip("-") if site else "all-websites"
    return send_file(out, as_attachment=True, download_name=f"validex-summary-{label}-{datetime.now():%Y-%m-%d}.pdf")


@app.get("/api/code/<int:cid>/report")
@auth.require()
def code_report_html(cid):
    if not whitebox.get(cid):
        abort(404)
    return code_report.build(cid)


@app.get("/api/code/<int:cid>/report.pdf")
@auth.require()
def code_report_pdf(cid):
    cb = whitebox.get(cid)
    if not cb:
        abort(404)
    out = db.DATA / "code" / f"report-{cid}.pdf"
    out.parent.mkdir(exist_ok=True)
    code_report.pdf(cid, out)
    safe = "".join(ch if ch.isalnum() else "-" for ch in cb["name"]).strip("-")[:40] or "code"
    return send_file(out, as_attachment=True, download_name=f"validex-code-{safe}-{cid}.pdf")


# ---------------- practice web app with deliberate bugs (demo_code/), served at /demo
# The same folder is the practice code for white-box testing, so one app is tested both ways.
def _load_demo():
    import importlib.util
    import sys
    folder = os.path.join(ROOT, "demo_code")
    if folder not in sys.path:
        sys.path.append(folder)          # appended, so the demo's modules never shadow Validex's own
    spec = importlib.util.spec_from_file_location("validex_demo_webapp", os.path.join(folder, "webapp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.bp


app.register_blueprint(_load_demo(), url_prefix="/demo")


def _also_listen_on_ipv6_loopback(port):
    """Answer on ::1 as well as 127.0.0.1, both loopback only.

    "localhost" can resolve to ::1 first (Windows does this). Browsers fall back to 127.0.0.1 at once,
    but Python's requests waits about 2 seconds per call before it does. Scans and API tests make
    many such calls to the practice site, so without this every one of them is slow.
    """
    import threading
    from werkzeug.serving import make_server
    try:
        srv = make_server("::1", port, app, threaded=True)
    except OSError:
        return              # no IPv6 on this machine, or the port is taken there: 127.0.0.1 still works
    threading.Thread(target=srv.serve_forever, daemon=True).start()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    host = os.environ.get("HOST", "127.0.0.1")
    db.x("UPDATE scans SET status='error', error='Stopped: the server was restarted during the scan' WHERE status='running'")
    print(f"\n  Validex dashboard:         http://localhost:{port}\n  Practice site:             http://localhost:{port}/demo\n")
    if not auth.has_users():
        print("  First run: open the dashboard to create the admin account.\n" if WEB_SETUP else
              "  No users and web setup is off: set ADMIN_PASSWORD and restart.\n")
    if host in ("127.0.0.1", "localhost"):
        _also_listen_on_ipv6_loopback(port)
    app.run(host=host, port=port, threaded=True)
