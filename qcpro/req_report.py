"""
Requirements report: one section per requirement with its verdict and the
evidence behind it (screenshots, elements, metrics, scenario steps), plus a
requirements traceability matrix. HTML in the browser, PDF via Chromium.
"""
import html
from pathlib import Path

from playwright.sync_api import sync_playwright

from . import db, verdicts, views
from .rules import CATEGORY_LABEL
from .steps import PASS_FIELD, SEARCH_FIELD, SUBMIT, USER_FIELD

LABEL = {"met": "Met", "not_met": "Not met", "not_tested": "Not tested", "not_understood": "Not understood", "applied": "Applied"}
COLOR = {"met": "#15803D", "not_met": "#B91C1C", "not_tested": "#A16207", "not_understood": "#64748B", "applied": "#0F766E"}


def nice_target(t):
    return {USER_FIELD: "login field", PASS_FIELD: "password field", SUBMIT: "submit button", SEARCH_FIELD: "search box"}.get(t, t[5:] if t.startswith("text=") else t)


def build(sid, for_pdf=False):
    e = html.escape
    s = views.scan(sid)
    reqs = verdicts.listing(sid)
    sm = verdicts.summary(sid)
    img = (lambda f: f"/shots/{sid}/{f}") if not for_pdf else (lambda f: (db.DATA / "scans" / sid / f).as_uri())

    matrix = ""
    for r in reqs:
        ev = r["evidence"] or {}
        tests = r["tests"] or []
        mapped = (", ".join(e(t["title"]) for t in tests if t["type"] == "rule") if r["kind"] == "checks" else
                  f"{len(tests)} scenario steps" if r["kind"] == "scenario" else e(r["understood"] or r["problem"] or ""))
        where = (f"{ev.get('pages_checked', 0)} page(s)" if r["kind"] == "checks" else "browser scenario" if r["kind"] == "scenario" else "–")
        matrix += (f"<tr><td><b>{e(r['rid'])}</b></td><td>{e(r['text'])}</td><td>{mapped}</td><td>{where}</td>"
                   f"<td><span class=pill style='background:{COLOR[r['status']]}'>{LABEL[r['status']]}</span></td></tr>")

    sections = []
    for r in reqs:
        ev = r["evidence"] or {}
        body = f"<p class=muted>Understood as: {e(r['understood'] or r['problem'] or '')}</p>"
        if r["kind"] == "checks" and "tested" in ev:
            body += f"<p>{ev['tested'] - ev['failed']} of {ev['tested']} checks passed across {ev['pages_checked']} page(s).</p>"
            if ev.get("note"):
                body += f"<p class=muted>{e(ev['note'])}</p>"
            for m in ev.get("metrics", []):
                body += "<table class=t><tr><th>Page</th><th>" + e(m["label"]) + "</th></tr>" + "".join(
                    f"<tr><td class=u>{e(v['path'])}</td><td>{round(v['value'] / 1000, 2) if m['unit'] == 'bytes' else v['value']} {'KB' if m['unit'] == 'bytes' else 'ms'}</td></tr>" for v in m["values"]) + "</table>"
            for fp in ev.get("failing", []):
                items = "".join(f"<div class=it><div><b>{e(i['title'])}</b> <span class=sev>{e(i['severity'])}</span>"
                                f"{'<br><code>' + e(i['selector']) + '</code>' if i['selector'] else ''}"
                                f"{'<div class=u>' + e(i['snippet']) + '</div>' if i['snippet'] else ''}{e(i['detail'] or '')}</div>"
                                f"{'<img class=crop src=' + chr(39) + img(i['crop']) + chr(39) + '>' if i.get('crop') else ''}</div>" for i in fp["issues"])
                shot = f"<img class=page src='{img(fp['shot'])}'>" if fp.get("shot") else ""
                body += f"<div class=fail><h4>Where it fails: <span class=u>{e(fp['path'])}</span></h4><div class=fg><div>{items}</div>{shot}</div></div>"
            if ev.get("passing"):
                body += f"<p class=ok>Passed on: <span class=u>{', '.join(e(p) for p in ev['passing'][:20])}{' …' if len(ev['passing']) > 20 else ''}</span></p>"
            if r["status"] == "met" and ev.get("samples"):
                body += "<div class=samples>" + "".join(f"<figure><img src='{img(x['shot'])}'><figcaption>{e(x['path'])}</figcaption></figure>" for x in ev["samples"] if x.get("shot")) + "</div>"
        elif r["kind"] == "scenario" and ev.get("steps"):
            body += f"<p>{e(ev['summary'])} · {ev['ms']} ms</p><div class=steps>"
            for i, st in enumerate(ev["steps"], 1):
                body += (f"<figure class={st['status']}><figcaption><b>{i}. {e(st['action'])}</b> {e(nice_target(st['target']))} {e(st['value'])}"
                         f"<br><span>{e(st['detail'])}</span></figcaption>{'<img src=' + chr(39) + img(st['shot']) + chr(39) + '>' if st.get('shot') else ''}</figure>")
            body += "</div>"
        elif ev.get("note"):
            body += f"<p>{e(ev['note'])}</p>"
        sections.append(f"<section><h3><span class=pill style='background:{COLOR[r['status']]}'>{LABEL[r['status']]}</span> {e(r['rid'])}: {e(r['text'])}</h3>{body}</section>")

    verdict = (f"<b>{sm['met']} of {sm['met'] + sm['not_met']}</b> testable requirements were met"
               + (f", {sm['not_tested']} could not be tested" if sm["not_tested"] else "")
               + (f", {sm['not_understood']} were not understood" if sm["not_understood"] else "") + ".")
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><title>Requirements report: {e(s['host'])}</title><style>
body{{font:13px/1.55 "Segoe UI",system-ui,sans-serif;color:#0F172A;margin:0 auto;max-width:1000px;padding:30px}}
h1{{font-size:24px;margin:0}} h2{{font-size:17px;border-bottom:2px solid #0F172A;padding-bottom:4px;margin-top:28px}}
h3{{font-size:15px;margin:22px 0 4px;display:flex;gap:10px;align-items:center}} h4{{font-size:13px;margin:6px 0}}
.muted{{color:#5B6577}} .ok{{color:#15803D}} .u{{font-family:Consolas,monospace;font-size:11.5px;word-break:break-all}} code{{font-size:11.5px}}
.pill{{color:#fff;font-size:11px;font-weight:700;padding:2px 9px;border-radius:999px;white-space:nowrap}}
.kpi{{display:flex;gap:26px;margin:14px 0}} .kpi b{{display:block;font-size:24px}}
table{{border-collapse:collapse;width:100%}} td,th{{text-align:left;vertical-align:top;padding:6px 7px;border-bottom:1px solid #E2E6EC}}
.t{{width:auto;margin:6px 0}} section{{break-inside:avoid-page;border-top:1px solid #E2E6EC;padding-top:4px}}
.fail{{background:#FEF2F2;border-radius:8px;padding:8px 12px;margin:8px 0}} .fg{{display:grid;grid-template-columns:1fr 260px;gap:12px}}
.it{{display:grid;grid-template-columns:1fr auto;gap:8px;padding:5px 0;border-bottom:1px solid #F3D4D4}} .sev{{font-size:11px;color:#B91C1C}}
img.crop{{max-width:180px;max-height:80px;border:1px solid #ccd;background:#fff}} img.page{{width:100%;border:1px solid #ccd;border-radius:6px}}
.samples{{display:flex;gap:10px}} .samples figure{{margin:0;width:220px}} .samples img{{width:100%;border:1px solid #ddd;border-radius:6px}} figcaption{{font-size:11px;color:#5B6577}}
.steps{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}} .steps figure{{margin:0;border:1px solid #E2E6EC;border-top:3px solid #15803D;border-radius:6px;padding:6px}}
.steps figure.fail{{border-top-color:#B91C1C;background:#FEF2F2}} .steps figure.skip{{border-top-color:#94A3B8;opacity:.7}} .steps img{{width:100%;margin-top:4px;border:1px solid #eee}}
.steps figcaption span{{color:#5B6577}} .steps figure.fail figcaption span{{color:#B91C1C}}
</style></head><body>
<h1>Requirements test report</h1>
<div class=muted>{e(s['url'])} · {e(s['started'])} · {len(reqs)} requirement(s)</div>
<h2>Verdict</h2><p>{verdict}</p>
<div class=kpi><div><b>{sm['met']}</b>met</div><div><b>{sm['not_met']}</b>not met</div><div><b>{sm['not_tested']}</b>not tested</div>
<div><b>{sm['not_understood']}</b>not understood</div><div><b>{sm['rate'] if sm['rate'] is not None else '–'}%</b>met rate</div></div>
<h2>Requirements traceability matrix</h2>
<table><tr><th>ID</th><th>Requirement</th><th>Mapped tests</th><th>Coverage</th><th>Result</th></tr>{matrix}</table>
<h2>Evidence</h2>{''.join(sections)}
</body></html>"""


def pdf(sid, out_path):
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = b.new_page()
        p.set_content(build(sid, for_pdf=True), wait_until="load")
        p.pdf(path=str(out_path), format="A4", print_background=True, margin={"top": "12mm", "bottom": "12mm", "left": "10mm", "right": "10mm"})
        b.close()
    return out_path
