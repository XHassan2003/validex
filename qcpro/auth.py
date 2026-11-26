"""
Users, login and roles.

Roles
  admin  manage users, do everything
  qa     run scans, report bugs, assign, close and reopen bugs, re-test
  dev    see bugs, mark them in progress / fixed with a comment and uploads

Passwords are stored as salted PBKDF2 hashes, never in plain text.
"""
import secrets
from datetime import datetime
from functools import wraps

from flask import jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from . import db

ROLES = {"admin": "Admin", "qa": "Tester", "dev": "Developer"}

db._conn.executescript("""
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE COLLATE NOCASE, name TEXT, role TEXT,
  pw_hash TEXT, active INTEGER DEFAULT 1, created TEXT, last_login TEXT
);
""")


def secret_key():
    f = db.DATA / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_hex(32), encoding="utf-8")
    return f.read_text(encoding="utf-8").strip()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def public(u):
    return u and {k: u[k] for k in ("id", "username", "name", "role", "active", "created", "last_login")}


def has_users():
    return db.q("SELECT COUNT(*) n FROM users", one=True)["n"] > 0


def create_user(username, name, role, password):
    username = (username or "").strip()
    if not username or not password:
        raise ValueError("Username and password are required.")
    if role not in ROLES:
        raise ValueError("Role must be admin, qa or dev.")
    if len(password) < 6:
        raise ValueError("Passwords need at least 6 characters.")
    if db.q("SELECT id FROM users WHERE username=?", (username,), one=True):
        raise ValueError(f"The username “{username}” is already taken.")
    uid = db.x("INSERT INTO users (username,name,role,pw_hash,active,created) VALUES (?,?,?,?,1,?)",
               (username, (name or username).strip(), role, generate_password_hash(password, method="pbkdf2:sha256"), now()))
    return public(db.q("SELECT * FROM users WHERE id=?", (uid,), one=True))


def update_user(uid, **f):
    u = db.q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not u:
        raise ValueError("User not found.")
    if "role" in f and f["role"] not in ROLES:
        raise ValueError("Role must be admin, qa or dev.")
    if u["role"] == "admin" and (f.get("role", "admin") != "admin" or f.get("active", 1) in (0, False)):
        others = db.q("SELECT COUNT(*) n FROM users WHERE role='admin' AND active=1 AND id<>?", (uid,), one=True)["n"]
        if not others:
            raise ValueError("There must always be at least one active admin.")
    if f.get("password"):
        if len(f["password"]) < 6:
            raise ValueError("Passwords need at least 6 characters.")
        db.x("UPDATE users SET pw_hash=? WHERE id=?", (generate_password_hash(f["password"], method="pbkdf2:sha256"), uid))
    for k in ("name", "role"):
        if f.get(k):
            db.x(f"UPDATE users SET {k}=? WHERE id=?", (f[k].strip(), uid))
    if "active" in f:
        db.x("UPDATE users SET active=? WHERE id=?", (1 if f["active"] else 0, uid))
    return public(db.q("SELECT * FROM users WHERE id=?", (uid,), one=True))


def users():
    return [public(u) for u in db.q("SELECT * FROM users ORDER BY role, name")]


def login(username, password):
    u = db.q("SELECT * FROM users WHERE username=?", ((username or "").strip(),), one=True)
    if not u or not u["active"] or not check_password_hash(u["pw_hash"], password or ""):
        return None
    db.x("UPDATE users SET last_login=? WHERE id=?", (now(), u["id"]))
    session.clear()
    session["uid"] = u["id"]
    session.permanent = True
    return public(u)


def current():
    uid = session.get("uid")
    if not uid:
        return None
    u = db.q("SELECT * FROM users WHERE id=? AND active=1", (uid,), one=True)
    return public(u)


def require(*roles):
    """@require() = any logged-in user; @require("qa", "admin") = only those roles."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            u = current()
            if not u:
                return jsonify(error="Please log in."), 401
            if roles and u["role"] not in roles:
                return jsonify(error=f"Only {' or '.join(ROLES[r] for r in roles)} users can do this."), 403
            # simple CSRF protection: changes must come from our own pages (JSON or same-origin form uploads)
            if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.headers.get("X-Requested-With") != "QuickCheck":
                return jsonify(error="Request blocked: missing app header."), 400
            request.user = u
            return fn(*a, **kw)
        return wrapper
    return deco
