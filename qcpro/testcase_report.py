"""Test case report: summary, results by type, white-box coverage per function, code analysis, and every test case."""
import html
from datetime import datetime

from playwright.sync_api import sync_playwright

from . import db, testcases, whitebox

ST = {"pass": ("Passed", "#15803D"), "fail": ("Failed", "#DC2626"), "error": ("Error", "#EA580C"), "not_run": ("Not run", "#64748B")}
SEV_COLOR = {"critical": "#B91C1C", "serious": "#EA580C", "moderate": "#CA8A04", "minor": "#64748B"}


def build(for_pdf=False):
    e = html.escape
    st = testcases.stats()
    rows = testcases.listing()
    total = st["total"] or 1

    def bar(n, color):
        return f"<span class=bar><i style='width:{100 * n / total}%;background:{color}'></i></span>"

    status_rows = "".join(f"<tr><td>{ST[s][0]}</td><td><b>{n}</b></td><td>{bar(n, ST[s][1])}</td></tr>" for s, n in st["by_status"].items())
    type_rows = "".join(f"<tr><td>{e(testcases.TYPES[t])}</td>" + "".join(f"<td>{v[s]}</td>" for s in ST) + f"<td><b>{sum(v.values())}</b></td></tr>"
                        for t, v in st["by_type"].items())

    # latest white-box coverage per function
    cov = {}
    for r in rows:
        if r["type"] != "whitebox" or r["status"] == "not_run":
            continue
        run = db.q("SELECT detail, created FROM test_runs WHERE case_id=? ORDER BY id DESC LIMIT 1", (r["id"],), one=True)
        if not run:
            continue
        import json
        c = (json.loads(run["detail"] or "{}") or {}).get("coverage")
        key = (r["codebase_id"], r["function"])
        if c and (key not in cov or run["created"] > cov[key][1]):
            cov[key] = (c, run["created"])
    cov_rows = "".join(
        f"<tr><td><code>{e(f)}</code></td><td>{c['covered']}/{c['statements']}</td><td><b>{c['statement_pct']}%</b></td>"
        f"<td>{c['branches_taken']}/{c['branches']}</td><td><b>{c['branch_pct']}%</b></td><td>{', '.join(map(str, c['missed'])) or '–'}</td></tr>"
        for (cb, f), (c, _) in sorted(cov.items(), key=lambda kv: kv[0][1]))

    code_part = ""
    latest = {}
    for cb in whitebox.listing():              # newest first: keep the latest upload of each project
        latest.setdefault(cb["name"], cb)
    for cb in list(latest.values())[:3]:
        a = (whitebox.get(cb["id"]) or {}).get("analysis", {})
        s = a.get("summary", {})
        iss = a.get("issues", [])
        code_part += f"""<h3>{e(cb['name'])} <span class=meta>({s.get('files', 0)} files, {s.get('lines', 0)} lines, {s.get('functions', 0)} functions,
          average complexity {s.get('avg_complexity') or '–'}, uploaded {e(cb['created'][:16])})</span></h3>
          <table><tr><th>Severity</th><th>Problem</th><th>Where</th><th>Detail</th></tr>{''.join(
            f"<tr><td style='color:{SEV_COLOR[i['severity']]};font-weight:700;text-transform:capitalize'>{i['severity']}</td><td>{e(i['title'])}</td>"
            f"<td><code>{e(i['file'])}:{i['line']}</code></td><td>{e(i['detail'][:120])}</td></tr>" for i in iss[:40]) or '<tr><td colspan=4>No problems found.</td></tr>'}</table>"""

    def what(r):
        if r["type"] == "whitebox":
            return f"<code>{e((r['function'] or '').replace(':', '.'))}({e(r['inputs'] or '')})</code>"
        if r["type"] == "blackbox":
            return e(" → ".join(f"{s['action']} {s.get('target') or ''} {s.get('value') or ''}".strip() for s in r["steps"][:6]))
        return "pytest code"

    case_rows = "".join(
        f"<tr><td><b>{e(r['code'])}</b></td><td>{e(r['title'])}</td><td>{e(r['type'])}</td><td style='text-transform:capitalize'>{e(r['priority'] or '')}</td>"
        f"<td class=small>{what(r)}</td><td class=small>{e(r['expected'] or ('see steps' if r['type'] == 'blackbox' else ''))}</td>"
        f"<td class=small>{e((r['last_actual'] or '')[:140])}</td>"
        f"<td><span class=pill style='background:{ST[r['status']][1]}'>{ST[r['status']][0]}</span></td>"
        f"<td class=small>{e((r['last_run'] or '–')[:16])}</td><td>{('#' + str(r['bug_id'])) if r['bug_id'] else '–'}</td></tr>" for r in rows)

    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><title>Test case report</title><style>
body{{font:13px/1.55 "Segoe UI",system-ui,sans-serif;color:#0F172A;margin:0 auto;max-width:1100px;padding:30px}}
h1{{font-size:24px;margin:0}} h2{{font-size:17px;border-bottom:2px solid #0F172A;padding-bottom:4px;margin-top:26px}} h3{{font-size:14px;margin:16px 0 6px}}
.kpi{{display:flex;gap:28px;flex-wrap:wrap;margin:14px 0}} .kpi b{{display:block;font-size:24px}}
.grid{{display:grid;grid-template-columns:1fr 1.4fr;gap:24px}} table{{border-collapse:collapse;width:100%}}
td,th{{text-align:left;padding:5px 6px;border-bottom:1px solid #E2E6EC;vertical-align:top}} th{{font-size:11.5px;color:#5B6577}}
.bar{{display:inline-block;width:150px;height:8px;background:#EEF1F5;border-radius:4px;overflow:hidden}} .bar i{{display:block;height:100%}}
.pill{{color:#fff;font-size:10.5px;font-weight:700;padding:1px 8px;border-radius:999px;white-space:nowrap}}
.meta{{color:#5B6577;font-size:12px;font-weight:400}} .small{{font-size:11.5px;word-break:break-word}} code{{font-size:11.5px}}
tr{{break-inside:avoid}}
</style></head><body>
<h1>Test case report</h1><div class=meta>Generated {datetime.now().strftime('%d %b %Y, %H:%M')} by Validex</div>
<div class=kpi><div><b>{st['total']}</b>test cases</div><div><b>{st['by_status']['pass']}</b>passed</div><div><b>{st['by_status']['fail']}</b>failed</div>
<div><b>{st['by_status']['not_run']}</b>not run</div><div><b>{st['pass_rate'] if st['pass_rate'] is not None else '–'}%</b>pass rate</div>
<div><b>{st['executed_pct'] if st['executed_pct'] is not None else '–'}%</b>executed</div></div>
<div class=grid><div><h2>By result</h2><table>{status_rows}</table></div>
<div><h2>By type</h2><table><tr><th>Type</th>{''.join(f'<th>{v[0]}</th>' for v in ST.values())}<th>Total</th></tr>{type_rows}</table></div></div>
<h2>White-box coverage (latest run per function)</h2>
<table><tr><th>Function</th><th>Statements</th><th>Statement coverage</th><th>Branches</th><th>Branch coverage</th><th>Lines never run</th></tr>
{cov_rows or '<tr><td colspan=6>No white-box test cases have been run yet.</td></tr>'}</table>
<h2>Static code analysis</h2>{code_part or '<p>No code uploaded.</p>'}
<h2>All test cases ({len(rows)})</h2>
<table><tr><th>ID</th><th>Title</th><th>Type</th><th>Priority</th><th>Test</th><th>Expected</th><th>Actual (last run)</th><th>Result</th><th>Run</th><th>Bug</th></tr>
{case_rows or '<tr><td colspan=10>No test cases yet.</td></tr>'}</table>
</body></html>"""


def pdf(out_path):
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = b.new_page()
        p.set_content(build(for_pdf=True), wait_until="load")
        p.pdf(path=str(out_path), format="A4", landscape=True, print_background=True,
              margin={"top": "10mm", "bottom": "10mm", "left": "8mm", "right": "8mm"})
        b.close()
    return out_path
