"""
Greenfield School Library: the practice web app for Validex.

The same code is tested two ways:
  black box  Validex serves it at http://localhost:8080/demo and scans / runs step tests on it
  white box  White box → "Use the practice code" analyses this folder and tests its functions

Run it on its own:  python webapp.py   ->  http://localhost:5000/demo/
Deliberate bugs are listed in README.md in this folder.
"""
import os

from flask import Blueprint, Flask, Response, jsonify, request, send_from_directory

from library import BOOKS, apply_discount, calculate_fine, can_borrow, check_login, grade_member, search_books

PAGES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages")
bp = Blueprint("library_site", __name__)
MEMBERS = {1: {"name": "Ayesha", "points": 1200}, 2: {"name": "Bilal", "points": 450}, 3: {"name": "Sara", "points": 90}}


# ------------------------------------------------------------------ JSON API
@bp.get("/api/books")
def api_books():
    """Search the catalogue: /api/books?q=sea"""
    return jsonify(results=search_books(BOOKS, request.args.get("q", "")))


@bp.get("/api/fine")
def api_fine():
    """Fine for a late book: /api/fine?days=3&type=student
    Deliberate bug: days=abc crashes with a 500 instead of returning a 400."""
    days = int(request.args.get("days", 0))
    return jsonify(days=days, fine=calculate_fine(days, request.args.get("type", "student")))


@bp.get("/api/borrow")
def api_borrow():
    """Can this member borrow another book? /api/borrow?age=15&books=5"""
    try:
        age, books = int(request.args["age"]), int(request.args["books"])
    except (KeyError, ValueError):
        return jsonify(error="age and books must be whole numbers"), 400
    return jsonify(allowed=can_borrow(age, books))


@bp.get("/api/members/<int:member_id>")
def api_member(member_id):
    """Membership level for a member id."""
    m = MEMBERS.get(member_id)
    if not m:
        return jsonify(error="No such member"), 404
    return jsonify(name=m["name"], points=m["points"], level=grade_member(m["points"]))


@bp.get("/api/price")
def api_price():
    """Price after a discount: /api/price?price=500&percent=10"""
    try:
        return jsonify(price=apply_discount(float(request.args.get("price", 0)), float(request.args.get("percent", 0))))
    except ValueError as e:
        return jsonify(error=str(e)), 400


@bp.post("/api/login")
def api_login():
    """Member login used by the login page."""
    data = request.get_json(silent=True) or request.form
    ok = check_login(data.get("user", ""), data.get("pass", ""))
    return jsonify(ok=ok, message="Welcome back, student!" if ok else "Wrong username or password"), (200 if ok else 401)


@bp.get("/api/health")
def api_health():
    """Health check for monitoring."""
    return jsonify(status="ok")


@bp.post("/subscribe")
def subscribe():
    """Newsletter sign-up form on the search page."""
    email = (request.form.get("email") or "").strip()
    if "@" not in email:
        return Response("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Subscribe</title></head>"
                        "<body><p>Please enter a valid email address.</p><a href=\"/demo/search\">Back</a></body></html>", status=400)
    return Response("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Subscribed</title></head>"
                    "<body><h1>Thank you</h1><p>We'll email new arrivals to you.</p><a href=\"/demo/search\">Back to search</a></body></html>")


# ------------------------------------------------------------------ pages
@bp.get("/sitemap.xml")
def sitemap():
    """sitemap.xml with absolute links."""
    xml = open(os.path.join(PAGES, "sitemap.xml"), encoding="utf-8").read()
    return Response(xml.replace("<loc>/", f"<loc>{request.host_url.rstrip('/')}/"), mimetype="application/xml")


@bp.get("/static/<path:name>")
def static_file(name):
    """Scripts used by the pages."""
    return send_from_directory(os.path.join(os.path.dirname(PAGES), "static"), name)


@bp.get("/")
@bp.get("/<path:name>")
def page(name="index.html"):
    """Serves the HTML pages: /about -> pages/about.html"""
    if "." not in name.rsplit("/", 1)[-1]:
        name = name.rstrip("/") + ".html"
    return send_from_directory(PAGES, name)


def create_app():
    """Stand-alone app with the site under /demo."""
    app = Flask(__name__)
    app.register_blueprint(bp, url_prefix="/demo")
    return app


if __name__ == "__main__":
    create_app().run(port=5000, debug=True)
