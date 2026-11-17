"""
QuickCheck Pro - whole-website UI and functional testing with a dashboard.

    python app.py      -> http://localhost:8080   (PORT=xxxx to change)
"""
import os
import re

from datetime import timedelta

from flask import Flask, Response, abort, jsonify, redirect, request, send_file, send_from_directory

from qcpro import auth, bug_report, bugs, codegen, db, report, req_report, scanner, verdicts, views
from qcpro import requirements as reqmod
from qcpro.rules import CATEGORY_LABEL, R

ROOT = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
app.json.sort_keys = False
app.secret_key = auth.secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                  MAX_CONTENT_LENGTH=25 * 1024 * 1024)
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
@auth.require("qa", "admin")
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
    return send_file(out, as_attachment=True, download_name=f"quickcheck-{s['host'].replace(':', '_')}-{sid}.pdf")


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
    return _bug_call(bugs.create, request.user, data, request.files.getlist("files"))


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


# ---------------- practice website with deliberate bugs, served at /demo
@app.get("/demo/sitemap.xml")
def demo_sitemap():
    xml = open(os.path.join(ROOT, "demo_site", "sitemap.xml"), encoding="utf-8").read()
    return Response(xml.replace("<loc>/", f"<loc>{request.host_url.rstrip('/')}/"), mimetype="application/xml")


@app.get("/demo/")
@app.get("/demo/<path:name>")
def practice(name="index.html"):
    if "." not in name.rsplit("/", 1)[-1]:
        name = name.rstrip("/") + ".html"
    return send_from_directory(os.path.join(ROOT, "demo_site"), name)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    db.x("UPDATE scans SET status='error', error='Stopped: the server was restarted during the scan' WHERE status='running'")
    print(f"\n  QuickCheck Pro dashboard:  http://localhost:{port}\n  Practice site:             http://localhost:{port}/demo\n")
    if not auth.has_users():
        print("  First run: open the dashboard to create the admin account.\n")
    app.run(host="127.0.0.1", port=port, threaded=True)
