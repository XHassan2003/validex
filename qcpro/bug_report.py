"""Bug report: status, severity, who has what, time to fix, reopen rate, and every open bug with its evidence."""
import html
from datetime import datetime

from playwright.sync_api import sync_playwright

from . import bugs
from .rules import SEVERITIES

SEV_COLOR = {"critical": "#B91C1C", "serious": "#EA580C", "moderate": "#CA8A04", "minor": "#64748B"}
ST_COLOR = {"new": "#64748B", "assigned": "#2563EB", "in_progress": "#7C3AED", "fixed": "#0D9488", "reopened": "#DC2626", "closed": "#15803D"}


def fix_time(h):
    if h is None:
        return "–"
    return f"{max(1, round(h * 60))} min" if h < 1 else f"{round(h, 1)} h" if h < 48 else f"{round(h / 24, 1)} days"


def build(for_pdf=False):
    e = html.escape
    st = bugs.stats()
    rows = bugs.listing()
    open_rows = [b for b in rows if b["status"] != "closed"]
    order = {s: i for i, s in enumerate(SEVERITIES)}
    open_rows.sort(key=lambda b: (order.get(b["severity"], 9), b["created"]))
    img = (lambda p: f"/uploads/{p}") if not for_pdf else (lambda p: (bugs.UPLOADS / p).as_uri())

    def bar(n, total, color):
        return f"<span class=bar><i style='width:{100 * n / total if total else 0}%;background:{color}'></i></span>"

    total = st["total"] or 1
    status_rows = "".join(f"<tr><td>{bugs.STATUS_LABEL[s]}</td><td><b>{n}</b></td><td>{bar(n, total, ST_COLOR[s])}</td></tr>" for s, n in st["by_status"].items())
    sev_open = sum(st["by_severity"].values()) or 1
    sev_rows = "".join(f"<tr><td style='color:{SEV_COLOR[s]};font-weight:700;text-transform:capitalize'>{s}</td><td><b>{n}</b></td><td>{bar(n, sev_open, SEV_COLOR[s])}</td></tr>" for s, n in st["by_severity"].items())
    people = "".join(f"<tr><td>{e(p['name'])}</td><td>{p['open']}</td><td>{p['fixed']}</td><td>{p['closed']}</td></tr>" for p in st["people"]) or "<tr><td colspan=4>No bugs assigned yet</td></tr>"
    items = ""
    for b in open_rows:
        full = bugs.get(b["id"])
        pics = "".join(f"<img src='{img(f['path'])}'>" for f in [f for f in full["files"] if f.get("image")][:4])
        last = full["events"][-1]
        items += f"""<section><h3><span class=pill style='background:{SEV_COLOR.get(b['severity'], '#666')}'>{e(b['severity'])}</span>
          #{b['id']} {e(b['title'])} <span class=pill style='background:{ST_COLOR[b['status']]}'>{e(b['status_label'])}</span></h3>
          <div class=meta>{e(b['path'] or b['page_url'] or '')} · reported by {e(b['reporter'] or '–')} on {e(b['created'][:16])} ·
          assigned to {e(b['assignee'] or 'nobody')}{f" · reopened {b['reopen_count']}×" if b['reopen_count'] else ''}</div>
          {f"<p>{e(b['description'])}</p>" if b['description'] else ''}
          {f"<p><b>Steps:</b> {e(b['steps'])}</p>" if b['steps'] else ''}
          {f"<p><b>Expected:</b> {e(b['expected'])} · <b>Actual:</b> {e(b['actual'])}</p>" if b['expected'] or b['actual'] else ''}
          {f"<p class=meta>Element: <code>{e(b['selector'])}</code> {e(b['snippet'] or '')}</p>" if b['selector'] or b['snippet'] else ''}
          <p class=meta>Latest: {e(last['user'])}, {e(last['created'][:16])}: {e(last['text'] or last['kind'])}</p>
          <div class=pics>{pics}</div></section>"""
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><title>Bug report</title><style>
body{{font:13px/1.55 "Segoe UI",system-ui,sans-serif;color:#0F172A;margin:0 auto;max-width:1000px;padding:30px}}
h1{{font-size:24px;margin:0}} h2{{font-size:17px;border-bottom:2px solid #0F172A;padding-bottom:4px;margin-top:26px}}
h3{{font-size:14.5px;margin:0 0 4px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}}
.kpi{{display:flex;gap:28px;flex-wrap:wrap;margin:14px 0}} .kpi b{{display:block;font-size:24px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:24px}} table{{border-collapse:collapse;width:100%}}
td,th{{text-align:left;padding:5px 6px;border-bottom:1px solid #E2E6EC}} .bar{{display:inline-block;width:150px;height:8px;background:#EEF1F5;border-radius:4px;overflow:hidden}}
.bar i{{display:block;height:100%}} .pill{{color:#fff;font-size:10.5px;font-weight:700;padding:1px 8px;border-radius:999px;text-transform:capitalize}}
section{{border:1px solid #E2E6EC;border-radius:8px;padding:10px 14px;margin:10px 0;break-inside:avoid}} .meta{{color:#5B6577;font-size:12px}}
.pics{{display:flex;gap:8px;flex-wrap:wrap}} .pics img{{max-width:300px;max-height:180px;border:1px solid #ccd;border-radius:5px}} p{{margin:4px 0}}
</style></head><body>
<h1>Bug report</h1><div class=meta>Generated {datetime.now().strftime('%d %b %Y, %H:%M')} by Validex</div>
<div class=kpi><div><b>{st['total']}</b>bugs in total</div><div><b>{st['open']}</b>open</div><div><b>{st['by_status']['fixed']}</b>awaiting a tester</div>
<div><b>{st['by_status']['closed']}</b>closed</div><div><b>{fix_time(st['avg_fix_hours'])}</b>average time to fix</div>
<div><b>{st['reopen_rate'] if st['reopen_rate'] is not None else '–'}%</b>reopen rate</div></div>
<div class=grid><div><h2>By status</h2><table>{status_rows}</table></div><div><h2>Open by severity</h2><table>{sev_rows}</table></div></div>
<h2>By developer</h2><table><tr><th>Developer</th><th>Open</th><th>Fixed, awaiting a tester</th><th>Closed</th></tr>{people}</table>
<h2>Bugs not yet closed ({len(open_rows)}), most severe first</h2>{items or '<p>None. Every bug is closed.</p>'}
<h2>All bugs ({len(rows)})</h2><table><tr><th>#</th><th>Title</th><th>Severity</th><th>Status</th><th>Assignee</th><th>Reported</th><th>Closed</th></tr>
{''.join(f"<tr><td>{b['id']}</td><td>{e(b['title'])}</td><td style='color:{SEV_COLOR.get(b['severity'], '#666')};text-transform:capitalize'>{e(b['severity'])}</td><td>{e(b['status_label'])}</td><td>{e(b['assignee'] or '–')}</td><td>{e(b['created'][:16])}</td><td>{e((b['closed_at'] or '–')[:16])}</td></tr>" for b in rows)}</table>
</body></html>"""


def pdf(out_path):
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = b.new_page()
        p.set_content(build(for_pdf=True), wait_until="load")
        p.pdf(path=str(out_path), format="A4", print_background=True, margin={"top": "12mm", "bottom": "12mm", "left": "10mm", "right": "10mm"})
        b.close()
    return out_path
