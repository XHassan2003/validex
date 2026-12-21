"""
Runs a full scan.

  1. Reads robots.txt and sitemap.xml, then follows links across the site.
  2. Several browser workers test pages at the same time.
  3. Every page gets the UI checks and/or the functional checks (the toggle).
  4. After the crawl: every link on the site is checked, plus site-wide
     checks (security headers, 404 handling, duplicate titles, orphan pages).
  5. Scores are calculated and everything is saved to SQLite.
"""
import os
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

from . import db, scoring, verdicts
from . import requirements as reqmod
from .steps import run_scenarios
from .checks import functional as fn
from .checks import ui
from .crawl import Scope, key, normalise, robots, sitemap_urls
from .rules import FUNCTIONAL_CATEGORIES, SEVERITIES, UI_CATEGORIES, info

ROOT = Path(__file__).resolve().parent
PROBE = (ROOT / "checks" / "probe.js").read_text(encoding="utf-8")
AXE = ROOT.parent / "vendor" / "axe.min.js"
PRESETS = {"quick": {"pages": 10, "workers": 2}, "standard": {"pages": 40, "workers": 3}, "deep": {"pages": 150, "workers": 4}}
DESKTOP = {"width": 1366, "height": 800}
PHONE = {"width": 375, "height": 740}


def result_status(severity):
    return "fail" if severity in ("critical", "serious") else "warn"


class Scan:
    def __init__(self, url, mode="both", depth="standard", settings=None):
        settings = settings or {}
        url = url.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        self.id = datetime.now().strftime("%y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        self.url = normalise(url)
        self.mode = mode if mode in ("ui", "functional", "both") else "both"
        self.depth = depth if depth in PRESETS else "standard"
        self.limit = int(settings.get("max_pages") or PRESETS[self.depth]["pages"])
        # each worker runs its own Chromium; VALIDEX_MAX_WORKERS caps them on small servers (512 MB free hosts)
        self.workers = max(1, min(PRESETS[self.depth]["workers"], int(os.environ.get("VALIDEX_MAX_WORKERS") or 99)))
        self.settings = {**settings, "max_pages": self.limit}
        self.ui = self.mode in ("ui", "both")
        self.fn = self.mode in ("functional", "both")
        self.dir = db.DATA / "scans" / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        # requirements: test only what was asked for; without them, the full scan runs
        self.reqs = settings.get("requirements") or []
        self.plan = reqmod.plan(self.reqs) if self.reqs else None
        self.focus = set(self.plan["rules"]) if self.plan else None
        if self.focus:
            self.focus.add("page-error")       # an unreachable page is always reported
        self.limits = {}
        include, exclude = settings.get("include", ""), settings.get("exclude", "")
        if self.plan:
            include = "\n".join([include] + self.plan["include"]).strip()
            exclude = "\n".join([exclude] + self.plan["exclude"]).strip()
            lim = self.plan["limits"]
            if "load_ms" in lim: self.limits["load_ms"] = (lim["load_ms"], lim["load_ms"] * 2)
            if "ttfb" in lim: self.limits["ttfb"] = (lim["ttfb"], lim["ttfb"] * 2)
            if "lcp" in lim: self.limits["lcp"] = (lim["lcp"], lim["lcp"] * 1.6)
            if "bytes" in lim: self.limits["bytes"] = (lim["bytes"], lim["bytes"] * 2.5)
            cats = {info(r)["category"] for r in self.focus}
            self.ui = bool(cats & set(UI_CATEGORIES))
            self.fn = "functionality" in cats
            self.settings["focused"] = True
        self.need_phone = self.ui and (self.focus is None or bool(self.focus & {"horizontal-scroll", "tap-target", "small-text"}))
        self.scope = Scope(self.url, include, exclude)
        self.lock = threading.Lock()
        self.queue, self.seen = deque(), set()
        self.taken = self.active = 0
        self.links = defaultdict(set)        # link url -> {page ids}
        self.inbound = defaultdict(int)      # page key -> number of pages linking to it
        self.statuses = {}                   # normalised url -> status of crawled pages
        self.page_ids = {}                   # page key -> page id
        self.titles = defaultdict(list)
        self.forms_done, self.buttons_done = set(), set()
        self.first_headers = None
        self.auth_state = None
        self.notes = []
        db.create_scan(self.id, self.url, urlparse(self.url).netloc, self.mode, self.depth, self.settings,
                       datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    # ------------------------------------------------------------------ helpers
    def progress(self, stage, current=""):
        db.update_scan(self.id, progress={"stage": stage, "current": current, "pages_done": len(self.page_ids),
                                          "pages_found": len(self.seen), "limit": self.limit})

    def enqueue(self, url, depth, parent, source):
        url = normalise(url)
        k = key(url)
        if k in self.seen or not self.scope.allows(url):
            return
        self.seen.add(k)
        self.queue.append((url, depth, parent, source))

    def wants(self, *rules):
        return self.focus is None or bool(self.focus & set(rules))

    def store(self, page_id, evaluated, findings, cats):
        """Turns evaluated rules + findings into results rows and issue rows."""
        if self.focus is not None:
            evaluated = [e for e in evaluated if e in self.focus]
            findings = [f for f in findings if f["rule"] in self.focus]
        failed = {}
        issue_rows = []
        for f in findings:
            r = info(f["rule"])
            if r["category"] not in cats:
                continue
            sev = f.get("severity") or r["severity"]
            prev = failed.get(f["rule"])
            failed[f["rule"]] = sev if not prev else min(prev, sev, key=SEVERITIES.index)
            for it in f["items"][:25]:
                issue_rows.append((self.id, page_id, f["rule"], r["category"], sev, r["title"], r["fix"],
                                   it.get("selector", ""), it.get("snippet", ""), it.get("detail", ""), it.get("crop")))
        result_rows = []
        for rid in dict.fromkeys(list(evaluated) + list(failed)):
            r = info(rid)
            if r["category"] not in cats:
                continue
            result_rows.append((self.id, page_id, rid, r["category"], result_status(failed[rid]) if rid in failed else "pass"))
        db.add_results(result_rows)
        db.add_issues(issue_rows)

    # ------------------------------------------------------------------ main
    def run(self):
        t0 = time.time()
        try:
            self.progress("Reading robots.txt and sitemap")
            disallow, maps = robots(self.url, self.settings.get("respect_robots", True))
            self.scope.disallow = disallow
            self.enqueue(self.url, 0, None, "start")
            for u in sitemap_urls(self.url, maps):
                self.enqueue(u, 1, None, "sitemap")
            if self.settings.get("login_url"):
                self.login()
            if self.focus is None or self.focus:
                self.progress("Testing pages")
                threads = [threading.Thread(target=self.worker, args=(i,), daemon=True) for i in range(self.workers)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.site_checks()
            scen = {}
            if self.plan and self.plan["scenarios"]:
                self.progress("Running test scenarios")
                scen = run_scenarios(self.url, self.plan["scenarios"], self.dir, self.auth_state,
                                     on_progress=lambda rid: self.progress("Running test scenarios", rid))
            self.progress("Scoring")
            scoring.compute(self.id)
            if self.reqs:
                self.progress("Checking requirements")
                verdicts.evaluate(self.id, self.reqs, scen)
            db.update_scan(self.id, status="done")
        except Exception as exc:
            db.update_scan(self.id, status="error", error=f"{type(exc).__name__}: {exc}")
            try:
                scoring.compute(self.id)
            except Exception:
                pass
        db.update_scan(self.id, finished=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       progress={"stage": "Finished", "pages_done": len(self.page_ids), "pages_found": len(self.seen),
                                 "limit": self.limit, "seconds": round(time.time() - t0), "notes": self.notes})
        return self.id

    def login(self):
        s = self.settings
        self.progress("Logging in", s["login_url"])
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(ignore_https_errors=True)
            p = ctx.new_page()
            try:
                p.goto(s["login_url"], wait_until="load", timeout=30000)
                p.fill(s.get("user_selector") or "input[type=email],input[name*=user],input[name*=email]", s.get("username", ""))
                p.fill(s.get("pass_selector") or "input[type=password]", s.get("password", ""))
                if s.get("submit_selector"):
                    p.click(s["submit_selector"])
                else:
                    p.keyboard.press("Enter")
                p.wait_for_load_state("load", timeout=10000)
                p.wait_for_timeout(800)
                path = self.dir / "auth.json"
                ctx.storage_state(path=str(path))
                self.auth_state = str(path)
                still = p.locator("input[type=password]").count()
                self.notes.append("Logged in" if not still else "Login may have failed: a password field is still on the page")
            except Exception as exc:
                self.notes.append("Login failed: " + str(exc).splitlines()[0][:150])
            b.close()

    def worker(self, n):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            common = {"ignore_https_errors": True}
            if self.auth_state:
                common["storage_state"] = self.auth_state
            desk = browser.new_context(viewport=DESKTOP, **common)
            desk.add_init_script(ui.VITALS_INIT)
            phone = browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True, **common) if self.need_phone else None
            while True:
                with self.lock:
                    if self.taken >= self.limit or (not self.queue and self.active == 0):
                        break
                    if not self.queue:
                        job = None
                    else:
                        job = self.queue.popleft()
                        self.taken += 1
                        self.active += 1
                if job is None:
                    time.sleep(0.2)
                    continue
                try:
                    self.test_page(browser, desk, phone, *job)
                except Exception as exc:
                    self.notes.append(f"{job[0]}: {str(exc).splitlines()[0][:150]}")
                finally:
                    with self.lock:
                        self.active -= 1
            browser.close()

    # ------------------------------------------------------------------ one page
    def test_page(self, browser, desk, phone, url, depth, parent, source):
        path = urlparse(url).path or "/"
        self.progress("Testing pages", path)
        page = desk.new_page()
        errors, failed_res, main = [], [], {}
        page.on("pageerror", lambda e: errors.append(str(e).splitlines()[0][:200]))
        page.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" and "Failed to load resource" not in m.text else None)

        def on_resp(r):
            try:
                if r.request.resource_type == "document" and r.frame == page.main_frame:
                    main.setdefault("status", r.status)
                    main.setdefault("headers", r.headers)
                elif r.status >= 400:
                    failed_res.append(f"{r.status} {r.request.resource_type}: {r.url}")
            except Exception:
                pass
        page.on("response", on_resp)
        page.on("requestfailed", lambda r: failed_res.append(f"failed {r.resource_type}: {r.url}"))

        rec = {"url": url, "path": path, "depth": depth, "parent": parent, "source": source}
        try:
            resp = page.goto(url, wait_until="load", timeout=30000)
        except Exception as exc:
            rec.update(status=0, error=("Timed out after 30 s" if isinstance(exc, PWTimeout) else str(exc).splitlines()[0][:200]))
            pid = db.add_page(self.id, rec)
            with self.lock:
                self.page_ids[key(url)] = pid
                self.statuses[url] = "no response"
            self.store(pid, ["page-error"], [{"rule": "page-error", "items": [{"detail": rec["error"]}]}], FUNCTIONAL_CATEGORIES)
            page.close()
            return
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except PWTimeout:
            pass
        status = resp.status if resp else main.get("status")
        rec["status"] = status
        final = normalise(page.url)
        if self.first_headers is None and resp:
            self.first_headers = (url, resp.headers)

        if status and status >= 400:
            pid = db.add_page(self.id, {**rec, "title": page.title()})
            with self.lock:
                self.page_ids[key(url)] = pid
                self.statuses[url] = status
            if source in ("start", "sitemap"):      # nothing links here, so report the page itself
                self.store(pid, ["page-error"], [{"rule": "page-error", "items": [{"detail": f"HTTP {status} (found in the {source})"}]}], FUNCTIONAL_CATEGORIES)
            page.close()
            return

        probe = page.evaluate(PROBE)
        vitals = page.evaluate("() => window.__qc || {}")
        perf = probe["perf"]
        rec.update(title=probe["title"], load_ms=perf.get("load"), ttfb=perf.get("ttfb"),
                   lcp=round(vitals.get("lcp") or 0) or None, cls=round(vitals.get("cls") or 0, 3),
                   bytes=perf.get("bytes"), requests=perf.get("requests"),
                   extra={"h1": probe["h1"], "description": probe["description"], "forms": len(probe["forms"]),
                          "links": len(probe["links"]), "images": len(probe["images"]), "heaviest": perf.get("heaviest", [])[:5],
                          "form_list": [{"selector": f["selector"], "fields": f["fields"], "required": f["required"], "index": f["index"]} for f in probe["forms"]],
                          "redirected_to": final if key(final) != key(url) else None})

        evaluated, findings, cats = [], [], []
        if self.ui:
            cats += UI_CATEGORIES
            axe = None
            if AXE.exists() and self.focus is None:
                try:
                    page.add_script_tag(path=str(AXE))
                    axe = page.evaluate("() => axe.run(document, {resultTypes: ['violations']})")
                except Exception:
                    axe = None
            m = None
            if phone:
                mp = phone.new_page()
                try:
                    mp.goto(url, wait_until="load", timeout=30000)
                    m = mp.evaluate(ui.MOBILE_JS)
                    mp.screenshot(path=str(self.dir / f"{len(self.seen)}_{abs(hash(url)) % 10**8}_m.jpg"), type="jpeg", quality=60)
                    rec.setdefault("shots", {})["mobile"] = f"{len(self.seen)}_{abs(hash(url)) % 10**8}_m.jpg"
                except Exception:
                    pass
                mp.close()
            for e, f in (ui.accessibility(probe, axe), ui.performance(perf, vitals.get("lcp"), vitals.get("cls"), probe["images"], self.limits),
                         ui.seo(probe), ui.mobile(probe, m), ui.security_page(url, probe)):
                evaluated += e
                findings += f
        if self.fn:
            cats += FUNCTIONAL_CATEGORIES
            evaluated += ["js-error", "failed-resource", "broken-image", "broken-link", "redirect-chain"]
            if errors:
                findings.append({"rule": "js-error", "items": [{"selector": "", "snippet": e, "detail": ""} for e in dict.fromkeys(errors)]})
            broken = [i for i in probe["images"] if i["broken"]]
            if broken:
                findings.append({"rule": "broken-image", "items": [{"selector": i["selector"], "snippet": i["src"], "detail": "Image did not load"} for i in broken]})
            other = [r for r in dict.fromkeys(failed_res) if " img" not in r and " image" not in r]
            if other:
                findings.append({"rule": "failed-resource", "items": [{"selector": "", "snippet": r, "detail": ""} for r in other]})

        # screenshots: page + a crop of the first problem element of each rule
        name = f"{len(self.seen)}_{abs(hash(url)) % 10**8}"
        try:
            page.screenshot(path=str(self.dir / f"{name}_d.jpg"), type="jpeg", quality=60)
            rec.setdefault("shots", {})["desktop"] = f"{name}_d.jpg"
        except Exception:
            pass
        crops = 0
        for f in findings:
            if crops >= 8:
                break
            it = next((i for i in f["items"] if i.get("selector") and i["selector"] not in ("html", "body", "head > title")), None)
            if not it:
                continue
            try:
                loc = page.locator(it["selector"]).first
                box = loc.bounding_box(timeout=1200)
                if box and 2 < box["width"] and 2 < box["height"] < 700:
                    fname = f"{name}_c{crops}.jpg"
                    loc.screenshot(path=str(self.dir / fname), type="jpeg", quality=70, timeout=2000)
                    it["crop"] = fname
                    crops += 1
            except Exception:
                pass
        page.close()

        pid = db.add_page(self.id, rec)
        self.store(pid, evaluated, findings, cats)

        with self.lock:
            self.page_ids[key(url)] = pid
            self.statuses[url] = status
            self.titles[probe["title"]].append(pid)
            for l in probe["links"]:
                u = normalise(l["href"])
                self.links[u].add(pid)
                if self.scope.allows(u):
                    self.inbound[key(u)] += 1
                if depth < 6:
                    self.enqueue(u, depth + 1, url, "link")
            forms = []
            for f in probe["forms"]:
                sig = (normalise(f["action"] or url), tuple(f["fields"]))
                if f["visible"] and sig not in self.forms_done and len(forms) < 3:
                    self.forms_done.add(sig)
                    forms.append(f)
            buttons = []
            for b in probe["buttons"]:
                if b["text"] not in self.buttons_done and len(buttons) < 5:
                    self.buttons_done.add(b["text"])
                    buttons.append(b)

        if not self.wants("form-no-validation", "form-error", "form-no-feedback"):
            forms = []
        if not self.wants("button-error"):
            buttons = []
        if self.fn and (forms or buttons):
            ev, fd = [], []
            for f in forms:
                e, x = fn.test_form(desk, url, f)
                ev += e
                fd += x
            for b in buttons:
                e, x = fn.test_button(desk, url, b)
                ev += e
                fd += x
            self.store(pid, ev, fd, FUNCTIONAL_CATEGORIES)
        db.update_page(pid, shots=rec.get("shots", {}))

    # ------------------------------------------------------------------ whole site
    def site_checks(self):
        if self.fn and self.wants("broken-link", "redirect-chain"):
            self.progress("Checking every link", f"{len(self.links)} links")
            known = {u: s for u, s in self.statuses.items()}
            checked = fn.check_links(list(self.links), known)
            (self.dir / "links.json").write_text(__import__("json").dumps(
                {u: {"status": st, "hops": h, "internal": self.scope.allows(u)} for u, (st, h) in checked.items()}), encoding="utf-8")
            per_page = defaultdict(lambda: {"broken-link": [], "redirect-chain": []})
            for u, (status, hops) in checked.items():
                bad = status == "no response" or (isinstance(status, int) and status >= 400)
                for pid in self.links[u]:
                    if bad:
                        internal = self.scope.allows(u) or urlparse(u).netloc == self.scope.host
                        per_page[pid]["broken-link"].append({"selector": f'a[href*="{urlparse(u).path or u}"]' if internal else "",
                                                             "snippet": u, "detail": f"{'Internal' if internal else 'External'} link returns {status}",
                                                             "_sev": "critical" if internal else "serious"})
                    elif hops > 2:
                        per_page[pid]["redirect-chain"].append({"selector": "", "snippet": u, "detail": f"{hops} redirects"})
            rows, results = [], []
            for pid, d in per_page.items():
                for rid, items in d.items():
                    if not items:
                        continue
                    r = info(rid)
                    sevs = [it.pop("_sev", r["severity"]) for it in items]
                    for it, sev in list(zip(items, sevs))[:25]:
                        rows.append((self.id, pid, rid, r["category"], sev, r["title"], r["fix"], it["selector"], it["snippet"], it["detail"], None))
                    results.append((pid, rid, min(sevs, key=SEVERITIES.index)))
            db.add_issues(rows)
            for pid, rid, sev in results:     # flip the earlier "pass" for these rules
                db.x("UPDATE results SET status=? WHERE scan_id=? AND page_id=? AND rule=?", (result_status(sev), self.id, pid, rid))
        if self.fn and self.wants("soft-404", "no-404-page"):
            self.progress("Checking 404 handling")
            ev, fd = fn.not_found_check(self.url)
            self.store(None, ev, fd, FUNCTIONAL_CATEGORIES)
        if self.ui:
            if self.first_headers:
                ev, fd = ui.security_headers(*self.first_headers)
                self.store(None, ev, fd, UI_CATEGORIES)
            dup = [(t, ids) for t, ids in self.titles.items() if t and len(ids) > 1]
            for t, ids in dup:
                for pid in ids:
                    self.store(pid, ["duplicate-title"], [{"rule": "duplicate-title",
                                                           "items": [{"selector": "head > title", "snippet": t, "detail": f"Also used by {len(ids) - 1} other page(s)"}]}], UI_CATEGORIES)
            dup_ids = {pid for _, ids in dup for pid in ids}
            for pid in ({pid for ids in self.titles.values() for pid in ids} if self.wants("duplicate-title") else ()):
                if pid not in dup_ids:
                    db.add_results([(self.id, pid, "duplicate-title", "seo", "pass")])
            for p in db.q("SELECT id, url, source, status FROM pages WHERE scan_id=?", (self.id,)):
                if p["source"] == "sitemap" and p["status"] and p["status"] < 400 and self.inbound.get(key(p["url"]), 0) == 0:
                    self.store(p["id"], ["orphan-page"], [{"rule": "orphan-page", "items": [{"selector": "", "snippet": p["url"], "detail": "Listed in sitemap.xml but no page links to it"}]}], UI_CATEGORIES)


def start(url, mode, depth, settings):
    s = Scan(url, mode, depth, settings)
    threading.Thread(target=s.run, daemon=True).start()
    return s.id
