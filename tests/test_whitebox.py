"""
Tests for Validex's own white-box engine, run against the practice app in demo_code/.
They check that the deliberate bugs are found, so CI notices if analysis, function
running, coverage or route discovery ever break.

    pytest tests/test_whitebox.py
"""
import pytest

from qcpro import whitebox

USER = {"id": 0}


@pytest.fixture(scope="module")
def cb():
    c = whitebox.demo(USER)
    yield c
    whitebox.delete(c["id"])          # removes Validex's record only; demo_code/ is never touched


def rules(cb):
    return {i["rule"] for i in cb["analysis"]["issues"]}


def test_finds_security_problems(cb):
    assert {"sql-string", "eval-exec", "hardcoded-secret", "debug-true", "bare-except"} <= rules(cb)


def test_lists_functions_with_complexity(cb):
    fns = {f["id"]: f for f in cb["analysis"]["functions"]}
    assert fns["library:calculate_fine"]["complexity"] == 5
    assert fns["library:is_valid_isbn"]["complexity"] >= 5


def test_discovers_routes_with_blueprint_prefix(cb):
    paths = {(r["method"], r["path"]) for r in cb["analysis"]["routes"]}
    assert ("GET", "/demo/api/fine") in paths
    assert ("POST", "/demo/api/login") in paths
    fine = next(r for r in cb["analysis"]["routes"] if r["path"] == "/demo/api/fine")
    assert "days" in fine["numeric"]


def test_function_run_catches_boundary_bug(cb):
    res = whitebox.run_cases(cb["id"], "library:calculate_fine", [
        {"key": "ok", "inputs": "10, 'public'", "expected": "100"},
        {"key": "boundary", "inputs": "1, 'public'", "expected": "10"},
        {"key": "negative", "inputs": "-1", "expected": "raises ValueError"},
    ])
    by = {r["key"]: r["status"] for r in res["results"]}
    assert by == {"ok": "pass", "boundary": "fail", "negative": "pass"}
    assert res["coverage"]["statement_pct"] < 100           # the staff branch was never run
    assert 0 < res["coverage"]["branch_pct"] < 100


def test_infinite_loop_is_stopped(tmp_path):
    f = tmp_path / "loop.py"
    f.write_text("def spin(n):\n    while True:\n        n += 1\n", encoding="utf-8")
    c = whitebox.link(USER, str(f))
    try:
        res = whitebox.run_cases(c["id"], "loop:spin", [{"key": 1, "inputs": "1", "expected": "1"}])
        assert res["results"][0]["status"] == "error"
    finally:
        whitebox.delete(c["id"])
