"""
Functional checks: forms (empty / invalid / valid input), stand-alone buttons,
every link on the site, redirect chains and 404 handling.
"""
import random
import string
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse

import requests
from playwright.sync_api import TimeoutError as PWTimeout

SAMPLE = {"email": "qa.test@example.com", "number": "5", "tel": "03001234567", "url": "https://example.com",
          "password": "Test1234!", "date": "2026-01-15", "search": "test", "text": "Test", "": "Test"}
INVALID = {"email": "not-an-email", "number": "abc", "url": "not a url", "tel": "abc"}
UA = {"User-Agent": "Mozilla/5.0 QuickCheckPro/1.0 (+automated testing)"}

FILL_JS = """([i, sample]) => {
  const f = document.forms[i]; let n = 0;
  f.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),select,textarea').forEach(el => {
    const t = (el.type || '').toLowerCase(); if (el.disabled || el.readOnly) return;
    if (t === 'checkbox' || t === 'radio') el.checked = true;
    else if (el.tagName === 'SELECT') { if (el.options.length > 1) el.selectedIndex = 1; }
    else if (el.tagName === 'TEXTAREA') el.value = 'Automated test message from QuickCheck Pro.';
    else if (sample[t] !== undefined) el.value = sample[t];
    else if (t !== 'file') el.value = sample['text'] || 'Test';
    el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); n++;
  }); return n; }"""

SUBMIT_JS = """(i) => { const f = document.forms[i];
  const b = f.querySelector('button[type=submit],input[type=submit],button:not([type])');
  if (b) { b.click(); return 'button'; } f.requestSubmit ? f.requestSubmit() : f.submit(); return 'script'; }"""


class Watch:
    """Remembers errors and the main document status while we interact with a page."""

    def __init__(self, page):
        self.page, self.errors, self.status = page, [], None
        page.on("pageerror", lambda e: self.errors.append(str(e).splitlines()[0][:200]))
        page.on("response", self._r)

    def _r(self, r):
        try:
            if r.request.resource_type == "document" and r.frame == self.page.main_frame:
                self.status = r.status
        except Exception:
            pass

    def reset(self):
        self.errors.clear()
        self.status = None

    def settle(self):
        try:
            self.page.wait_for_load_state("load", timeout=6000)
        except PWTimeout:
            pass
        self.page.wait_for_timeout(600)


def test_form(ctx, url, form):
    """Returns (evaluated, findings) for one form."""
    page = ctx.new_page()
    page.set_default_timeout(6000)
    w = Watch(page)
    findings, sel = [], form["selector"] or f"form:nth-of-type({form['index'] + 1})"
    name = f"Form {sel}"
    try:
        # 1. empty
        page.goto(url, wait_until="load", timeout=30000)
        w.reset()
        before, start = page.inner_text("body"), page.url
        page.evaluate(SUBMIT_JS, form["index"])
        w.settle()
        invalid = page.evaluate("(i) => document.forms[i] ? document.forms[i].querySelectorAll(':invalid').length : 0", form["index"]) if page.url == start else 0
        if w.status and w.status >= 400:
            findings.append({"rule": "form-error", "items": [{"selector": sel, "snippet": f"{form['method'].upper()} {form['action']}",
                                                              "detail": f"Submitting it empty returned HTTP {w.status}"}]})
        elif not invalid and form["fields"] and page.url != start:
            findings.append({"rule": "form-no-validation", "items": [{"selector": sel, "snippet": f"{len(form['fields'])} field(s): {', '.join(form['fields'][:5])}",
                                                                      "detail": "Submitted with every field empty and the site accepted it"}]})
        elif not invalid and form["fields"] and page.inner_text("body") == before and not w.errors:
            findings.append({"rule": "form-no-validation", "severity": "minor",
                             "items": [{"selector": sel, "snippet": ", ".join(form["fields"][:5]), "detail": "Nothing happened when submitted empty: no message, no validation"}]})
        # 2. invalid values (only for fields with a format)
        page.goto(url, wait_until="load", timeout=30000)
        typed = page.evaluate(FILL_JS, [form["index"], {**SAMPLE, **INVALID}])
        if any(t in INVALID for t in form.get("types", [])) and typed:
            start = page.url
            page.evaluate(SUBMIT_JS, form["index"])
            w.settle()
            bad = page.evaluate("(i) => document.forms[i] ? document.forms[i].querySelectorAll(':invalid').length : 0", form["index"]) if page.url == start else 0
            if not bad and page.url != start:
                findings.append({"rule": "form-no-validation", "items": [{"selector": sel, "snippet": "Typed “not-an-email” / letters into a number field",
                                                                          "detail": "Invalid values were accepted"}]})
        # 3. valid values
        page.goto(url, wait_until="load", timeout=30000)
        w.reset()
        page.evaluate(FILL_JS, [form["index"], SAMPLE])
        before, start = page.inner_text("body"), page.url
        page.evaluate(SUBMIT_JS, form["index"])
        w.settle()
        moved = page.url != start
        if w.status and w.status >= 400:
            findings.append({"rule": "form-error", "items": [{"selector": sel, "snippet": f"{form['method'].upper()} {form['action']}",
                                                              "detail": f"Submitting it filled in returned HTTP {w.status}"}]})
        elif w.errors and not moved:
            findings.append({"rule": "form-error", "items": [{"selector": sel, "snippet": w.errors[0], "detail": "JavaScript error after submitting"}]})
        elif not moved and page.inner_text("body") == before:
            findings.append({"rule": "form-no-feedback", "items": [{"selector": sel, "snippet": ", ".join(form["fields"][:5]), "detail": "Filled in and submitted; nothing on the page changed"}]})
    except Exception as exc:
        findings.append({"rule": "form-error", "severity": "moderate", "items": [{"selector": sel, "snippet": "", "detail": "Couldn't test this form: " + str(exc).splitlines()[0][:150]}]})
    page.close()
    return ["form-no-validation", "form-error", "form-no-feedback"], findings


def test_button(ctx, url, button):
    page = ctx.new_page()
    page.set_default_timeout(5000)
    w = Watch(page)
    out = []
    try:
        page.goto(url, wait_until="load", timeout=30000)
        w.reset()
        page.locator(button["selector"]).first.click(timeout=4000)
        w.settle()
        if w.errors:
            out.append({"rule": "button-error", "items": [{"selector": button["selector"], "snippet": f"“{button['text']}”", "detail": w.errors[0]}]})
        elif w.status and w.status >= 400:
            out.append({"rule": "button-error", "items": [{"selector": button["selector"], "snippet": f"“{button['text']}”", "detail": f"Opened a page with HTTP {w.status}"}]})
    except Exception:
        pass     # hidden or covered buttons are skipped rather than reported
    page.close()
    return ["button-error"], out


# ---------------------------------------------------------------- links
def _check(url):
    try:
        r = requests.head(url, headers=UA, timeout=8, allow_redirects=True)
        if r.status_code in (403, 405, 501) or r.status_code >= 500:
            r = requests.get(url, headers=UA, timeout=10, allow_redirects=True, stream=True)
            r.close()
        return url, r.status_code, len(r.history)
    except requests.RequestException as e:
        return url, "no response", 0


def check_links(urls, known=None, workers=8, limit=400):
    """known: {url: status} for pages already visited. Returns {url: (status, redirects)}."""
    known = known or {}
    out = {u: (s, 0) for u, s in known.items() if u in urls}
    todo = [u for u in urls if u not in out][:limit]
    with ThreadPoolExecutor(workers) as pool:
        for u, s, hops in pool.map(_check, todo):
            out[u] = (s, hops)
    return out


def not_found_check(base_url):
    """Asks for a page that can't exist and checks the site answers 404."""
    junk = "qc-missing-" + "".join(random.choices(string.ascii_lowercase, k=8))
    url = urljoin(base_url.rstrip("/") + "/", junk)
    try:
        r = requests.get(url, headers=UA, timeout=10)
    except requests.RequestException:
        return ["soft-404"], []
    if r.status_code == 200:
        return ["soft-404", "no-404-page"], [{"rule": "soft-404", "items": [{"selector": "", "snippet": "Any made-up address, e.g. " + base_url.rstrip("/") + "/does-not-exist", "detail": "A made-up URL returned HTTP 200 instead of 404"}]}]
    if r.status_code == 404 and "<a " not in r.text.lower():
        return ["soft-404", "no-404-page"], [{"rule": "no-404-page", "items": [{"selector": "", "snippet": "The page shown for missing addresses", "detail": "The 404 page has no links back into the site"}]}]
    return ["soft-404", "no-404-page"], []


def same_site(url, base):
    a, b = urlparse(url), urlparse(base)
    return a.netloc == b.netloc and a.path.startswith(b.path.rstrip("/") or "/")
