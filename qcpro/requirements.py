"""
Turns what the user wants tested into concrete tests.

Three sources, which can be mixed:
  1. Plain English, one requirement per line ("R3: The contact form must reject empty input")
  2. A checklist of rule ids
  3. An imported file: .txt (one requirement per line), .csv (a "requirement" column,
     or step-by-step test cases with case_id,title,action,target,value), or .json

Each requirement becomes one of:
  kind "checks"    run these rules (optionally only on matching pages, with custom limits)
  kind "scenario"  run these steps in the browser
  kind "scope"     limit which pages are scanned
  kind "unknown"   not understood: shown to the user, not run
"""
import csv
import io
import json
import re

from .rules import R, info
from .steps import ACTIONS, PASS_FIELD, SEARCH_FIELD, SUBMIT, USER_FIELD

A11Y = ["image-alt", "label", "button-name", "link-name", "color-contrast", "html-has-lang", "heading-order",
        "duplicate-id", "empty-heading", "landmark-main", "tabindex"]
PERF = ["slow-load", "slow-server", "lcp", "cls", "page-weight", "request-count", "large-image"]
SEO = ["title-missing", "title-length", "duplicate-title", "meta-description", "h1-missing", "h1-multiple",
       "canonical", "social-tags", "noindex", "orphan-page"]
MOBILE = ["viewport", "horizontal-scroll", "tap-target", "small-text"]
SECURITY = ["not-https", "mixed-content", "header-csp", "header-frame", "header-nosniff", "header-hsts",
            "header-referrer", "server-banner"]
FUNC = ["page-error", "broken-link", "redirect-chain", "js-error", "failed-resource", "broken-image",
        "form-no-validation", "form-error", "form-no-feedback", "button-error", "soft-404", "no-404-page"]

# (pattern, rules). Every pattern that matches adds its rules.
VOCAB = [
    (r"\balt\b|alt[- ]?text|alternative text|image descriptions?|describe[sd]? images?", ["image-alt"]),
    (r"\blabel", ["label"]),
    (r"contrast|readable colou?r|hard to read", ["color-contrast"]),
    (r"buttons?\b.*\b(names?|text|labels?)\b|empty buttons?|icon buttons?", ["button-name"]),
    (r"links?\b.*\b(names?|text)\b|empty links?", ["link-name"]),
    (r"\b(page )?lang(uage)? (attribute|set|tag)|\bhtml lang\b|lang attribute", ["html-has-lang"]),
    (r"heading (order|levels?|structure|hierarchy)|skipped headings?", ["heading-order", "empty-heading"]),
    (r"duplicate ids?", ["duplicate-id"]),
    (r"tab ?index|keyboard order", ["tabindex"]),
    (r"accessib|wcag|a11y|screen ?readers?|disab", A11Y),
    (r"broken links?|dead links?|links? (should |must |all )?(work|are working|not (be )?broken|resolve)|no 404 links?|all links", ["broken-link"]),
    (r"redirect", ["redirect-chain"]),
    (r"javascript|\bjs\b|console( errors?)?|script errors?", ["js-error"]),
    (r"broken images?|missing images?|images? (should |must |all )?(load|display|show|appear)|images? (are|is) not broken|all images", ["broken-image"]),
    (r"(files?|resources?|assets?|scripts?|styles?|css|fonts?) (should |must )?(load|fail)|failed (files|resources|requests)", ["failed-resource"]),
    (r"\bforms?\b|submission|submit", ["form-no-validation", "form-error", "form-no-feedback"]),
    (r"buttons? (should |must )?(work|click|respond)|clicking buttons?", ["button-error"]),
    (r"404 page|not[- ]found page|missing pages? (should |must )?(return|show)|soft 404", ["soft-404", "no-404-page"]),
    (r"pages? (should |must )?(open|load without errors?|return 200|not error)|server errors?|5\d\d|error pages?|pages? (are|is) (up|reachable|available)", ["page-error", "broken-link"]),
    (r"\bload(s|ing)? (in|within|under|faster|quick)|load ?time|loading speed|\bfast\b|\bspeed\b|\bslow\b|performance|perform well", ["slow-load", "slow-server", "lcp"]),
    (r"\blcp\b|largest contentful|main content (appears|shows)", ["lcp"]),
    (r"layout shift|\bcls\b|jump(s|ing)? (while|when) loading", ["cls"]),
    (r"page (size|weight)|heavy|\b\d+(\.\d+)? ?(mb|kb)\b|download size", ["page-weight", "large-image"]),
    (r"image (size|weight)|oversized images?|large images?|compress", ["large-image"]),
    (r"(number of |too many )requests", ["request-count"]),
    (r"server (response|time)|\bttfb\b|time to first byte", ["slow-server"]),
    (r"\btitles?\b(?! contains)", ["title-missing"]),
    (r"titles?\b.*\b(length|short|long|characters?|chars?)\b|\b(short|long)\b.*\btitles?", ["title-length"]),
    (r"\b(unique|duplicate|same|different|distinct)\b.*\btitles?|\btitles?\b.*\b(unique|different|distinct|duplicated?)\b", ["duplicate-title"]),
    (r"meta description|\bdescriptions?\b", ["meta-description"]),
    (r"\bh1\b|main heading|one heading", ["h1-missing", "h1-multiple"]),
    (r"\bseo\b|search engines?|google|indexing", SEO),
    (r"canonical", ["canonical"]),
    (r"open graph|\bog\b|social (sharing|tags|preview)", ["social-tags"]),
    (r"noindex|index(ed|able)", ["noindex"]),
    (r"sitemap|orphan", ["orphan-page"]),
    (r"mobile|phones?|responsive|small screens?|tablets?|smartphones?", MOBILE),
    (r"sideways|horizontal scroll|overflow", ["horizontal-scroll"]),
    (r"tap targets?|touch targets?|finger", ["tap-target"]),
    (r"(text|font)s? (size|too small|readable)|small text", ["small-text"]),
    (r"viewport", ["viewport"]),
    (r"\bhttps\b|\bssl\b|\btls\b|secure connection|encrypted", ["not-https", "mixed-content"]),
    (r"mixed content|insecure (files|content)", ["mixed-content"]),
    (r"securit|\bheaders?\b|clickjack|\bcsp\b|\bhsts\b", SECURITY),
]

UNITS_MS = {"ms": 1, "millisecond": 1, "milliseconds": 1, "s": 1000, "sec": 1000, "secs": 1000, "second": 1000, "seconds": 1000}
NUM_TIME = re.compile(r"(?:under|within|less than|below|in|<|faster than|at most|max(?:imum)?)\s*(\d+(?:\.\d+)?)\s*(ms|milliseconds?|s|secs?|seconds?)\b", re.I)
NUM_SIZE = re.compile(r"(?:under|below|less than|<|at most|max(?:imum)?|smaller than)\s*(\d+(?:\.\d+)?)\s*(mb|kb)\b", re.I)
ID_PREFIX = re.compile(r"^\s*([A-Za-z]{1,4}[-_ ]?\d{1,4})\s*[:.)\-–]\s*")
PATH = re.compile(r"(?<![\w.])(/[\w\-./%]*)")
HINT_WORD = re.compile(r"\b(?:the|on|in)?\s*([a-z][a-z\-]{2,})\s+(?:page|form|screen)\b", re.I)
HINT_SKIP = {"every", "each", "all", "any", "the", "this", "that", "web", "home", "main", "landing", "error", "missing", "404", "single", "whole", "one"}

# ---------------------------------------------------------------- scenario grammar
Q = r'["“”\']([^"“”\']*)["“”\']'
T = r'(["“”\'].*?["“”\']|\S+)'


def _sel(target):
    target = target.strip()
    if len(target) >= 2 and target[0] in "\"“'" and target[-1] in "\"”'":
        return f'text="{target[1:-1]}"'
    return target


STEP_RULES = [
    (rf"^(?:open|go to|visit|navigate to|on|start (?:on|at))\s+(?:the\s+)?(/\S*|https?://\S+)(?:\s+page)?$", lambda m: ("goto", "", m[1])),
    (rf"^(?:type|enter|write)\s+{Q}\s+(?:into|in)\s+(?:the\s+)?{T}(?:\s+field)?$", lambda m: ("fill", _sel(m[2]), m[1])),
    (rf"^fill\s+(?:in\s+)?{T}\s+with\s+{Q}$", lambda m: ("fill", _sel(m[1]), m[2])),
    (rf"^press\s+(\w+)(?:\s+(?:in|on)\s+{T})?$", lambda m: ("press", _sel(m[2]) if m[2] else "body", m[1])),
    (rf"^(?:select|choose)\s+{Q}\s+(?:in|from)\s+{T}$", lambda m: ("select", _sel(m[2]), m[1])),
    (rf"^(?:check|tick)\s+{T}$", lambda m: ("check", _sel(m[1]), "")),
    (rf"^hover(?:\s+over)?\s+{T}$", lambda m: ("hover", _sel(m[1]), "")),
    (rf"^(?:click|tap|press|hit)\s+(?:on\s+)?(?:the\s+)?{T}(?:\s+(?:button|link))?$", lambda m: ("click", _sel(m[1]), "")),
    (rf"^wait\s+(\d+(?:\.\d+)?)\s*(ms|s|seconds?)?$", lambda m: ("wait", "", str(int(float(m[1]) * (1 if (m[2] or "ms") == "ms" else 1000))))),
    (rf"^(?:(?:it\s+)?(?:should|must|will)\s+)?(?:see|show|shows|display|displays|expect|contain|contains)\s+{Q}\s+in\s+{T}$", lambda m: ("expect_text", _sel(m[2]), m[1])),
    (rf"^(?:(?:it\s+)?(?:should|must|will)\s+)?(?:see|show|shows|display|displays|expect|contain|contains)\s+(?:the\s+)?(?:text\s+|message\s+)?{Q}$", lambda m: ("expect_text", "body", m[1])),
    (rf"^(?:(?:it\s+)?(?:should|must)\s+)?(?:not\s+(?:see|show)|don'?t see|hide)\s+{T}$", lambda m: ("expect_hidden", _sel(m[1]), "")),
    (rf"^(?:the\s+)?title\s+(?:should\s+|must\s+)?(?:contains?|has|is|be|include)\s+{Q}$", lambda m: ("expect_title", "", m[1])),
    (rf"^(?:the\s+)?url\s+(?:should\s+|must\s+)?(?:contains?|has|is|be|include)\s+{Q}$", lambda m: ("expect_url", "", m[1])),
    (rf"^(?:the\s+)?url\s+(?:should\s+|must\s+)?(?:contains?|has|is|be|include)\s+(\S+)$", lambda m: ("expect_url", "", m[1])),
    (rf"^(?:should\s+|must\s+)?(?:go to|land on|redirect to|end up on)\s+(/\S*)$", lambda m: ("expect_url", "", m[1])),
    (rf"^(?:there\s+(?:should\s+be|are|is)\s+)?(\d+)\s+{T}$", lambda m: ("expect_count", _sel(m[2]), m[1])),
    (rf"^count\s+{T}\s+(?:is|=|equals|should be)\s+(\d+)$", lambda m: ("expect_count", _sel(m[1]), m[2])),
    (rf"^(?:(?:it\s+)?(?:should|must)\s+)?(?:see|show|have)\s+(?:the\s+|a\s+|an\s+)?{T}$", lambda m: ("expect_visible", _sel(m[1]), "")),
]

LOGIN = re.compile(r"\b(?:log(?:ging)?\s*-?\s*in|sign(?:ing)?\s*-?\s*in)\b.*?\b(?:with|as|using)\s+[\"“']?([^\s/\"”',]+)[\"”']?\s*(?:/|and|,|with password|password)\s*[\"“']?([^\s\"”',]+)[\"”']?(?:\s+on\s+(/\S*))?.*?\b(?:show|see|display|shows|displays)\s+" + Q, re.I)
SEARCH = re.compile(r"\bsearch(?:ing)?\s+(?:for\s+)?" + Q + r"(?:\s+on\s+(/\S*))?.*?\b(?:show|find|return|list|display|shows|finds|returns)s?\s+" + Q, re.I)
SCENARIO_HINT = re.compile(r"^(?:(?:open|go to|visit|type|enter|click|tap|fill|log ?in|sign ?in|search|select|press)\b|on\s+/)|\b(?:then|should (?:show|see|display|contain)|and see)\b", re.I)


def parse_steps(text):
    """'On /login, type "x" into #user, click "Log in", then see "Welcome"' -> steps"""
    m = LOGIN.search(text)
    if m:
        user, pw, where, expect = m.group(1), m.group(2), m.group(3) or "/login", m.group(4)
        return [{"action": "goto", "target": "", "value": where}, {"action": "fill", "target": USER_FIELD, "value": user},
                {"action": "fill", "target": PASS_FIELD, "value": pw}, {"action": "click", "target": SUBMIT, "value": ""},
                {"action": "expect_text", "target": "body", "value": expect}], []
    m = SEARCH.search(text)
    if m:
        term, where, expect = m.group(1), m.group(2) or "/", m.group(3)
        return [{"action": "goto", "target": "", "value": where}, {"action": "fill", "target": SEARCH_FIELD, "value": term},
                {"action": "press", "target": SEARCH_FIELD, "value": "Enter"}, {"action": "expect_text", "target": "body", "value": expect}], []
    text = re.sub(r"^((?:on|open|go to|visit|navigate to)\s+(?:the\s+)?/\S*)\s+(?=[a-z])", r"\1, ", text.strip(), flags=re.I)
    parts = [p.strip(" .") for p in re.split(r",\s*(?:and\s+)?(?:then\s+)?|\s+then\s+|;\s*|\s+and then\s+|\s*→\s*|\s*->\s*", text) if p.strip(" .")]
    steps, bad = [], []
    for p in parts:
        p2 = re.sub(r"^(?:and|then|after that|next)\s+", "", p, flags=re.I)
        for pattern, build in STEP_RULES:
            m = re.match(pattern, p2, re.I)
            if m:
                a, t, v = build(m)
                steps.append({"action": a, "target": t, "value": v})
                break
        else:
            bad.append(p2)
    return steps, bad


# ---------------------------------------------------------------- one requirement
def parse_line(line, n):
    raw = line.strip()
    m = ID_PREFIX.match(raw)
    rid = m.group(1).upper().replace(" ", "").replace("_", "-") if m else f"R{n}"
    text = raw[m.end():].strip() if m else raw
    low = text.lower()
    base = {"id": rid, "text": text, "source": "text"}

    # scope
    sm = re.match(r"^(?:only|just)\s+(?:test|check|scan)?\s*(?:the\s+)?(?:pages?\s+)?(?:under|in|at|on|inside|matching)?\s*(/\S+)", low)
    if sm:
        return {**base, "kind": "scope", "include": [p for p in PATH.findall(text)], "understood": f"Only scan pages under {', '.join(PATH.findall(text))}"}
    sm = re.match(r"^(?:skip|exclude|ignore|don'?t (?:test|scan|check)|do not (?:test|scan|check))\s+(?:the\s+)?(?:pages?\s+)?(?:under|in|at)?\s*(/\S+)", low)
    if sm:
        return {**base, "kind": "scope", "exclude": [p for p in PATH.findall(text)], "understood": f"Skip pages under {', '.join(PATH.findall(text))}"}

    # scenario
    if SCENARIO_HINT.search(text) and ('"' in text or "“" in text or LOGIN.search(text) or re.match(r"^(?:on|open|go to|visit)\s+/", text, re.I)):
        steps, bad = parse_steps(text)
        if steps and not bad and any(s["action"].startswith("expect") for s in steps):
            return {**base, "kind": "scenario", "steps": steps,
                    "understood": f"Scenario with {len(steps)} steps: " + " → ".join(_step_text(s) for s in steps)}
        if steps and bad:
            return {**base, "kind": "unknown", "understood": "",
                    "problem": "Couldn't understand these parts of the scenario: " + "; ".join(f"“{b}”" for b in bad[:3])}

    # checks
    rules = []
    for pattern, rs in VOCAB:
        if re.search(pattern, low):
            rules += [r for r in rs if r not in rules]
    if "image-alt" in rules and "broken-image" in rules and not re.search(r"load|broken|missing|display|appear|show", low):
        rules.remove("broken-image")
    if "label" in rules and not re.search(r"submit|reject|valid|empty|send|work|error", low):
        rules = [r for r in rules if r not in ("form-no-validation", "form-error", "form-no-feedback")]
    if "button-name" in rules and "button-error" in rules and not re.search(r"work|click|respond", low):
        rules.remove("button-error")
    limits = {}
    t = NUM_TIME.search(low)
    if t:
        ms_val = float(t.group(1)) * UNITS_MS.get(t.group(2).lower().rstrip("s") if t.group(2).lower() not in ("ms", "s") else t.group(2).lower(), 1000)
        if re.search(r"\blcp\b|largest|main content", low):
            limits["lcp"] = ms_val
            rules = [r for r in rules if r in ("lcp",)] or ["lcp"]
        elif re.search(r"server|ttfb|first byte|respon", low):
            limits["ttfb"] = ms_val
            rules = ["slow-server"]
        else:
            limits["load_ms"] = ms_val
            rules = [r for r in rules if r not in ("slow-server", "lcp")] or ["slow-load"]
            if "slow-load" not in rules:
                rules.insert(0, "slow-load")
    s = NUM_SIZE.search(low)
    if s:
        limits["bytes"] = float(s.group(1)) * (1_000_000 if s.group(2).lower() == "mb" else 1000)
        rules = [r for r in rules if r in ("page-weight", "large-image")] or ["page-weight"]
    if not rules:
        return {**base, "kind": "unknown", "understood": "",
                "problem": "No matching checks. Try naming what to check (e.g. links, images, alt text, forms, titles, mobile, load time) or write a scenario with quoted text."}

    paths = [p for p in PATH.findall(text) if len(p) > 1]
    hint = None
    if not paths:
        hm = HINT_WORD.search(low)
        if hm and hm.group(1) not in HINT_SKIP:
            hint = hm.group(1)
    where = f" on {', '.join(paths)}" if paths else f" on pages matching “{hint}”" if hint else " on every page"
    lim = ""
    if limits:
        lim = " with limit " + ", ".join(f"{k.replace('_ms', '').replace('ttfb', 'server response')} ≤ {int(v)} {'bytes' if k == 'bytes' else 'ms'}" for k, v in limits.items())
    return {**base, "kind": "checks", "rules": rules, "paths": paths, "hint": hint, "limits": limits,
            "understood": f"{len(rules)} check(s){where}{lim}: " + ", ".join(info(r)["title"] for r in rules[:6]) + (" …" if len(rules) > 6 else "")}


def _step_text(s):
    t = (s.get("target") or "")
    t = t[5:] if t.startswith("text=") else t
    t = "the login field" if t == USER_FIELD else "the password field" if t == PASS_FIELD else "the submit button" if t == SUBMIT else "the search box" if t == SEARCH_FIELD else t
    v = s.get("value", "")
    return {"goto": f"open {v}", "fill": f"type “{v}” into {t}", "click": f"click {t}", "press": f"press {v}", "select": f"choose “{v}”",
            "check": f"tick {t}", "hover": f"hover {t}", "wait": f"wait {v} ms", "expect_text": f"expect “{v}”" + (f" in {t}" if t and t != "body" else ""),
            "expect_visible": f"expect {t} visible", "expect_hidden": f"expect {t} hidden", "expect_title": f"title has “{v}”",
            "expect_url": f"URL has {v}", "expect_count": f"{v} × {t}"}.get(s["action"], s["action"])


# ---------------------------------------------------------------- sources
def from_text(text, start=1):
    out = []
    for line in text.splitlines():
        if line.strip() and not line.strip().startswith("#"):
            out.append(parse_line(line, start + len(out)))
    return out


def from_checklist(rule_ids, start=1):
    out = []
    for rid in rule_ids:
        if rid in R:
            out.append({"id": f"C{start + len(out)}", "text": f"Check: {R[rid]['title']}", "source": "checklist", "kind": "checks",
                        "rules": [rid], "paths": [], "hint": None, "limits": {}, "understood": f"1 check on every page: {R[rid]['title']}"})
    return out


def from_file(content, filename, start=1):
    name = (filename or "").lower()
    content = content.lstrip("\ufeff")
    if name.endswith(".json") or content.strip().startswith(("{", "[")):
        data = json.loads(content)
        reqs, cases = (data.get("requirements", []), data.get("test_cases", data.get("cases", []))) if isinstance(data, dict) else (
            [d for d in data if isinstance(d, (str,)) or "steps" not in d], [d for d in data if isinstance(d, dict) and "steps" in d])
        out = []
        for r in reqs:
            line = r if isinstance(r, str) else f"{r.get('id', '')}: {r.get('text') or r.get('requirement', '')}" if r.get("id") else (r.get("text") or r.get("requirement", ""))
            out.append({**parse_line(line, start + len(out)), "source": "file"})
        for c in cases:
            out.append(_case(c.get("id") or f"TC{len(out) + 1}", c.get("title") or c.get("name", ""), c.get("steps", []), start + len(out)))
        return out
    if name.endswith(".csv") or "," in content.splitlines()[0]:
        rows = list(csv.DictReader(io.StringIO(content)))
        if not rows:
            return []
        keys = {k.strip().lower(): k for k in rows[0].keys() if k}
        if "action" in keys:          # step-by-step test cases
            cases, order = {}, []
            for row in rows:
                g = lambda k: (row.get(keys.get(k, ""), "") or "").strip()
                cid = g("case_id") or g("id") or (order[-1] if order else "TC01")
                if cid not in cases:
                    cases[cid] = {"title": g("title") or g("case_name") or g("name"), "steps": []}
                    order.append(cid)
                if g("action"):
                    cases[cid]["steps"].append({"action": g("action").lower(), "target": g("target") or g("selector"), "value": g("value")})
            return [_case(cid, cases[cid]["title"], cases[cid]["steps"], start + i) for i, cid in enumerate(order)]
        col = next((keys[k] for k in ("requirement", "requirements", "text", "description", "test", "check") if k in keys), None)
        idcol = next((keys[k] for k in ("id", "req_id", "requirement_id", "no", "#") if k in keys), None)
        if not col:
            raise ValueError("The CSV needs a 'requirement' column, or test-case columns: case_id, title, action, target, value")
        out = []
        for row in rows:
            t = (row.get(col) or "").strip()
            if t:
                rid = (row.get(idcol) or "").strip() if idcol else ""
                out.append({**parse_line(f"{rid}: {t}" if rid else t, start + len(out)), "source": "file"})
        return out
    return [{**r, "source": "file"} for r in from_text(content, start)]


def _case(cid, title, steps, n):
    steps = [{"action": (s.get("action") or "").strip().lower(), "target": s.get("target") or "", "value": "" if s.get("value") is None else str(s.get("value"))}
             for s in steps if s.get("action")]
    bad = [s["action"] for s in steps if s["action"] not in ACTIONS]
    if bad or not steps:
        return {"id": cid, "text": title or cid, "source": "file", "kind": "unknown", "understood": "",
                "problem": f"Unknown action “{bad[0]}”. Use: {', '.join(ACTIONS)}" if bad else "This test case has no steps"}
    return {"id": cid, "text": title or f"Test case {cid}", "source": "file", "kind": "scenario", "steps": steps,
            "understood": f"Test case with {len(steps)} steps: " + " → ".join(_step_text(s) for s in steps[:8]) + (" …" if len(steps) > 8 else "")}


def combine(*groups):
    """Merges sources and makes sure every requirement has a unique id."""
    out, seen = [], set()
    for g in groups:
        for r in g:
            rid, k = r["id"], 2
            while rid in seen:
                rid, k = f"{r['id']}-{k}", k + 1
            seen.add(rid)
            out.append({**r, "id": rid})
    return out


def plan(reqs):
    """What the scanner should do for a list of requirements."""
    rules, limits, include, exclude, scenarios = [], {}, [], [], []
    for r in reqs:
        if r["kind"] == "checks":
            rules += [x for x in r["rules"] if x not in rules]
            for k, v in r.get("limits", {}).items():
                limits[k] = min(limits.get(k, v), v)
        elif r["kind"] == "scope":
            include += r.get("include", [])
            exclude += r.get("exclude", [])
        elif r["kind"] == "scenario":
            scenarios.append({"rid": r["id"], "steps": r["steps"]})
    return {"rules": rules, "limits": limits, "include": include, "exclude": exclude, "scenarios": scenarios}
