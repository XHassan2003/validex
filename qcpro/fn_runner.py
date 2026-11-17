"""
Runs one function from uploaded code with many inputs, in its own process.
Reads a JSON job on stdin, prints one JSON line with the results and coverage.

Coverage is measured with sys.settrace on that function only:
  statement coverage = executed statement lines / all statement lines in the function
  branch coverage    = taken outcomes / (2 x each if, while and for)
An outcome is "taken" when execution moves from the condition line into the
body (true) or anywhere else (false), the same idea coverage.py uses (arcs).
"""
import ast
import importlib
import io
import json
import math
import sys
import traceback
from contextlib import redirect_stderr, redirect_stdout

SAFE_BUILTINS = {k: __builtins__[k] if isinstance(__builtins__, dict) else getattr(__builtins__, k) for k in
                 ("range", "list", "dict", "set", "tuple", "int", "float", "str", "bool", "len", "None", "True", "False",
                  "abs", "min", "max", "sum", "sorted", "frozenset", "bytes")}


def value(text):
    return eval(compile(ast.parse(text, mode="eval"), "<input>", "eval"), {"__builtins__": SAFE_BUILTINS})


def split_args(text):
    """'1, "a", key=3' -> ([1, "a"], {"key": 3})"""
    if not text.strip():
        return [], {}
    call = ast.parse(f"f({text})", mode="eval").body
    env = {"__builtins__": SAFE_BUILTINS}
    args = [eval(compile(ast.Expression(a), "<input>", "eval"), env) for a in call.args]
    kwargs = {k.arg: eval(compile(ast.Expression(k.value), "<input>", "eval"), env) for k in call.keywords}
    return args, kwargs


def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        try:
            return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
        except (TypeError, ValueError):
            return False
    return a == b and type(a) is type(b) if isinstance(a, bool) or isinstance(b, bool) else a == b


def structure(path, line):
    tree = ast.parse(open(path, encoding="utf-8").read())
    fn = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno == line)
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
        body = body[1:]                          # the docstring isn't an executable statement
    stmts, branches = set(), []
    for top in body:
        for n in ast.walk(top):
            if isinstance(n, ast.stmt):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    stmts.add(n.lineno)
                    continue
                stmts.add(n.lineno)
            if isinstance(n, (ast.If, ast.While, ast.For, ast.AsyncFor)):
                kind = "if" if isinstance(n, ast.If) else "loop"
                branches.append({"line": n.lineno, "body": n.body[0].lineno, "kind": kind,
                                 "text": ast.unparse(n.test if kind == "if" or isinstance(n, ast.While) else n.iter)[:80]})
    return sorted(stmts), branches


def main():
    job = json.loads(sys.stdin.read())
    sys.path.insert(0, job["src"])
    real_out = sys.stdout
    sink = io.StringIO()
    try:
        with redirect_stdout(sink), redirect_stderr(sink):
            mod = importlib.import_module(job["module"])
        target = getattr(mod, job["function"])
    except Exception as e:
        print(json.dumps({"error": f"Couldn't import {job['module']}.{job['function']}: {type(e).__name__}: {e}",
                          "results": [{"key": c.get("key"), "status": "error", "actual": "", "detail": "Import failed"} for c in job["cases"]],
                          "coverage": None}), file=real_out)
        return
    code = getattr(target, "__code__", None)
    stmts, branches = structure(mod.__file__, job["line"])

    results, all_lines, all_arcs = [], set(), set()
    for case in job["cases"]:
        lines, arcs, last = set(), set(), {}

        def local(frame, event, arg):
            if event == "line":
                prev = last.get(id(frame))
                if prev is not None:
                    arcs.add((prev, frame.f_lineno))
                last[id(frame)] = frame.f_lineno
                lines.add(frame.f_lineno)
            elif event == "return":
                prev = last.get(id(frame))
                if prev is not None:
                    arcs.add((prev, -1))
            return local

        def glob(frame, event, arg):
            return local if frame.f_code is code else None

        r = {"key": case.get("key"), "inputs": case.get("inputs", ""), "expected": case.get("expected", "")}
        try:
            args, kwargs = split_args(case.get("inputs", ""))
        except Exception as e:
            results.append({**r, "status": "error", "actual": "", "detail": f"Couldn't read the inputs: {e}"})
            continue
        exp = (case.get("expected") or "").strip()
        out = io.StringIO()
        sys.settrace(glob)
        try:
            with redirect_stdout(out), redirect_stderr(out):
                got = target(*args, **kwargs)
            sys.settrace(None)
            actual = repr(got)
            if exp.lower().startswith("raises"):
                r.update(status="fail", detail=f"Expected {exp}, but it returned {actual}")
            elif not exp:
                r.update(status="pass", detail="No expected value given: the function ran without an error")
            else:
                try:
                    want = value(exp)
                except Exception as e:
                    want, r["detail"] = None, f"Couldn't read the expected value: {e}"
                    r["status"] = "error"
                if r.get("status") != "error":
                    ok = same(got, want)
                    r.update(status="pass" if ok else "fail", detail="" if ok else f"Expected {want!r}, got {actual}")
            r["actual"] = actual[:500]
        except Exception as e:
            sys.settrace(None)
            name = type(e).__name__
            r["actual"] = f"raises {name}: {e}"[:500]
            want = exp[6:].strip().split(":")[0].strip() if exp.lower().startswith("raises") else ""
            if want and (want == name or any(c.__name__ == want for c in type(e).__mro__)):
                r.update(status="pass", detail=f"Raised {name} as expected")
            else:
                tb = traceback.extract_tb(e.__traceback__)
                where = next((f"line {f.lineno}" for f in reversed(tb) if f.filename == mod.__file__), "")
                r.update(status="fail", detail=f"Unexpected {name}: {e}" + (f" ({where})" if where else ""))
        r["printed"] = out.getvalue()[-400:]
        r["lines"] = sorted(lines & set(stmts))
        results.append(r)
        all_lines |= lines
        all_arcs |= arcs

    covered = [l for l in stmts if l in all_lines]
    outcomes = []
    for b in branches:
        true = any(a == (b["line"], b["body"]) for a in all_arcs)
        false = any(a[0] == b["line"] and a[1] != b["body"] for a in all_arcs)
        outcomes.append({**b, "true": true, "false": false})
    taken = sum(o["true"] + o["false"] for o in outcomes)
    coverage = {
        "statements": len(stmts), "covered": len(covered), "missed": [l for l in stmts if l not in all_lines], "hit": covered,
        "statement_pct": round(100 * len(covered) / len(stmts)) if stmts else 100,
        "branches": 2 * len(outcomes), "branches_taken": taken,
        "branch_pct": round(100 * taken / (2 * len(outcomes))) if outcomes else 100, "branch_detail": outcomes,
    }
    print(json.dumps({"results": results, "coverage": coverage}), file=real_out)


if __name__ == "__main__":
    main()
