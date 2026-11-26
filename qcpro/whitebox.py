"""
White-box testing: upload source code, analyse it, and test single functions.

  upload()    a .zip or a single .py/.js/.html file -> data/code/<id>/src
  analyse()   every Python function (parameters, complexity) + static code issues
              (Python via the ast module, JavaScript/HTML via simple patterns)
  suggest()   test inputs for one function: boundary values and equivalence classes
  run_cases() runs one function with many inputs in a separate Python process
              (time limit) and records statement + branch coverage of that function

Uploaded code runs in its own process with a time limit. That stops hangs and
crashes, but it is not a security sandbox: only upload code you trust.
"""
import ast
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from . import apitest, db

CODE = db.DATA / "code"
CODE.mkdir(exist_ok=True)
RUNNER = Path(__file__).resolve().parent / "fn_runner.py"
MAX_FILES = 400                 # trade-off: big repos are slow to analyse, a course project is well under this
MAX_BYTES = 20 * 1024 * 1024    # unzipped size limit, stops zip bombs
RUN_TIMEOUT = 15                # seconds for one batch of function cases; catches infinite loops
SKIP_DIRS = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".idea", ".vscode", "site-packages", "dist", "build"}
TEXT_EXT = {".py", ".js", ".mjs", ".ts", ".html", ".htm", ".jsx", ".tsx"}

db._conn.executescript("""
CREATE TABLE IF NOT EXISTS codebases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, filename TEXT, uploaded_by INTEGER, created TEXT,
  files INTEGER, lines INTEGER, analysis TEXT
);
""")
# linked code: analysed in place from a folder or file path (no copy), so "Re-analyse" picks up edits
for col in ("source_path TEXT", "only_file TEXT", "analysed TEXT", "api TEXT"):
    try:
        db.x(f"ALTER TABLE codebases ADD COLUMN {col}")
    except Exception:
        pass


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def src_dir(cid):
    r = db.q("SELECT source_path, only_file FROM codebases WHERE id=?", (int(cid),), one=True)
    if r and r["source_path"]:
        return Path(r["source_path"])
    return CODE / str(int(cid)) / "src"


def link(user, path, name=""):
    """Analyse code where it is: a folder, or one .py/.js/.html file. Nothing is copied."""
    raw = (path or "").strip().strip('"').strip("'")
    if not raw:
        raise ValueError("Enter the path of a project folder or a source file.")
    p = Path(raw).expanduser()
    if not p.is_absolute():
        raise ValueError(r"Use a full path, e.g. C:\Users\you\projects\my_app")
    if not p.exists():
        raise ValueError(f"Nothing found at {p}")
    if p.is_file() and p.suffix.lower() not in TEXT_EXT:
        raise ValueError("Pick a folder, or a .py, .js or .html file.")
    root, only = (p.parent, p.name) if p.is_file() else (p, None)
    if any(part in SKIP_DIRS for part in root.parts[-2:]):
        raise ValueError("That looks like a virtual-environment or build folder; point at the project folder instead.")
    same = db.q("SELECT id FROM codebases WHERE source_path=? AND COALESCE(only_file,'')=? ORDER BY id DESC",
                (str(root.resolve()), only or ""), one=True)
    if same:                                   # already linked: analyse it again instead of adding a duplicate
        analyse(same["id"])
        return get(same["id"])
    cid = db.x("INSERT INTO codebases (name, filename, uploaded_by, created, source_path, only_file) VALUES (?,?,?,?,?,?)",
               ((name or p.name).strip()[:80], str(p), user["id"], now(), str(root.resolve()), only))
    try:
        analyse(cid)
    except Exception:
        delete(cid)
        raise
    return get(cid)


def reanalyse(cid):
    if not get(cid):
        raise ValueError("Code not found.")
    if not src_dir(cid).exists():
        raise ValueError(f"The folder {src_dir(cid)} no longer exists.")
    analyse(cid)
    return get(cid)


# ------------------------------------------------------------------ upload
def upload(user, file_storage, name=""):
    filename = Path(file_storage.filename or "code.zip").name
    data = file_storage.read()
    return _store(user, filename, data, name)


def _store(user, filename, data, name=""):
    ext = Path(filename).suffix.lower()
    if ext != ".zip" and ext not in TEXT_EXT:
        raise ValueError("Upload a .zip of the project, or a single .py, .js or .html file.")
    label = (name or Path(filename).stem).strip()[:80]
    same = db.q("SELECT id FROM codebases WHERE source_path IS NULL AND LOWER(name)=LOWER(?) ORDER BY id DESC", (label,), one=True)
    if same:
        return _replace(same["id"], filename, data)
    cid = db.x("INSERT INTO codebases (name, filename, uploaded_by, created) VALUES (?,?,?,?)", (label, filename, user["id"], now()))
    dest = src_dir(cid)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        _extract(filename, data, dest)
        analyse(cid)
    except Exception:
        delete(cid)
        raise
    return get(cid)


def _extract(filename, data, dest):
    if Path(filename).suffix.lower() == ".zip":
        _unzip(data, dest)
    else:
        (dest / filename).write_bytes(data)


def _replace(cid, filename, data):
    """A new version of an uploaded project: unpack it beside the old code first, then swap, so a bad zip changes nothing.
    The project keeps its id, so its test cases stay linked."""
    dest = src_dir(cid)
    tmp = dest.parent / "incoming"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        _extract(filename, data, tmp)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    shutil.rmtree(dest, ignore_errors=True)
    tmp.rename(dest)
    db.x("UPDATE codebases SET filename=? WHERE id=?", (filename, cid))
    analyse(cid)
    return get(cid)


def merge_duplicates():
    """One-off tidy-up for databases made before linking was de-duplicated: projects linked to the same folder
    become one (the newest), and their test cases and API results move to it. Linked folders are never touched."""
    groups = {}
    for r in db.q("SELECT id, source_path, COALESCE(only_file,'') f, api FROM codebases WHERE source_path IS NOT NULL ORDER BY id"):
        groups.setdefault((r["source_path"], r["f"]), []).append(r)
    merged = 0
    for rows in groups.values():
        keep, olds = rows[-1], rows[:-1]
        for old in olds:
            try:
                db.x("UPDATE test_cases SET codebase_id=? WHERE codebase_id=?", (keep["id"], old["id"]))
            except Exception:
                pass                           # no test_cases table yet
            if not keep["api"] and old["api"]:
                db.x("UPDATE codebases SET api=? WHERE id=?", (old["api"], keep["id"]))
                keep["api"] = old["api"]
            delete(old["id"])
            merged += 1
    return merged


def _unzip(data, dest):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("That file isn't a valid .zip.")
    total, count = 0, 0
    for info in z.infolist():
        if info.is_dir():
            continue
        parts = Path(info.filename.replace("\\", "/")).parts
        if any(p in SKIP_DIRS for p in parts) or Path(info.filename).suffix.lower() not in TEXT_EXT:
            continue
        target = (dest / Path(*parts)).resolve()
        if not str(target).startswith(str(dest.resolve())):      # blocks ../ path tricks
            continue
        total += info.file_size
        count += 1
        if total > MAX_BYTES or count > MAX_FILES:
            raise ValueError(f"The project is too big (limit {MAX_FILES} source files, {MAX_BYTES // 1048576} MB).")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(z.read(info))
    if not count:
        raise ValueError("No .py, .js or .html files were found in the zip.")
    # a zip of one top folder: use that folder as the root
    kids = [k for k in dest.iterdir()]
    if len(kids) == 1 and kids[0].is_dir():
        inner = kids[0]
        for k in inner.iterdir():
            shutil.move(str(k), str(dest / k.name))
        inner.rmdir()


ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "demo_code"
PRACTICE = {
    "library": (DEMO_DIR, "Greenfield Library (practice app)",
                "A small Flask web app, also served at /demo: functions, web routes and API tests, so it can be tested both ways."),
    "shop": (ROOT / "practice_code", "Corner Shop (white-box practice)",
             "Plain Python functions with deliberate bugs for boundary values, branch coverage, loops and code review. Answer key in README.md."),
}


def demo(user, which="library"):
    """Links one of the practice code sets that ship with Validex."""
    path, name, _ = PRACTICE.get(which) or PRACTICE["library"]
    return link(user, str(path), name)


def listing():
    rows = db.q("SELECT id, name, filename, uploaded_by, created, files, lines, analysis, source_path, analysed FROM codebases ORDER BY id DESC")
    names = {u["id"]: u["name"] for u in db.q("SELECT id, name FROM users")}
    out = []
    for r in rows:
        a = json.loads(r.pop("analysis") or "{}")
        r["uploader"] = names.get(r["uploaded_by"])
        r["functions"] = len(a.get("functions", []))
        r["issues"] = len(a.get("issues", []))
        r["routes"] = len(a.get("routes", []))
        r["linked"] = bool(r["source_path"])
        out.append(r)
    return out


def get(cid):
    r = db.q("SELECT * FROM codebases WHERE id=?", (cid,), one=True)
    if not r:
        return None
    r["analysis"] = json.loads(r["analysis"] or "{}")
    r["api"] = json.loads(r["api"] or "null")
    r["linked"] = bool(r["source_path"])
    u = db.q("SELECT name FROM users WHERE id=?", (r["uploaded_by"],), one=True)
    r["uploader"] = u and u["name"]
    return r


def delete(cid):
    """Removes Validex's record. Linked folders are never touched; only Validex's own copy of uploads is deleted."""
    db.x("DELETE FROM codebases WHERE id=?", (cid,))
    shutil.rmtree(CODE / str(int(cid)), ignore_errors=True)


def source(cid, rel):
    root = src_dir(cid).resolve()
    f = (root / rel).resolve()
    if not str(f).startswith(str(root)) or not f.is_file():
        raise ValueError("File not found.")
    return f.read_text(encoding="utf-8", errors="replace")


# ------------------------------------------------------------------ analysis
SECRET_NAME = re.compile(r"(pass(word|wd)?|secret|api[_-]?key|token|private[_-]?key|access[_-]?key)", re.I)
SQL_WORDS = re.compile(r"^\s*(select|insert|update|delete|create|drop|alter)\b", re.I)
CODE_RULES = {
    "bare-except": ("serious", "Bare except", "Catch specific exceptions (e.g. except ValueError:). A bare except also hides typing mistakes and Ctrl+C."),
    "eval-exec": ("critical", "eval() / exec() used", "Never run text as code. Parse the value instead (int(), json.loads(), ast.literal_eval())."),
    "hardcoded-secret": ("critical", "Hard-coded password or secret", "Load secrets from environment variables or a config file that isn't committed."),
    "sql-string": ("critical", "SQL built from strings", "Use parameterised queries: cursor.execute(\"... WHERE id = ?\", (value,)). String-built SQL allows SQL injection."),
    "debug-true": ("serious", "Debug mode switched on", "Turn debug off in production (debug=False, or read it from an environment variable)."),
    "high-complexity": ("moderate", "Function is too complex", "Split it into smaller functions. Complexity over 10 means many paths to test and easy-to-miss bugs."),
    "mutable-default": ("moderate", "Mutable default argument", "Use None as the default and create the list/dict inside the function; the default is shared between calls."),
    "unused-import": ("minor", "Unused import", "Remove imports that aren't used."),
    "unused-variable": ("minor", "Variable assigned but never used", "Remove it, or use _ if the value is deliberately ignored."),
    "empty-except": ("serious", "Exception silently ignored", "At least log the error; an except that only says pass hides failures."),
    "no-docstring": ("minor", "Public function has no docstring", "Add a one-line docstring saying what it does, its inputs and its result."),
    "too-many-params": ("minor", "Too many parameters", "More than 5 parameters is hard to test; group related values into an object or dict."),
    "js-eval": ("critical", "eval() in JavaScript", "Don't run strings as code; use JSON.parse or explicit logic."),
    "js-innerhtml": ("serious", "innerHTML set from a variable", "Use textContent, or escape the value first, to avoid cross-site scripting (XSS)."),
    "js-console": ("minor", "console.log left in code", "Remove debug logging before release."),
    "js-secret": ("critical", "Hard-coded secret in front-end code", "Anything in front-end code is public. Keep keys on the server."),
    "html-http": ("moderate", "Insecure http:// resource", "Load scripts, styles and images over https://."),
    "html-inline-handler": ("minor", "Inline event handler (onclick=…)", "Attach event handlers in JavaScript; inline handlers block a strict Content-Security-Policy."),
}


def complexity(fn):
    """McCabe cyclomatic complexity: 1 + number of decision points."""
    n = 1
    for node in ast.walk(fn):
        if isinstance(node, (ast.If, ast.For, ast.While, ast.AsyncFor, ast.IfExp, ast.ExceptHandler, ast.Assert, ast.comprehension)):
            n += 1
        elif isinstance(node, ast.BoolOp):
            n += len(node.values) - 1
        elif isinstance(node, ast.match_case):
            n += 1
    return n


def _ann(node):
    try:
        return ast.unparse(node) if node is not None else ""
    except Exception:
        return ""


def _params(fn):
    a = fn.args
    pos = a.posonlyargs + a.args
    defaults = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
    out = []
    for p, d in zip(pos, defaults):
        if p.arg in ("self", "cls"):
            continue
        out.append({"name": p.arg, "type": _ann(p.annotation), "default": _ann(d) if d is not None else None})
    for p, d in zip(a.kwonlyargs, a.kw_defaults):
        out.append({"name": p.arg, "type": _ann(p.annotation), "default": _ann(d) if d is not None else None, "kwonly": True})
    return out


def _branches(fn):
    n = 0
    for node in ast.walk(fn):
        if isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor)):
            n += 2
    return n


def _py(rel, text, functions, issues):
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        issues.append(_issue("syntax-error", rel, e.lineno or 1, f"Syntax error: {e.msg}", "critical", "Syntax error",
                             "Fix the syntax error; nothing in this file can run."))
        return
    lines = text.splitlines()
    module = rel[:-3].replace("/", ".").replace("\\", ".")
    if module.endswith(".__init__"):
        module = module[:-9]

    def snippet(n):
        return lines[n - 1].strip()[:160] if 0 < n <= len(lines) else ""

    def add(rule, node, detail=""):
        sev, title, fix = CODE_RULES[rule]
        issues.append(_issue(rule, rel, node.lineno, detail or snippet(node.lineno), sev, title, fix, snippet(node.lineno)))

    # functions (module level and methods)
    def visit(body, prefix="", cls=None):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, prefix + node.name + ".", node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cc = complexity(node)
                params = _params(node)
                functions.append({
                    "id": f"{module}:{prefix}{node.name}", "module": module, "name": prefix + node.name, "file": rel,
                    "line": node.lineno, "end": node.end_lineno, "params": params, "returns": _ann(node.returns),
                    "doc": (ast.get_docstring(node) or "").split("\n")[0][:200], "complexity": cc,
                    "branches": _branches(node), "method": cls is not None, "is_async": isinstance(node, ast.AsyncFunctionDef),
                    "testable": cls is None and not isinstance(node, ast.AsyncFunctionDef),
                })
                if cc > 10:
                    add("high-complexity", node, f"{prefix}{node.name}() has complexity {cc} (aim for 10 or less)")
                if len(params) > 5:
                    add("too-many-params", node, f"{prefix}{node.name}() takes {len(params)} parameters")
                if not node.name.startswith("_") and not ast.get_docstring(node):
                    add("no-docstring", node, f"{prefix}{node.name}() has no docstring")
                for d in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                    if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                        add("mutable-default", node, f"{prefix}{node.name}() uses a mutable default ({_ann(d)})")
                # assigned-but-unused local names
                stored, loaded = {}, set()
                for n in ast.walk(node):
                    if isinstance(n, ast.Name):
                        if isinstance(n.ctx, ast.Store):
                            stored.setdefault(n.id, n)
                        else:
                            loaded.add(n.id)
                glob = {g for n in ast.walk(node) if isinstance(n, (ast.Global, ast.Nonlocal)) for g in n.names}
                for name, n in stored.items():
                    if name not in loaded and name not in glob and not name.startswith("_"):
                        add("unused-variable", n, f"“{name}” in {prefix}{node.name}() is assigned but never used")
    visit(tree.body)

    # issues anywhere in the file
    imported, used = {}, set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                add("bare-except", node)
            if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                add("empty-except", node)
        elif isinstance(node, ast.Call):
            f = node.func
            fname = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if isinstance(f, ast.Name) and fname in ("eval", "exec"):
                add("eval-exec", node)
            if fname in ("execute", "executemany", "executescript", "raw", "text") and node.args:
                q = node.args[0]
                if isinstance(q, ast.JoinedStr) or (isinstance(q, ast.BinOp) and isinstance(q.op, (ast.Add, ast.Mod))) or \
                        (isinstance(q, ast.Call) and isinstance(q.func, ast.Attribute) and q.func.attr == "format"):
                    add("sql-string", node)
            for kw in node.keywords:
                if kw.arg == "debug" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    add("debug-true", node)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                tname = t.id if isinstance(t, ast.Name) else t.attr if isinstance(t, ast.Attribute) else \
                    (t.slice.value if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and isinstance(t.slice.value, str) else "")
                v = node.value
                if tname and SECRET_NAME.search(tname) and isinstance(v, ast.Constant) and isinstance(v.value, str) and len(v.value) >= 4:
                    add("hardcoded-secret", node, f"{tname} = \"{v.value[:2]}…\" is written in the code")
                if tname.upper() == "DEBUG" and isinstance(v, ast.Constant) and v.value is True:
                    add("debug-true", node)
            # SQL built into a variable first
            v = node.value
            if (isinstance(v, ast.JoinedStr) and any(isinstance(p, ast.Constant) and isinstance(p.value, str) and SQL_WORDS.match(p.value) for p in v.values[:1])) or \
                    (isinstance(v, ast.BinOp) and isinstance(v.op, (ast.Add, ast.Mod)) and isinstance(v.left, ast.Constant)
                     and isinstance(v.left.value, str) and SQL_WORDS.match(v.left.value)):
                add("sql-string", node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                if a.name != "*":
                    imported[(a.asname or a.name).split(".")[0]] = node
        elif isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            base = node
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name):
                used.add(base.id)
    exported = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            exported = {e.value for e in getattr(node.value, "elts", []) if isinstance(e, ast.Constant)}
    if not rel.endswith("__init__.py"):
        for name, node in imported.items():
            if name not in used and name not in exported and name != "__future__":
                add("unused-import", node, f"“{name}” is imported but never used")


JS_PATTERNS = [
    ("js-eval", re.compile(r"\beval\s*\(|new\s+Function\s*\(")),
    ("js-innerhtml", re.compile(r"\.innerHTML\s*\+?=\s*(?![\"'`]\s*;?\s*$)[^;]*[A-Za-z_$]")),
    ("js-console", re.compile(r"\bconsole\.(log|debug)\s*\(")),
    ("js-secret", re.compile(r"(api[_-]?key|secret|password|token)\s*[:=]\s*[\"'][^\"']{6,}[\"']", re.I)),
]
HTML_PATTERNS = [
    ("html-http", re.compile(r"(src|href)\s*=\s*[\"']http://(?!localhost|127\.0\.0\.1)", re.I)),
    ("html-inline-handler", re.compile(r"\son(click|load|submit|change|mouseover|keyup|keydown)\s*=", re.I)),
    ("js-eval", re.compile(r"\beval\s*\(")),
]


def _text(rel, text, issues, patterns):
    for i, line in enumerate(text.splitlines(), 1):
        if len(line) > 2000:          # minified file: skip
            continue
        for rule, rx in patterns:
            if rx.search(line):
                sev, title, fix = CODE_RULES[rule]
                issues.append(_issue(rule, rel, i, line.strip()[:160], sev, title, fix, line.strip()[:160]))


def _issue(rule, file, line, detail, sev, title, fix, snippet=""):
    return {"rule": rule, "file": file, "line": line, "detail": detail, "severity": sev, "title": title, "fix": fix, "snippet": snippet}


def _source_files(cid):
    """Files to analyse: skips virtual envs, node_modules, build output and hidden folders; honours a single linked file."""
    root = src_dir(cid)
    r = db.q("SELECT only_file FROM codebases WHERE id=?", (int(cid),), one=True)
    if r and r["only_file"]:
        return root, [root / r["only_file"]]
    out = []
    for f in sorted(root.rglob("*")):
        if any(p in SKIP_DIRS or p.startswith(".") for p in f.relative_to(root).parts[:-1]):
            continue
        if f.is_file() and f.suffix.lower() in TEXT_EXT:
            out.append(f)
            if len(out) > MAX_FILES:
                raise ValueError(f"Too many source files (over {MAX_FILES}). Point at a smaller folder, such as the app's own package.")
    return root, out


def analyse(cid):
    root, paths = _source_files(cid)
    functions, issues, files, total, routes, prefixes = [], [], [], 0, [], {}
    for f in paths:
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8", errors="replace")
        n = text.count("\n") + 1
        total += n
        before = len(functions)
        ext = f.suffix.lower()
        if ext == ".py":
            _py(rel, text, functions, issues)
            apitest.find_routes(rel, text, routes, prefixes)
        elif ext in (".html", ".htm"):
            _text(rel, text, issues, HTML_PATTERNS)
        else:
            _text(rel, text, issues, JS_PATTERNS)
        files.append({"path": rel, "lines": n, "lang": ext.lstrip("."), "functions": len(functions) - before})
    if not files:
        raise ValueError("No .py, .js or .html files found there.")
    routes = apitest.apply_prefixes(routes, prefixes)
    sev = ["critical", "serious", "moderate", "minor"]
    issues.sort(key=lambda i: (sev.index(i["severity"]), i["file"], i["line"]))
    cc = [fn["complexity"] for fn in functions]
    analysis = {"files": files, "functions": functions, "issues": issues, "routes": routes,
                "summary": {"files": len(files), "lines": total, "functions": len(functions), "routes": len(routes),
                            "avg_complexity": round(sum(cc) / len(cc), 1) if cc else None, "max_complexity": max(cc) if cc else None,
                            "by_severity": {s: sum(1 for i in issues if i["severity"] == s) for s in sev}}}
    db.x("UPDATE codebases SET files=?, lines=?, analysis=?, analysed=? WHERE id=?", (len(files), total, db.dumps(analysis), now(), cid))
    return analysis


def function(cid, fid):
    cb = get(cid)
    if not cb:
        raise ValueError("Code upload not found.")
    for fn in cb["analysis"].get("functions", []):
        if fn["id"] == fid:
            lines = source(cid, fn["file"]).splitlines()
            return {**fn, "source": "\n".join(lines[fn["line"] - 1: fn["end"]])}
    raise ValueError(f"Function {fid} not found in this upload.")


# ------------------------------------------------------------------ suggested inputs
def _kind(p):
    t = (p.get("type") or "").lower().replace("optional[", "").rstrip("]")
    d = p.get("default")
    name = p["name"].lower()
    if t in ("int", "float", "bool", "str", "list", "dict") or t.startswith(("list", "dict")):
        return t.split("[")[0]
    if d is not None:
        try:
            v = ast.literal_eval(d)
            return "bool" if isinstance(v, bool) else type(v).__name__
        except Exception:
            pass
    if re.search(r"(count|num|age|days|qty|quantity|amount|price|total|size|n|index|year|score|limit|max|min|level|rate|percent)$|^(n|i|x|y)$", name):
        return "float" if re.search(r"(price|amount|rate|percent)", name) else "int"
    if re.search(r"^(is|has|can|should|allow)_|flag|enabled", name):
        return "bool"
    if re.search(r"(items|list|values|books|names|rows)$", name):
        return "list"
    return "str"


SAMPLES = {
    "int":   [("0", "boundary: zero"), ("1", "boundary: smallest positive"), ("-1", "invalid class: negative"),
              ("10", "valid class: typical value"), ("1000000", "boundary: very large")],
    "float": [("0.0", "boundary: zero"), ("0.01", "boundary: just above zero"), ("-1.5", "invalid class: negative"),
              ("99.99", "valid class: typical value")],
    "str":   [('""', "boundary: empty string"), ('"a"', "boundary: one character"), ('"hello world"', "valid class: typical text"),
              ('"   "', "invalid class: only spaces"), ('"x" * 256', "boundary: very long text")],
    "bool":  [("True", "class: true"), ("False", "class: false")],
    "list":  [("[]", "boundary: empty list"), ("[1]", "boundary: one item"), ("[1, 2, 3]", "valid class: several items")],
    "dict":  [("{}", "boundary: empty"), ('{"key": "value"}', "valid class: one entry")],
}


def suggest(cid, fid):
    """Boundary value + equivalence class inputs: vary one parameter at a time, the rest stay typical."""
    fn = function(cid, fid)
    params = [p for p in fn["params"]]
    kinds = [_kind(p) for p in params]
    typical = []
    for p, k in zip(params, kinds):
        if p.get("default") is not None:
            typical.append(p["default"])
        else:
            typical.append({"int": "10", "float": "99.99", "str": '"hello world"', "bool": "True", "list": "[1, 2, 3]", "dict": '{"key": "value"}'}[k])
    rows = []
    if not params:
        rows.append({"inputs": "", "why": "no parameters: call it once"})
    else:
        rows.append({"inputs": ", ".join(typical), "why": "valid class: all typical values"})
        for i, (p, k) in enumerate(zip(params, kinds)):
            for val, why in SAMPLES[k]:
                if val == typical[i]:
                    continue
                args = list(typical)
                args[i] = val
                rows.append({"inputs": ", ".join(args), "why": f"{p['name']} → {why}"})
            if p.get("default") is None:
                args = list(typical)
                args[i] = "None"
                rows.append({"inputs": ", ".join(args), "why": f"{p['name']} → invalid class: None"})
    return {"function": fid, "params": [{**p, "kind": k} for p, k in zip(params, kinds)],
            "complexity": fn["complexity"], "basis_paths": fn["complexity"], "suggestions": rows[:40]}


# ------------------------------------------------------------------ run function cases
def run_cases(cid, fid, cases):
    """cases: [{"key", "inputs", "expected"}] -> {"results": [...], "coverage": {...}}"""
    fn = function(cid, fid)
    if not fn["testable"]:
        raise ValueError("Only plain module-level functions can be tested here; for methods write the test in Code mode.")
    job = {"src": str(src_dir(cid)), "module": fn["module"], "function": fn["name"], "file": fn["file"],
           "line": fn["line"], "end": fn["end"], "cases": cases}
    try:
        p = subprocess.run([sys.executable, "-I", str(RUNNER)], input=json.dumps(job), capture_output=True, text=True,
                           timeout=RUN_TIMEOUT, cwd=job["src"], encoding="utf-8")
    except subprocess.TimeoutExpired:
        return {"error": f"Stopped after {RUN_TIMEOUT} s: the function may be stuck in an infinite loop.",
                "results": [{"key": c.get("key"), "status": "error", "actual": "", "detail": "Timed out"} for c in cases], "coverage": None}
    out = p.stdout.strip().splitlines()
    if p.returncode != 0 or not out:
        err = (p.stderr or "").strip().splitlines()
        return {"error": (err[-1] if err else "The test runner failed.")[:400],
                "results": [{"key": c.get("key"), "status": "error", "actual": "", "detail": "Runner failed"} for c in cases], "coverage": None}
    res = json.loads(out[-1])
    res["source"] = fn["source"]
    res["start_line"] = fn["line"]
    return res


# ------------------------------------------------------------------ code-mode tests (pytest)
def run_pytest(cid, code, base_url=""):
    """Runs user-written pytest code with the uploaded project importable. Returns status + output."""
    work = CODE / "_pytest" / datetime.now().strftime("%H%M%S%f")
    work.mkdir(parents=True, exist_ok=True)
    try:
        test = work / "test_case.py"
        test.write_text(code, encoding="utf-8")
        env = {**__import__("os").environ, "BASE_URL": base_url or "", "PYTHONDONTWRITEBYTECODE": "1"}
        if cid:
            env["PYTHONPATH"] = str(src_dir(cid))
        try:
            p = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "-o", "addopts=", str(test)],
                               capture_output=True, text=True, timeout=120, cwd=str(work), env=env, encoding="utf-8")
        except subprocess.TimeoutExpired:
            return {"status": "error", "output": "Stopped after 120 s."}
        output = (p.stdout + ("\n" + p.stderr if p.stderr.strip() else "")).strip()
        status = "pass" if p.returncode == 0 else "fail" if p.returncode == 1 else "error"
        if p.returncode == 5:
            output = "No tests found: write at least one function whose name starts with test_.\n\n" + output
        return {"status": status, "output": output[-6000:]}
    finally:
        shutil.rmtree(work, ignore_errors=True)
