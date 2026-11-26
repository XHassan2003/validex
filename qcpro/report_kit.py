"""Shared layout for Validex reports, so every report has the same structure and look.

A report is a title block (what, when, who), a contents list, then numbered sections:
usually 1 Summary, 2 Scope, 3+ Results and findings, then Recommendations and an Appendix.
HTML for the browser; the PDF is the same page printed by Chromium.
"""
import html
from datetime import datetime

from playwright.sync_api import sync_playwright

e = html.escape
SEVERITIES = ("critical", "serious", "moderate", "minor")
SEV_COLOR = {"critical": "#B3132B", "serious": "#C2410C", "moderate": "#A16207", "minor": "#4B5563"}
SEV_MEANING = {
    "critical": "Breaks the site or exposes users or data. Fix before release.",
    "serious": "A real failure for many users, or a security weakness. Fix soon.",
    "moderate": "Noticeable problem with a workaround. Plan a fix.",
    "minor": "Polish and good practice. Fix when convenient.",
}

CSS = """
*{box-sizing:border-box}
body{font:13px/1.55 "Segoe UI",system-ui,sans-serif;color:#1D2F36;margin:0 auto;max-width:1040px;padding:32px}
.cover{border-bottom:3px solid #1F7A70;padding-bottom:14px;margin-bottom:18px}
.brand{color:#1F7A70;font-weight:800;letter-spacing:.04em;font-size:12px;text-transform:uppercase}
h1{font-size:26px;margin:4px 0 2px} .subtitle{color:#56686F;font-size:14px}
.meta{display:grid;grid-template-columns:repeat(4,auto);gap:4px 22px;justify-content:start;margin-top:12px;font-size:12px}
.meta dt{color:#56686F} .meta dd{margin:0;font-weight:600}
.toc{background:#F3F7F6;border:1px solid #DCE4E2;border-radius:8px;padding:10px 16px;margin-bottom:8px;columns:2;font-size:12.5px}
.toc b{display:block;column-span:all;margin-bottom:4px} .toc a{color:#1D2F36;text-decoration:none;display:block}
h2{font-size:18px;margin:28px 0 10px;padding-bottom:5px;border-bottom:2px solid #1D2F36;break-after:avoid}
h2 .n{color:#1F7A70;margin-right:8px}
h3{font-size:14px;margin:18px 0 6px;break-after:avoid}
p{margin:6px 0}
.verdict{border-left:5px solid var(--vc,#1F7A70);background:#F3F7F6;padding:10px 14px;border-radius:0 8px 8px 0;font-size:14px;margin:8px 0 12px}
.verdict b{display:block;font-size:16px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin:10px 0}
.kpis div{border:1px solid #DCE4E2;border-radius:8px;padding:8px 10px}
.kpis b{display:block;font-size:22px;line-height:1.2} .kpis span{color:#56686F;font-size:11.5px}
table{border-collapse:collapse;width:100%;margin:6px 0 10px}
th,td{text-align:left;padding:5px 7px;border-bottom:1px solid #E2E8E6;vertical-align:top}
th{font-size:11px;color:#56686F;text-transform:uppercase;letter-spacing:.03em;background:#F3F7F6}
tr{break-inside:avoid}
.sev{color:#fff;font-size:10.5px;font-weight:700;padding:1px 8px;border-radius:999px;text-transform:capitalize;white-space:nowrap}
.pill{color:#fff;font-size:10.5px;font-weight:700;padding:1px 8px;border-radius:999px;white-space:nowrap}
.bar{display:inline-block;width:120px;height:8px;background:#EDF2F1;border-radius:4px;overflow:hidden;vertical-align:middle}
.bar i{display:block;height:100%}
.muted{color:#56686F} .small{font-size:11.5px} code{font:11.5px Consolas,monospace;word-break:break-all}
ol.recs li{margin:5px 0} .fix{background:#E3F2EF;border-radius:6px;padding:6px 10px;margin:4px 0 8px;font-size:12px}
.empty{color:#56686F;font-style:italic}
footer{margin-top:30px;border-top:1px solid #DCE4E2;padding-top:8px;color:#56686F;font-size:11px}
@media print{body{padding:0}}
"""


def sev(s):
    return f"<span class=sev style='background:{SEV_COLOR.get(s, '#4B5563')}'>{e(s)}</span>"


def bar(pct, color=None):
    pct = max(0, min(100, pct or 0))
    color = color or ("#2A8F5C" if pct >= 90 else "#C27C2C" if pct >= 70 else "#C2453A")
    return f"<span class=bar><i style='width:{pct}%;background:{color}'></i></span>"


def kpis(items):
    """items: [(value, label)]"""
    return "<div class=kpis>" + "".join(f"<div><b>{e(str(v))}</b><span>{e(l)}</span></div>" for v, l in items) + "</div>"


def verdict(title, text, color="#1F7A70"):
    return f"<div class=verdict style='--vc:{color}'><b>{e(title)}</b>{e(text)}</div>"


def table(head, rows, empty="Nothing to show."):
    """head: [labels]; rows: [[html cells]] (cells are already escaped by the caller)."""
    if not rows:
        return f"<p class=empty>{e(empty)}</p>"
    return ("<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>")


def severity_key():
    return table(["Severity", "Meaning"], [[sev(s), e(SEV_MEANING[s])] for s in SEVERITIES])


def page(title, subtitle, meta, sections):
    """meta: [(label, value)]; sections: [(heading, html)]. Sections are numbered in order."""
    now = datetime.now().strftime("%d %b %Y, %H:%M")
    meta = list(meta) + [("Generated", now)]
    toc = "".join(f"<a href='#s{i}'>{i}. {e(h)}</a>" for i, (h, _) in enumerate(sections, 1))
    body = "".join(f"<section id='s{i}'><h2><span class=n>{i}</span>{e(h)}</h2>{html_}</section>" for i, (h, html_) in enumerate(sections, 1))
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><title>{e(title)}</title><style>{CSS}</style></head><body>
<header class=cover><div class=brand>Validex · test report</div><h1>{e(title)}</h1><div class=subtitle>{e(subtitle)}</div>
<dl class=meta>{''.join(f'<dt>{e(k)}</dt><dd>{e(str(v))}</dd>' for k, v in meta)}</dl></header>
<nav class=toc><b>Contents</b>{toc}</nav>
{body}
<footer>Generated by Validex on {now}. Scores and findings come from automated checks; review critical items by hand before acting on them.</footer>
</body></html>"""


def pdf(html_text, out_path, landscape=False):
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = b.new_page()
        p.set_content(html_text, wait_until="load")
        p.pdf(path=str(out_path), format="A4", landscape=landscape, print_background=True,
              margin={"top": "12mm", "bottom": "14mm", "left": "10mm", "right": "10mm"},
              display_header_footer=True, header_template="<span></span>",
              footer_template="<div style='font-size:8px;color:#56686F;width:100%;text-align:center'>Validex · page <span class=pageNumber></span> of <span class=totalPages></span></div>")
        b.close()
    return out_path
