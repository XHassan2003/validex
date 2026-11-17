"""SQLite storage. One file: data/quickcheck.db"""
import json
import sqlite3
import threading
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
DB_PATH = DATA / "quickcheck.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
  id TEXT PRIMARY KEY, url TEXT, host TEXT, mode TEXT, depth TEXT, status TEXT,
  started TEXT, finished TEXT, settings TEXT, progress TEXT, summary TEXT, scores TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS pages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, scan_id TEXT, url TEXT, path TEXT, status INTEGER, title TEXT,
  depth INTEGER, parent TEXT, source TEXT, load_ms INTEGER, ttfb INTEGER, lcp INTEGER, cls REAL,
  bytes INTEGER, requests INTEGER, scores TEXT, shots TEXT, error TEXT, extra TEXT
);
CREATE TABLE IF NOT EXISTS results (
  scan_id TEXT, page_id INTEGER, rule TEXT, category TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS issues (
  id INTEGER PRIMARY KEY AUTOINCREMENT, scan_id TEXT, page_id INTEGER, rule TEXT, category TEXT,
  severity TEXT, title TEXT, fix TEXT, selector TEXT, snippet TEXT, detail TEXT, crop TEXT
);
CREATE TABLE IF NOT EXISTS reqs (
  scan_id TEXT, position INTEGER, rid TEXT, text TEXT, source TEXT, kind TEXT, status TEXT,
  understood TEXT, problem TEXT, tests TEXT, evidence TEXT
);
CREATE INDEX IF NOT EXISTS ix_pages ON pages(scan_id);
CREATE INDEX IF NOT EXISTS ix_results ON results(scan_id);
CREATE INDEX IF NOT EXISTS ix_issues ON issues(scan_id);
"""

_lock = threading.RLock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row
_conn.executescript(SCHEMA)
_conn.execute("PRAGMA journal_mode=WAL")

JSON_COLS = {"settings", "progress", "summary", "scores", "shots", "extra", "tests", "evidence"}


def _row(r):
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        d[k] = json.loads(d[k]) if d[k] else None
    return d


def q(sql, args=(), one=False):
    with _lock:
        cur = _conn.execute(sql, args)
        rows = cur.fetchall()
    return _row(rows[0]) if one and rows else (None if one else [_row(r) for r in rows])


def x(sql, args=()):
    with _lock:
        cur = _conn.execute(sql, args)
        _conn.commit()
        return cur.lastrowid


def many(sql, rows):
    with _lock:
        _conn.executemany(sql, rows)
        _conn.commit()


def dumps(v):
    return json.dumps(v, ensure_ascii=False)


def create_scan(sid, url, host, mode, depth, settings, started):
    x("INSERT INTO scans (id,url,host,mode,depth,status,started,settings,progress) VALUES (?,?,?,?,?,?,?,?,?)",
      (sid, url, host, mode, depth, "running", started, dumps(settings), dumps({"stage": "Starting"})))


def update_scan(sid, **fields):
    sets, args = [], []
    for k, v in fields.items():
        sets.append(f"{k}=?")
        args.append(dumps(v) if k in JSON_COLS else v)
    x(f"UPDATE scans SET {', '.join(sets)} WHERE id=?", (*args, sid))


def add_page(scan_id, p):
    return x("""INSERT INTO pages (scan_id,url,path,status,title,depth,parent,source,load_ms,ttfb,lcp,cls,bytes,requests,scores,shots,error,extra)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (scan_id, p["url"], p["path"], p.get("status"), p.get("title", ""), p.get("depth", 0), p.get("parent"), p.get("source", "link"),
              p.get("load_ms"), p.get("ttfb"), p.get("lcp"), p.get("cls"), p.get("bytes"), p.get("requests"),
              dumps(p.get("scores", {})), dumps(p.get("shots", {})), p.get("error"), dumps(p.get("extra", {}))))


def update_page(page_id, **fields):
    sets, args = [], []
    for k, v in fields.items():
        sets.append(f"{k}=?")
        args.append(dumps(v) if k in JSON_COLS else v)
    x(f"UPDATE pages SET {', '.join(sets)} WHERE id=?", (*args, page_id))


def add_results(rows):
    many("INSERT INTO results (scan_id,page_id,rule,category,status) VALUES (?,?,?,?,?)", rows)


def add_issues(rows):
    many("""INSERT INTO issues (scan_id,page_id,rule,category,severity,title,fix,selector,snippet,detail,crop)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""", rows)


def delete_scan(sid):
    for t, col in (("reqs", "scan_id"), ("issues", "scan_id"), ("results", "scan_id"), ("pages", "scan_id"), ("scans", "id")):
        x(f"DELETE FROM {t} WHERE {col}=?", (sid,))
