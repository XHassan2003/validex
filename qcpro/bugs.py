"""
Bug life cycle

    new ──assign──▶ assigned ──dev──▶ in_progress ──dev──▶ fixed ──QA──▶ closed
                        ▲                                    │            │
                        └──────────── reopened ◀──────QA─────┴────────────┘

Who can do what
  QA / admin : report, edit, assign, close, reopen, re-test
  Dev        : start work and mark fixed (with a comment) on bugs assigned to them
  everyone   : view, comment, upload attachments
Every change is recorded in bug_events, so each bug has a full history.
"""
import json
import shutil
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from werkzeug.utils import secure_filename

from . import db
from .rules import SEVERITIES, info

STATUSES = ["new", "assigned", "in_progress", "fixed", "reopened", "closed"]
STATUS_LABEL = {"new": "New", "assigned": "Assigned", "in_progress": "In progress", "fixed": "Fixed (awaiting tester)",
                "reopened": "Reopened", "closed": "Closed"}
OPEN = ("new", "assigned", "in_progress", "reopened")
UPLOADS = db.DATA / "uploads"
UPLOADS.mkdir(exist_ok=True)
ALLOWED = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".txt", ".log", ".md", ".csv", ".json", ".patch", ".diff", ".zip", ".html"}

db._conn.executescript("""
CREATE TABLE IF NOT EXISTS bugs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, description TEXT, steps TEXT, expected TEXT, actual TEXT,
  severity TEXT, status TEXT, page_url TEXT, rule TEXT, selector TEXT, snippet TEXT, scan_id TEXT, source TEXT,
  reporter_id INTEGER, assignee_id INTEGER, created TEXT, updated TEXT, fixed_at TEXT, closed_at TEXT, reopen_count INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bug_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, bug_id INTEGER, user_id INTEGER, kind TEXT, from_status TEXT, to_status TEXT,
  text TEXT, files TEXT, created TEXT
);
CREATE INDEX IF NOT EXISTS ix_bug_events ON bug_events(bug_id);
""")


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Denied(Exception):
    pass


def _event(bug_id, user_id, kind, text="", frm=None, to=None, files=None):
    db.x("INSERT INTO bug_events (bug_id,user_id,kind,from_status,to_status,text,files,created) VALUES (?,?,?,?,?,?,?,?)",
         (bug_id, user_id, kind, frm, to, text, json.dumps(files or []), now()))
    db.x("UPDATE bugs SET updated=? WHERE id=?", (now(), bug_id))


def save_files(bug_id, files):
    """Saves uploaded files to data/uploads/<bug>/ and returns [{name, path, image}]."""
    out = []
    d = UPLOADS / str(bug_id)
    d.mkdir(parents=True, exist_ok=True)
    for f in files:
        if not f or not f.filename:
            continue
        name = secure_filename(f.filename) or "file"
        ext = Path(name).suffix.lower()
        if ext not in ALLOWED:
            raise ValueError(f"{f.filename}: this file type isn't allowed ({', '.join(sorted(ALLOWED))})")
        stem, k = Path(name).stem, 1
        while (d / name).exists():
            name, k = f"{stem}-{k}{ext}", k + 1
        f.save(d / name)
        out.append({"name": name, "path": f"{bug_id}/{name}", "image": ext in {".png", ".jpg", ".jpeg", ".gif", ".webp"}})
    return out


def attach_scan_image(bug_id, scan_id, filename):
    """Copies a scan screenshot (element crop / page shot) onto the bug as evidence."""
    src = db.DATA / "scans" / scan_id / filename
    if not src.exists():
        return None
    d = UPLOADS / str(bug_id)
    d.mkdir(parents=True, exist_ok=True)
    name = f"{scan_id}_{filename}"          # scan id keeps files from different scans apart
    shutil.copy(src, d / name)
    return {"name": name, "path": f"{bug_id}/{name}", "image": True}


# ------------------------------------------------------------------ create / read
def create(user, data, files=()):
    if user["role"] not in ("qa", "admin"):
        raise Denied("Only Tester or Admin users can report bugs.")
    title = (data.get("title") or "").strip()
    if not title:
        raise ValueError("Give the bug a title.")
    sev = data.get("severity") if data.get("severity") in SEVERITIES else "moderate"
    assignee = int(data["assignee_id"]) if str(data.get("assignee_id") or "").isdigit() else None
    if assignee and not db.q("SELECT id FROM users WHERE id=? AND role IN ('dev','admin') AND active=1", (assignee,), one=True):
        raise ValueError("Bugs can only be assigned to an active developer or admin.")
    status = "assigned" if assignee else "new"
    bid = db.x("""INSERT INTO bugs (title,description,steps,expected,actual,severity,status,page_url,rule,selector,snippet,scan_id,source,
                  reporter_id,assignee_id,created,updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (title, data.get("description", ""), data.get("steps", ""), data.get("expected", ""), data.get("actual", ""), sev, status,
                data.get("page_url", ""), data.get("rule", ""), data.get("selector", ""), data.get("snippet", ""), data.get("scan_id", ""),
                data.get("source", "manual"), user["id"], assignee, now(), now()))
    saved = save_files(bid, files)
    for img in data.get("scan_images") or []:
        if data.get("scan_id") and img:
            a = attach_scan_image(bid, data["scan_id"], img)
            if a:
                saved.append(a)
    _event(bid, user["id"], "created", "Bug reported", None, "new", saved)
    if assignee:
        _event(bid, user["id"], "assigned", "", "new", "assigned")
    return get(bid)


def _with_names(rows):
    names = {u["id"]: u["name"] for u in db.q("SELECT id, name FROM users")}
    for r in rows:
        r["reporter"] = names.get(r["reporter_id"])
        r["assignee"] = names.get(r["assignee_id"])
        r["status_label"] = STATUS_LABEL.get(r["status"], r["status"])
        r["rule_title"] = info(r["rule"])["title"] if r.get("rule") else ""
        r["path"] = urlparse(r["page_url"]).path if r.get("page_url") else ""
    return rows


def get(bid):
    b = db.q("SELECT * FROM bugs WHERE id=?", (bid,), one=True)
    if not b:
        return None
    b = _with_names([b])[0]
    names = {u["id"]: (u["name"], u["role"]) for u in db.q("SELECT id, name, role FROM users")}
    ev = db.q("SELECT * FROM bug_events WHERE bug_id=? ORDER BY id", (bid,))
    for e in ev:
        e["files"] = json.loads(e["files"] or "[]")
        e["user"], e["user_role"] = names.get(e["user_id"], ("Someone", ""))
    b["events"] = ev
    b["files"] = [f for e in ev for f in e["files"]]
    return b


def listing(status=None, severity=None, assignee=None, q=None, scan_id=None):
    sql, args = "SELECT * FROM bugs WHERE 1=1", []
    if status == "open":
        sql += f" AND status IN ({','.join('?' * len(OPEN))})"
        args += OPEN
    elif status:
        sql += " AND status=?"
        args.append(status)
    if severity:
        sql += " AND severity=?"
        args.append(severity)
    if assignee:
        sql += " AND assignee_id=?"
        args.append(int(assignee))
    if scan_id:
        sql += " AND scan_id=?"
        args.append(scan_id)
    if q:
        sql += " AND (title LIKE ? OR description LIKE ? OR page_url LIKE ?)"
        args += [f"%{q}%"] * 3
    rows = db.q(sql + " ORDER BY updated DESC", args)
    return _with_names(rows)


def existing_for(scan_id, rule, page_url):
    r = db.q("SELECT id, status FROM bugs WHERE rule=? AND page_url=? AND status<>'closed' ORDER BY id DESC LIMIT 1", (rule, page_url), one=True)
    return r


# ------------------------------------------------------------------ changes
def act(user, bid, action, text="", files=(), assignee_id=None, fields=None):
    b = db.q("SELECT * FROM bugs WHERE id=?", (bid,), one=True)
    if not b:
        raise ValueError("Bug not found.")
    role, st = user["role"], b["status"]
    is_qa = role in ("qa", "admin")
    is_owner = b["assignee_id"] == user["id"] or role == "admin"
    saved = save_files(bid, files) if files else []

    if action == "comment":
        if not text.strip() and not saved:
            raise ValueError("Write a comment or attach a file.")
        _event(bid, user["id"], "comment", text.strip(), files=saved)
    elif action == "assign":
        if not is_qa:
            raise Denied("Only Tester or Admin users can assign bugs.")
        target = db.q("SELECT id, name FROM users WHERE id=? AND role IN ('dev','admin') AND active=1", (int(assignee_id or 0),), one=True)
        if not target:
            raise ValueError("Choose an active developer.")
        new = "assigned" if st == "new" else st
        db.x("UPDATE bugs SET assignee_id=?, status=? WHERE id=?", (target["id"], new, bid))
        _event(bid, user["id"], "assigned", f"Assigned to {target['name']}" + (f": {text.strip()}" if text.strip() else ""), st, new, saved)
    elif action == "start":
        if not is_owner:
            raise Denied("Only the assigned developer can start work on this bug.")
        if st not in ("assigned", "reopened"):
            raise Denied(f"A bug that is “{STATUS_LABEL[st]}” can't be started.")
        db.x("UPDATE bugs SET status='in_progress' WHERE id=?", (bid,))
        _event(bid, user["id"], "status", text.strip(), st, "in_progress", saved)
    elif action == "fixed":
        if not is_owner:
            raise Denied("Only the assigned developer can mark this bug fixed.")
        if st not in ("assigned", "in_progress", "reopened"):
            raise Denied(f"A bug that is “{STATUS_LABEL[st]}” can't be marked fixed.")
        if not text.strip():
            raise ValueError("Say what you fixed: a comment is required when marking a bug fixed.")
        db.x("UPDATE bugs SET status='fixed', fixed_at=? WHERE id=?", (now(), bid))
        _event(bid, user["id"], "status", text.strip(), st, "fixed", saved)
    elif action == "close":
        if not is_qa:
            raise Denied("Only a tester can close bugs, after checking the fix.")
        if st == "closed":
            raise Denied("This bug is already closed.")
        db.x("UPDATE bugs SET status='closed', closed_at=? WHERE id=?", (now(), bid))
        _event(bid, user["id"], "status", text.strip() or "Verified and closed", st, "closed", saved)
    elif action == "reopen":
        if not is_qa:
            raise Denied("Only a tester can reopen bugs.")
        if st not in ("fixed", "closed"):
            raise Denied("Only fixed or closed bugs can be reopened.")
        if not text.strip():
            raise ValueError("Say why you're reopening it: what still fails?")
        db.x("UPDATE bugs SET status='reopened', closed_at=NULL, reopen_count=reopen_count+1 WHERE id=?", (bid,))
        _event(bid, user["id"], "status", text.strip(), st, "reopened", saved)
    elif action == "edit":
        if not is_qa:
            raise Denied("Only Tester or Admin users can edit bug details.")
        allowed = {k: v for k, v in (fields or {}).items() if k in ("title", "description", "steps", "expected", "actual", "severity", "page_url")}
        if "severity" in allowed and allowed["severity"] not in SEVERITIES:
            allowed.pop("severity")
        for k, v in allowed.items():
            db.x(f"UPDATE bugs SET {k}=? WHERE id=?", (v, bid))
        if allowed:
            _event(bid, user["id"], "edited", "Changed " + ", ".join(allowed))
    else:
        raise ValueError("Unknown action.")
    return get(bid)


def delete(user, bid):
    if user["role"] != "admin":
        raise Denied("Only Admin users can delete bugs.")
    db.x("DELETE FROM bug_events WHERE bug_id=?", (bid,))
    db.x("DELETE FROM bugs WHERE id=?", (bid,))
    shutil.rmtree(UPLOADS / str(bid), ignore_errors=True)


# ------------------------------------------------------------------ re-test
RETESTS = {}


def retest(user, bid):
    """Re-runs the bug's check on its page in a one-page focused scan. QA then closes or reopens with that proof."""
    if user["role"] not in ("qa", "admin"):
        raise Denied("Only Tester or Admin users can re-test bugs.")
    b = db.q("SELECT * FROM bugs WHERE id=?", (bid,), one=True)
    if not b or not b["rule"] or not b["page_url"]:
        raise ValueError("Only bugs created from a scan check can be re-tested automatically. Check this one by hand.")
    from .scanner import Scan
    r = info(b["rule"])
    req = [{"id": f"BUG-{bid}", "text": f"Re-test: {r['title']}", "source": "retest", "kind": "checks", "rules": [b["rule"]],
            "paths": [], "hint": None, "limits": {}, "understood": r["title"]}]
    s = Scan(b["page_url"], "both", "quick", {"requirements": req, "max_pages": 1, "retest_of": bid})
    RETESTS[bid] = {"status": "running", "scan_id": s.id}

    def work():
        s.run()
        from . import verdicts
        rows = verdicts.listing(s.id)
        verdict = rows[0]["status"] if rows else "not_tested"
        page = db.q("SELECT shots FROM pages WHERE scan_id=? LIMIT 1", (s.id,), one=True)
        files = []
        shot = (page or {}).get("shots") or {}
        if shot.get("desktop"):
            a = attach_scan_image(bid, s.id, shot["desktop"])
            if a:
                files.append(a)
        ev = (rows[0]["evidence"] if rows else {}) or {}
        detail = {"met": "The check now passes on this page.", "not_met": "The check still fails: " + "; ".join(
            i["detail"] or i["snippet"] or i["title"] for p in ev.get("failing", []) for i in p["issues"][:3])[:400],
                  "not_tested": ev.get("note") or "The check couldn't run on this page."}.get(verdict, verdict)
        _event(bid, user["id"], "retest", detail, files=files, to="pass" if verdict == "met" else "fail" if verdict == "not_met" else "unknown")
        RETESTS[bid] = {"status": "done", "scan_id": s.id, "result": verdict}

    threading.Thread(target=work, daemon=True).start()
    return RETESTS[bid]


# ------------------------------------------------------------------ statistics
def stats(user=None):
    rows = _with_names(db.q("SELECT * FROM bugs"))
    by_status = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    by_sev = {s: sum(1 for r in rows if r["severity"] == s and r["status"] != "closed") for s in SEVERITIES}
    people = {}
    for r in rows:
        if r["assignee"]:
            p = people.setdefault(r["assignee"], {"name": r["assignee"], "open": 0, "fixed": 0, "closed": 0})
            p["open" if r["status"] in OPEN else r["status"]] += 1
    fix_hours = []
    for r in rows:
        if r["fixed_at"]:
            fix_hours.append((datetime.fromisoformat(r["fixed_at"]) - datetime.fromisoformat(r["created"])).total_seconds() / 3600)
    ever_fixed = [r for r in rows if r["fixed_at"] or r["status"] in ("fixed", "closed", "reopened")]
    reopened = [r for r in rows if r["reopen_count"]]
    week = [r for r in rows if r["closed_at"] and (datetime.now() - datetime.fromisoformat(r["closed_at"])).days < 7]
    mine = None
    if user:
        if user["role"] == "dev":
            mine = {"assigned": sum(1 for r in rows if r["assignee_id"] == user["id"] and r["status"] in OPEN),
                    "fixed": sum(1 for r in rows if r["assignee_id"] == user["id"] and r["status"] == "fixed")}
        else:
            mine = {"reported": sum(1 for r in rows if r["reporter_id"] == user["id"]),
                    "to_verify": by_status["fixed"]}
    recent = db.q("""SELECT e.*, b.title, u.name user FROM bug_events e JOIN bugs b ON b.id=e.bug_id
                     LEFT JOIN users u ON u.id=e.user_id ORDER BY e.id DESC LIMIT 15""")
    return {"total": len(rows), "open": sum(by_status[s] for s in OPEN), "by_status": by_status, "by_severity": by_sev,
            "people": sorted(people.values(), key=lambda p: -p["open"]),
            "avg_fix_hours": round(sum(fix_hours) / len(fix_hours), 2) if fix_hours else None,
            "reopen_rate": round(100 * len(reopened) / len(ever_fixed)) if ever_fixed else None,
            "closed_week": len(week), "mine": mine, "recent": recent}
