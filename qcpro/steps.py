"""
Runs step-by-step test scenarios (from requirements or imported test cases)
in Chromium, taking a screenshot after every step as evidence.
"""
import time
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

ACTIONS = ["goto", "click", "fill", "press", "select", "check", "hover", "wait",
           "expect_text", "expect_visible", "expect_hidden", "expect_title", "expect_url", "expect_count"]

# guesses used by the "log in with … / …" and "search for …" shortcuts
USER_FIELD = "input[type=email], input[name*=user i], input[id*=user i], input[name*=email i], input[name*=login i], input[type=text]"
PASS_FIELD = "input[type=password]"
SUBMIT = "button[type=submit], input[type=submit], form button"
SEARCH_FIELD = "input[type=search], input[name=q], input[name*=search i], input[id*=search i], input[id=q]"


def absolute(base, where):
    if where.startswith(("http://", "https://")):
        return where
    return urljoin(base.rstrip("/") + "/", where.lstrip("/"))


def do(page, base, step, timeout=6000):
    a, t, v = step["action"], step.get("target", ""), str(step.get("value", ""))
    loc = lambda: page.locator(t).first
    if a == "goto":
        url = absolute(base, v or t or "/")
        r = page.goto(url, wait_until="load")
        if r and r.status >= 400:
            raise AssertionError(f"{url} returned HTTP {r.status}")
        return f"Opened {url}"
    if a == "click":
        loc().click(timeout=timeout)
        try:
            page.wait_for_load_state("load", timeout=3000)
        except PWTimeout:
            pass
        page.wait_for_timeout(300)
        return "Clicked"
    if a in ("fill", "select") and t.startswith('text="'):
        # a quoted name means "the field labelled / placeholdered / named like this"
        name = t[6:-1]
        field = page.get_by_label(name).or_(page.get_by_placeholder(name)).or_(page.locator(f'[name="{name}" i]')).first
        field.fill(v, timeout=timeout) if a == "fill" else field.select_option(label=v, timeout=timeout)
        return f"Typed “{v}” into {name}" if a == "fill" else f"Selected “{v}”"
    if a == "fill":
        loc().fill(v, timeout=timeout)
        return f"Typed “{v}”"
    if a == "press":
        (page.keyboard.press(v or "Enter") if t in ("", "body") else loc().press(v or "Enter", timeout=timeout))
        page.wait_for_timeout(400)
        return f"Pressed {v or 'Enter'}"
    if a == "select":
        loc().select_option(label=v, timeout=timeout)
        return f"Selected “{v}”"
    if a == "check":
        loc().check(timeout=timeout)
        return "Ticked"
    if a == "hover":
        loc().hover(timeout=timeout)
        return "Hovered"
    if a == "wait":
        page.wait_for_timeout(int(float(v or 1000)))
        return f"Waited {v or 1000} ms"
    if a == "expect_visible":
        loc().wait_for(state="visible", timeout=timeout)
        return "Is visible"
    if a == "expect_hidden":
        page.locator(t).first.wait_for(state="hidden", timeout=timeout)
        return "Is not visible"
    if a == "expect_text":
        target = page.locator(t or "body").first
        target.wait_for(state="attached", timeout=timeout)
        end, text = time.time() + timeout / 1000, ""
        while time.time() < end:
            text = target.inner_text()
            if v.lower() in text.lower():
                return f"Found “{v}”"
            page.wait_for_timeout(200)
        raise AssertionError(f"Expected “{v}”, but the text was “{' '.join(text.split())[:140]}”")
    if a == "expect_title":
        title = page.title()
        if v.lower() not in title.lower():
            raise AssertionError(f"Expected the title to contain “{v}”, but it is “{title}”")
        return f"Title is “{title}”"
    if a == "expect_url":
        page.wait_for_timeout(250)
        if v not in page.url:
            raise AssertionError(f"Expected the URL to contain “{v}”, but it is {page.url}")
        return f"URL is {page.url}"
    if a == "expect_count":
        n = page.locator(t).count()
        if n != int(v or 0):
            raise AssertionError(f"Expected {v} element(s) matching {t}, found {n}")
        return f"{n} found"
    raise AssertionError(f"Unknown action “{a}”")


def run_scenarios(base, scenarios, out_dir, auth_state=None, on_progress=None):
    """scenarios: [{"rid", "steps"}]. Returns {rid: {"status", "steps", "ms", "errors"}}."""
    results = {}
    if not scenarios:
        return results
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for si, sc in enumerate(scenarios):
            if on_progress:
                on_progress(sc["rid"])
            kw = {"viewport": {"width": 1280, "height": 760}, "ignore_https_errors": True}
            if auth_state:
                kw["storage_state"] = auth_state
            ctx = browser.new_context(**kw)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e).splitlines()[0][:200]))
            steps = list(sc["steps"])[:30]
            if not steps or steps[0]["action"] != "goto":
                steps.insert(0, {"action": "goto", "target": "", "value": "/"})
            rows, failed, t0 = [], False, time.perf_counter()
            for i, st in enumerate(steps):
                row = {"action": st["action"], "target": st.get("target", ""), "value": str(st.get("value", "")), "status": "skip", "detail": "", "shot": None}
                rows.append(row)
                if failed:
                    row["detail"] = "Not run: an earlier step failed"
                    continue
                try:
                    row["detail"] = do(page, base, st)
                    row["status"] = "pass"
                except AssertionError as e:
                    row["status"], row["detail"], failed = "fail", str(e), True
                except PWTimeout:
                    row["status"], failed = "fail", True
                    row["detail"] = f"Couldn't find {st.get('target') or 'the element'} on the page within 6 s"
                except Exception as e:
                    row["status"], failed = "fail", True
                    row["detail"] = str(e).splitlines()[0][:220]
                try:
                    name = f"req_{sc['rid']}_{si}_{i}.jpg".replace(" ", "_")
                    page.screenshot(path=str(out_dir / name), type="jpeg", quality=62)
                    row["shot"] = name
                except Exception:
                    pass
            results[sc["rid"]] = {"status": "fail" if failed else "pass", "steps": rows,
                                  "ms": round((time.perf_counter() - t0) * 1000), "errors": errors}
            ctx.close()
        browser.close()
    return results
