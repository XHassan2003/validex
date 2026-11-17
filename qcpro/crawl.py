"""URL handling, sitemap.xml and robots.txt."""
import fnmatch
import re
from urllib.parse import parse_qsl, urlencode, urldefrag, urljoin, urlparse, urlunparse

import requests

UA = {"User-Agent": "Mozilla/5.0 QuickCheckPro/1.0 (+automated testing)"}
TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_cid|mc_eid|ref|_ga)$", re.I)
SKIP_EXT = (".pdf", ".zip", ".rar", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".mp4", ".mp3",
            ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".css", ".js", ".xml", ".json", ".txt")


def normalise(url):
    url = urldefrag(url.strip())[0]
    p = urlparse(url)
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not TRACKING.match(k)))
    return urlunparse((p.scheme.lower(), p.netloc.lower(), p.path or "/", "", query, ""))


def key(url):
    """Two URLs with the same key are the same page (trailing slash ignored)."""
    p = urlparse(normalise(url))
    return f"{p.netloc}{p.path.rstrip('/') or '/'}{'?' + p.query if p.query else ''}"


class Scope:
    def __init__(self, base, include="", exclude=""):
        self.base = normalise(base)
        b = urlparse(self.base)
        self.host = b.netloc
        self.prefix = b.path.rstrip("/")
        self.include = [p.strip() for p in include.replace(",", "\n").splitlines() if p.strip()]
        self.exclude = [p.strip() for p in exclude.replace(",", "\n").splitlines() if p.strip()]
        self.disallow = []

    def allows(self, url):
        p = urlparse(url)
        if p.scheme not in ("http", "https") or p.netloc.lower() != self.host:
            return False
        path = p.path or "/"
        if not (path == self.prefix or path.startswith(self.prefix + "/") or not self.prefix):
            return False
        if path.lower().endswith(SKIP_EXT):
            return False
        if any(path.startswith(d) for d in self.disallow):
            return False
        if self.include and not any(fnmatch.fnmatch(path, pat) or pat in path for pat in self.include):
            return path.rstrip("/") == self.prefix   # always keep the start page
        if any(fnmatch.fnmatch(path, pat) or pat in path for pat in self.exclude):
            return False
        return True


def robots(base, respect=True):
    """Returns (disallowed path prefixes for *, sitemap urls)."""
    p = urlparse(base)
    try:
        r = requests.get(f"{p.scheme}://{p.netloc}/robots.txt", headers=UA, timeout=6)
        text = r.text if r.status_code == 200 else ""
    except requests.RequestException:
        text = ""
    disallow, sitemaps, applies = [], [], False
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if ":" not in line:
            continue
        k, v = [s.strip() for s in line.split(":", 1)]
        k = k.lower()
        if k == "user-agent":
            applies = v == "*"
        elif k == "disallow" and applies and v and respect:
            disallow.append(v)
        elif k == "sitemap":
            sitemaps.append(v)
    return disallow, sitemaps


def sitemap_urls(base, extra=(), limit=500):
    p = urlparse(base)
    candidates = list(extra) + [urljoin(base.rstrip("/") + "/", "sitemap.xml"), f"{p.scheme}://{p.netloc}/sitemap.xml"]
    seen, found = set(), []
    while candidates and len(found) < limit:
        sm = candidates.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        try:
            r = requests.get(sm, headers=UA, timeout=8)
            if r.status_code != 200 or "<" not in r.text[:200]:
                continue
        except requests.RequestException:
            continue
        locs = [urljoin(sm, l.strip()) for l in re.findall(r"<loc>\s*(.*?)\s*</loc>", r.text, re.S)]
        if "<sitemapindex" in r.text:
            candidates.extend(locs[:20])
        else:
            found.extend(locs)
    return found[:limit]
