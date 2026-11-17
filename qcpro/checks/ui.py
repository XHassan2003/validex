"""
UI checks. Each function returns (evaluated_rule_ids, findings) where a finding is
{"rule": id, "items": [{"selector", "snippet", "detail"}]}. A rule that was
evaluated and has no finding counts as a passed test.
"""
from urllib.parse import urlparse

from ..rules import R

A11Y_RULES = ["image-alt", "label", "button-name", "link-name", "color-contrast", "html-has-lang",
              "heading-order", "duplicate-id", "empty-heading", "landmark-main", "tabindex"]

LIMITS = {"load_ms": (3000, 6000), "ttfb": (800, 1800), "lcp": (2500, 4000), "cls": (0.1, 0.25),
          "bytes": (2_000_000, 5_000_000), "requests": 80, "image_bytes": 300_000}


def F(rule, items=None, detail="", severity=None):
    f = {"rule": rule, "items": items or [{"selector": "", "snippet": "", "detail": detail}]}
    if severity:
        f["severity"] = severity
    return f


def accessibility(probe, axe=None):
    if axe is not None:        # axe-core results replace the built-in rules
        imp = {"critical": "critical", "serious": "serious", "moderate": "moderate", "minor": "minor"}
        findings, evaluated = [], set()
        for v in axe.get("passes", []):
            evaluated.add("axe:" + v["id"])
        for v in axe.get("violations", []):
            rid = "axe:" + v["id"]
            evaluated.add(rid)
            if rid not in R:
                R[rid] = {"id": rid, "category": "accessibility", "severity": imp.get(v.get("impact"), "moderate"),
                          "title": v.get("help", v["id"]), "fix": f"{v.get('description', '')} More: {v.get('helpUrl', '')}"}
            findings.append(F(rid, [{"selector": " ".join(map(str, n.get("target", []))),
                                     "snippet": (n.get("html") or "")[:160],
                                     "detail": (n.get("failureSummary") or "").replace("\n", " ")[:200]} for n in v.get("nodes", [])[:15]]))
        return list(evaluated), findings
    a = probe["a11y"]
    return A11Y_RULES, [F(r, a[r][:15]) for r in A11Y_RULES if a.get(r)]


def performance(perf, lcp, cls, images, limits=None):
    L = {**LIMITS, **(limits or {})}
    ev, out = ["slow-load", "slow-server", "lcp", "cls", "page-weight", "request-count", "large-image"], []
    load, ttfb = perf.get("load") or 0, perf.get("ttfb") or 0
    if load > L["load_ms"][0]:
        out.append(F("slow-load", detail=f"Fully loaded in {load / 1000:.1f} s (aim for under {L['load_ms'][0] / 1000:g} s)",
                     severity="serious" if load > L["load_ms"][1] else "moderate"))
    if ttfb > L["ttfb"][0]:
        out.append(F("slow-server", detail=f"Server took {ttfb} ms to respond (aim for under {L['ttfb'][0]} ms)",
                     severity="serious" if ttfb > L["ttfb"][1] else "moderate"))
    if lcp and lcp > L["lcp"][0]:
        out.append(F("lcp", detail=f"Largest content appeared after {lcp / 1000:.1f} s (good is under 2.5 s)",
                     severity="serious" if lcp > L["lcp"][1] else "moderate"))
    if cls and cls > L["cls"][0]:
        out.append(F("cls", detail=f"Layout shift score {cls:.2f} (good is under 0.1)",
                     severity="serious" if cls > L["cls"][1] else "moderate"))
    b = perf.get("bytes") or 0
    if b > L["bytes"][0]:
        out.append(F("page-weight", [{"selector": "", "snippet": f"{h['bytes'] // 1024} KB  {h['url']}", "detail": "One of the heaviest files"}
                                     for h in perf.get("heaviest", [])[:5]] or None,
                     detail=f"Page downloads {b / 1_000_000:.1f} MB", severity="serious" if b > L["bytes"][1] else "moderate"))
    if (perf.get("requests") or 0) > L["requests"]:
        out.append(F("request-count", detail=f"{perf['requests']} requests (aim for under {L['requests']})"))
    big = [h for h in perf.get("heaviest", []) if h["type"] == "img" and h["bytes"] > L["image_bytes"]]
    over = [i for i in images if i["natural"][0] and i["shown"][0] and i["natural"][0] > i["shown"][0] * 2.5 and i["natural"][0] > 800]
    if big or over:
        out.append(F("large-image", [{"selector": "", "snippet": f"{h['bytes'] // 1024} KB  {h['url']}", "detail": "Large file"} for h in big] +
                     [{"selector": i["selector"], "snippet": i["src"], "detail": f"{i['natural'][0]}px wide but shown at {i['shown'][0]}px"} for i in over[:8]]))
    return ev, out


def seo(probe):
    ev, out = ["title-missing", "title-length", "meta-description", "h1-missing", "h1-multiple", "canonical", "social-tags", "noindex"], []
    t = probe["title"]
    if not t:
        out.append(F("title-missing", [{"selector": "head > title", "snippet": "<title></title>", "detail": "The title is empty or missing"}]))
    elif not 15 <= len(t) <= 60:
        out.append(F("title-length", [{"selector": "head > title", "snippet": t, "detail": f"{len(t)} characters"}]))
    d = probe["description"]
    if not d:
        out.append(F("meta-description", detail="No <meta name=\"description\"> in the head"))
    elif not 50 <= len(d) <= 170:
        out.append(F("meta-description", [{"selector": "meta[name=description]", "snippet": d[:160], "detail": f"{len(d)} characters (aim for 70–160)"}],
                     severity="minor"))
    if not probe["h1"]:
        out.append(F("h1-missing", detail="The page has no h1 heading"))
    elif len(probe["h1"]) > 1:
        out.append(F("h1-multiple", [{"selector": "h1", "snippet": h, "detail": ""} for h in probe["h1"]]))
    if not probe["canonical"]:
        out.append(F("canonical", detail="No <link rel=\"canonical\">"))
    if not probe["og"]:
        out.append(F("social-tags", detail="No og:title, og:description or og:image tags"))
    if "noindex" in (probe["robots"] or "").lower():
        out.append(F("noindex", [{"selector": "meta[name=robots]", "snippet": probe["robots"], "detail": ""}]))
    return ev, out


def mobile(probe, m):
    ev, out = ["viewport", "horizontal-scroll", "tap-target", "small-text"], []
    if not probe["viewport"]:
        out.append(F("viewport", detail="No viewport meta tag; phones will show a zoomed-out desktop page"))
    if m:
        if m["extra"] > 20 or (m["extra"] > 2 and m["wide"]):
            out.append(F("horizontal-scroll", [{"selector": w["selector"], "snippet": w["snippet"], "detail": f"Page is {m['extra']}px wider than a 375px phone"}
                                               for w in m["wide"]] or None, detail=f"Page is {m['extra']}px wider than a 375px phone"))
        if m["tiny"]:
            out.append(F("tap-target", m["tiny"]))
        if m["small"]:
            out.append(F("small-text", m["small"]))
    return ev, out


def security_page(url, probe):
    host = urlparse(url).hostname or ""
    local = host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local")
    ev, out = ["mixed-content"], []
    if not local:
        ev.append("not-https")
        if not url.startswith("https://"):
            out.append(F("not-https", detail=f"{url} uses plain http"))
    if probe["insecure"]:
        out.append(F("mixed-content", [{"selector": "", "snippet": u, "detail": "Loaded over http"} for u in probe["insecure"][:15]]))
    return ev, out


def security_headers(url, headers):
    """Run once per site on the start page's response headers."""
    h = {k.lower(): v for k, v in (headers or {}).items()}
    ev, out = ["header-csp", "header-frame", "header-nosniff", "header-referrer", "server-banner"], []
    if "content-security-policy" not in h:
        out.append(F("header-csp", detail="Missing Content-Security-Policy"))
    if "x-frame-options" not in h and "frame-ancestors" not in h.get("content-security-policy", ""):
        out.append(F("header-frame", detail="Missing X-Frame-Options and CSP frame-ancestors"))
    if h.get("x-content-type-options", "").lower() != "nosniff":
        out.append(F("header-nosniff", detail="Missing X-Content-Type-Options: nosniff"))
    if "referrer-policy" not in h:
        out.append(F("header-referrer", detail="Missing Referrer-Policy"))
    if url.startswith("https://"):
        ev.append("header-hsts")
        if "strict-transport-security" not in h:
            out.append(F("header-hsts", detail="Missing Strict-Transport-Security"))
    banner = " ".join(v for k, v in h.items() if k in ("server", "x-powered-by"))
    if any(ch.isdigit() for ch in banner):
        out.append(F("server-banner", [{"selector": "", "snippet": banner, "detail": "Version number visible in headers"}]))
    return ev, out


MOBILE_JS = """() => {
  const vw = document.documentElement.clientWidth;
  const sel = e => e.id ? '#' + e.id : e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/)[0] : '');
  const snip = e => e.outerHTML.replace(/\\s+/g, ' ').slice(0, 120);
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const wide = [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > vw + 2);
  const top = wide.filter(e => !wide.includes(e.parentElement)).slice(0, 8);
  const tiny = [...document.querySelectorAll('a[href],button,input:not([type=hidden]):not([type=checkbox]):not([type=radio]),select,[role=button]')]
    .filter(e => vis(e) && !(e.tagName === 'A' && getComputedStyle(e).display === 'inline'))
    .filter(e => { const r = e.getBoundingClientRect(); return r.height < 24 || r.width < 24; }).slice(0, 12);
  const small = []; for (const e of document.querySelectorAll('body *')) { if (small.length > 10) break;
    if (vis(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 3) && parseFloat(getComputedStyle(e).fontSize) < 12) small.push(e); }
  return {extra: document.documentElement.scrollWidth - vw,
          wide: top.map(e => ({selector: sel(e), snippet: snip(e)})),
          tiny: tiny.map(e => { const r = e.getBoundingClientRect(); return {selector: sel(e), snippet: snip(e), detail: Math.round(r.width) + '×' + Math.round(r.height) + 'px'}; }),
          small: small.map(e => ({selector: sel(e), snippet: snip(e), detail: getComputedStyle(e).fontSize}))};
}"""

VITALS_INIT = """
window.__qc = {lcp: 0, cls: 0};
try {
  new PerformanceObserver(l => { for (const e of l.getEntries()) window.__qc.lcp = e.renderTime || e.loadTime || e.startTime; })
    .observe({type: 'largest-contentful-paint', buffered: true});
  new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__qc.cls += e.value; })
    .observe({type: 'layout-shift', buffered: true});
} catch (e) {}
"""
