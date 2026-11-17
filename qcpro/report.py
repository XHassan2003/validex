"""
The written report: what's lacking and where.
Executive summary, scores, the 10 fixes that matter most, every issue grouped
by category with the pages and elements affected, and a page-by-page table.
HTML for the browser; PDF printed by Chromium.
"""
import html
from pathlib import Path

from playwright.sync_api import sync_playwright

from . import views
from .rules import CATEGORY_LABEL, SEVERITIES

SEV_COLOR = {"critical": "#B3132B", "serious": "#C2410C", "moderate": "#A16207", "minor": "#4B5563"}


def bar(v):
    c = "#15803D" if v >= 90 else "#A16207" if v >= 70 else "#B3132B"
    return f"<span class=bar><i style='width:{v}%;background:{c}'></i></span>"


def issue_text(counts):
    return " ".join(str(counts[x]) + " " + x for x in SEVERITIES if counts[x]) or "–"


def build(sid, for_pdf=False):
    e = html.escape
    s = views.scan(sid)
    sm, sc = s["summary"] or {}, s["scores"] or {}
    groups = views.issues(sid)
    pages = views.pages(sid)
    shot = (lambda f: f"/shots/{sid}/{f}") if not for_pdf else (lambda f: Path(views.db.DATA / "scans" / sid / f).as_uri())
    cats = sc.get("categories", {})
    worst = sorted(cats.items(), key=lambda kv: kv[1])[:2]
    crit = sum(1 for g in groups if g["severity"] in ("critical", "serious"))
    verdict = (f"The site scores <b>{sc.get('overall')}/100 (grade {sc.get('grade')})</b> across {sm.get('pages', 0)} pages and "
               f"{sm.get('tests', 0)} tests. {sm.get('passed', 0)} tests passed. "
               f"There are <b>{crit} serious or critical problem types</b> to fix first. "
               + (f"The weakest areas are {' and '.join(CATEGORY_LABEL[c] + f' ({v})' for c, v in worst)}." if worst else ""))

    top = "".join(f"""<li><b>{e(g['title'])}</b> <span class=sev style='color:{SEV_COLOR[g['severity']]}'>{g['severity']}</span>
        <span class=muted>· {g['category_label']} · {g['page_count']} page(s), {g['instances']} instance(s)</span>
        <div class=fix>{e(g['fix'])}</div><div class=muted>Where: {', '.join(e(p['path']) for p in g['pages'][:6])}{' …' if g['page_count'] > 6 else ''}</div></li>"""
                  for g in groups[:10])

    sections = []
    for cat, label in CATEGORY_LABEL.items():
        gs = [g for g in groups if g["category"] == cat]
        if cat not in cats:
            continue
        body = ""
        for g in gs:
            rows = ""
            for p in g["pages"]:
                for it in p["items"][:6]:
                    crop = f"<img src='{shot(it['crop'])}' alt=''>" if it.get("crop") else ""
                    rows += (f"<tr><td class=u>{e(p['path'])}</td><td><code>{e(it['selector'] or '')}</code>"
                             f"<div class=u>{e(it['snippet'] or '')}</div>{e(it['detail'] or '')}</td><td>{crop}</td></tr>")
            body += (f"<h4><span class=sev style='color:{SEV_COLOR[g['severity']]}'>{g['severity']}</span> {e(g['title'])}"
                     f" <span class=muted>({g['page_count']} page(s))</span></h4><p class=fix>How to fix: {e(g['fix'])}</p>"
                     f"<table class=t>{rows}</table>")
        sections.append(f"<section><h3>{label} {cats[cat]}/100 {bar(cats[cat])}</h3>{body or '<p class=ok>No problems found.</p>'}</section>")

    prow = "".join(f"<tr><td class=u>{e(p['path'])}</td><td>{p['status'] or '–'}</td><td>{p['score'] if p['score'] is not None else '–'}</td>"
                   f"<td>{p['load_ms'] or '–'}</td><td>{p['passed']}/{p['tests']}</td>"
                   f"<td>{issue_text(p['issues'])}</td></tr>" for p in pages)
    sevs = sm.get("severity", {})
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><title>QuickCheck Pro report: {e(s['host'])}</title>
<style>
body{{font:13px/1.55 "Segoe UI",system-ui,sans-serif;color:#0F1B2D;margin:0 auto;max-width:1000px;padding:32px}}
h1{{font-size:26px;margin:0}} h2{{font-size:18px;margin:30px 0 8px;border-bottom:2px solid #0F1B2D;padding-bottom:4px}}
h3{{font-size:16px;margin:26px 0 6px;display:flex;align-items:center;gap:10px}} h4{{font-size:13.5px;margin:16px 0 2px}}
.muted{{color:#5B6475}} .u{{font-family:Consolas,monospace;font-size:11.5px;color:#334;word-break:break-all}} code{{font-size:11.5px}}
.kpi{{display:flex;flex-wrap:wrap;gap:26px;margin:18px 0}} .kpi b{{display:block;font-size:24px}}
.bar{{display:inline-block;width:160px;height:8px;background:#E5E8EE;border-radius:4px;overflow:hidden}} .bar i{{display:block;height:100%}}
.cat{{display:grid;grid-template-columns:140px 50px 170px;gap:6px 10px;align-items:center}}
.sev{{font-size:11px;font-weight:700;text-transform:capitalize}} .fix{{margin:2px 0}} .ok{{color:#15803D}}
ol li{{margin:0 0 10px}} table{{border-collapse:collapse;width:100%}} td,th{{text-align:left;vertical-align:top;padding:5px 6px;border-bottom:1px solid #E5E8EE}}
.t img{{max-width:220px;max-height:90px;border:1px solid #ccd}} section{{break-inside:auto}}
</style></head><body>
<h1>Website quality report</h1>
<div class=muted>{e(s['url'])} · scanned {e(s['started'])} · {e({'ui': 'UI testing', 'functional': 'Functional testing', 'both': 'UI + functional testing'}[s['mode']])} · {e(s['depth'])} depth</div>
<h2>Summary</h2><p>{verdict}</p>
<div class=kpi><div><b>{sc.get('overall', '–')}</b>overall ({sc.get('grade', '–')})</div><div><b>{sm.get('pages', 0)}</b>pages</div>
<div><b>{sm.get('tests', 0)}</b>tests</div><div><b>{sm.get('passed', 0)}</b>passed</div><div><b>{sm.get('warnings', 0)}</b>warnings</div>
<div><b>{sm.get('failed', 0)}</b>failed</div><div><b>{sm.get('avg_load_ms') or '–'} ms</b>average load</div></div>
<div class=cat>{''.join(f"<span>{CATEGORY_LABEL[c]}</span><b>{v}</b>{bar(v)}" for c, v in cats.items())}</div>
<p class=muted>Issues by severity: {', '.join(f"{sevs.get(x, 0)} {x}" for x in SEVERITIES)}</p>
<h2>Fix these first</h2><ol>{top or '<li>No problems found.</li>'}</ol>
<h2>Everything that's lacking, and where</h2>{''.join(sections)}
<h2>Pages</h2><table><tr><th>Page</th><th>Status</th><th>Score</th><th>Load ms</th><th>Tests passed</th><th>Issues</th></tr>{prow}</table>
</body></html>"""


def pdf(sid, out_path):
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = b.new_page()
        p.set_content(build(sid, for_pdf=True), wait_until="load")
        p.pdf(path=str(out_path), format="A4", print_background=True, margin={"top": "14mm", "bottom": "14mm", "left": "12mm", "right": "12mm"})
        b.close()
    return out_path
