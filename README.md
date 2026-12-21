# Validex
**By Syed Umer Ali Qazi** · codebase name: QuickCheck Pro (`qcpro/`)

**Live site:** https://validex-ox04.onrender.com (free hosting: the first visit after a quiet spell
takes about a minute to wake it, and data resets when it restarts)

Validex is a testing portal with logins for Admin, QA and Developer users. It does
**black-box testing** of websites, **white-box testing** of source code, keeps
**test cases** that QA writes or uploads, and runs a full **bug life cycle**
(QA reports → Dev fixes with comments and uploads → QA closes or reopens),
with reports and role-specific dashboards.

| Professor's checklist | Where it is |
|---|---|
| Login page | `/login`, first-run admin setup |
| User management (QA, Dev, Admin) | **User management** (admins) |
| QA: test case report & upload | **Test cases**: write, upload (CSV/JSON/TXT), run, test case report |
| Dev: fixed + comment & upload | Bug page → **Mark fixed** (comment required, files attached) |
| QA: close & reopen | Bug page → **Close as verified** / **Reopen** |
| Report | Test case, bug, quality and requirements reports (HTML + PDF) |
| Dashboard | Role-specific dashboard on login |

## White-box testing (code)

**White box (code)** → **Link a folder or file** (type its path, e.g.
`C:\Users\you\projects\my_app`; the code is read where it is and **Re-analyse**
picks up changes), **upload a copy** (`.zip` or one `.py`/`.js`/`.html` file), or
click **Use the practice app**. Validex then shows:

- **Functions**: every Python function with parameters, **cyclomatic complexity**
  (= number of basis paths = minimum test cases for basis path testing) and branch count.
- **Code issues** (static analysis with Python's `ast` module): hard-coded secrets,
  `eval`/`exec`, SQL built from strings (SQL injection), `debug=True`, bare and
  silent `except`, mutable default arguments, unused imports/variables, missing
  docstrings, functions that are too complex. JavaScript/HTML get pattern checks
  (eval, innerHTML, console.log, secrets, http:// resources, inline handlers).
  Every issue has a **Report bug** button.
- **Function lab** (click a function), with a **No-code / Code** switch:
  - *No-code*: a table of inputs → expected output. **Suggest inputs (BVA + EP)**
    fills in boundary values and equivalence classes from each parameter's type
    and default. Expected values can be a value (`10`, `"Gold"`, `[1, 2]`) or
    `raises ValueError`.
  - *Code*: the same tests as pytest code, editable, run with pytest.
  - After a run: pass/fail per row, the source with **covered / missed / one-branch-only
    lines highlighted**, **statement coverage** and **branch coverage** (true/false
    outcome of every `if`, `while` and `for`).
  - **Save rows as test cases**, or **Report failures as a bug**.
- **Routes & API tests** (grey box): every Flask / FastAPI / Django route found in
  the code (with blueprint prefixes and the query parameters it reads) is called on
  the running app: a normal request, numbers replaced with text, missing
  parameters, unknown ids, empty and malformed bodies. Server errors (5xx) fail,
  accepting bad input warns, PUT/PATCH/DELETE are not called. **Route coverage**
  shows which routes the website scan and the API tests reached.

## The practice app (`demo_code/`)

One small Flask app, *Greenfield School Library*, tested both ways: Validex serves
it at `/demo` (black box), and **Use the practice app** analyses the same folder
(white box). Its deliberate bugs, and how each side finds them, are listed in
`demo_code/README.md`. Run it alone with `python demo_code/webapp.py`.

Python functions run in a separate process with a 15-second limit. That stops
infinite loops and crashes, but it is not a security sandbox: only upload code
you trust.

## Test cases

**Test cases** is where QA manages tests. Three types, one list:

| Type | What it is | How it runs |
|---|---|---|
| Black box | Steps on a website (goto, fill, click, expect_text…) | Chromium, screenshot after every step |
| White box | One function: inputs → expected | Separate Python process, with coverage |
| Code | Any pytest code (unit tests or Playwright) | pytest |

- **New test case**, **Upload test cases** (samples: `static/samples/test_cases.csv`
  for black box, `static/samples/whitebox_cases.csv` for white box), **Run selected / Run all**.
- Each case keeps a **run history**; **View as code** shows any no-code case as pytest.
- A failed case → **Report bug from this failure**, pre-filled and linked back to the case.
- **Test case report** (HTML + PDF): results by type, white-box coverage per function,
  static analysis, and every case with expected vs actual.
- QA and Admin write and run test cases; Developers can view and run them to check fixes.

## Black-box testing (websites)

Enter one website address. Validex finds every page on the site, opens
each one in a real Chromium browser, runs 60+ checks across six categories,
scores the site out of 100, and shows everything on a dashboard: what's
lacking, where it is, and how to fix it. It also writes a Pytest test file
from what it found, so CI can catch anything that breaks later.

## Run it

```powershell
python -m venv .venv
.venv\Scripts\activate                 # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python get_assets.py                   # optional: downloads axe-core (see below)
python app.py
```

Open http://localhost:8080 and click **Use the practice site**, then **Start scan**.
Different port: `$env:PORT=8765; python app.py`.

## Deploy it (Render, free)

The `Dockerfile` builds everything Validex needs, Chromium included.

1. Sign in at **render.com** with GitHub → **New → Web Service** → pick this repository.
2. Render finds the `Dockerfile` (language **Docker**). Choose instance type **Free**.
3. Under **Environment Variables** add **`ADMIN_PASSWORD`** (and optionally `ADMIN_USERNAME`, default `admin`).
   The admin is created from it at start-up; the first-run setup page is turned off in the container,
   so nobody else can make themselves admin.
4. **Deploy Web Service.** The first build takes several minutes. Every push to `main` redeploys.
5. Log in as the admin and add Tester and Developer accounts with strong passwords in **User management**.

Good to know:
- Free services keep no data: scans, bugs, test cases and users are reset when the service restarts,
  redeploys or sleeps, and the admin is created again from the secret.
- They sleep after 15 minutes without visits; the next visit takes about a minute to wake it.
- 512 MB of memory: scans use one browser at a time there (`VALIDEX_MAX_WORKERS=1`), so keep to Quick or Standard depth.
- Developer and Admin accounts can run uploaded Python code on the server. Give those roles only to people you trust.
- Any Docker host works the same way: `docker run -p 7860:7860 -e ADMIN_PASSWORD=… validex`.

## Login, roles and bug tracking

**First run:** opening the dashboard asks you to create the **admin** account. Tick
*Also create demo accounts* to get **qa / qa12345** and **dev / dev12345** for a presentation.
After that, everyone logs in at `/login`. Passwords are stored as salted PBKDF2 hashes.

| Role | Can do |
|---|---|
| **Admin** | Everything, plus **Team**: add users, change roles, reset passwords, turn accounts off (the last admin can't be removed) |
| **QA** | Run scans and requirement tests, **report bugs** (from any issue, failed requirement or scenario, or by hand), assign them, **re-test**, **close** or **reopen** |
| **Developer** | See all bugs, **start work** on and **mark fixed** the bugs assigned to them, with a required comment and uploads. Can't run scans or close bugs |

**Bug life cycle**

```
New → Assigned → In progress → Fixed → Closed
                     ↑            │       │
                     └─ Reopened ←┴───────┘   (QA: the fix didn't work)
```

- **Report bug** buttons sit next to every issue in *Issues*, every problem in a page's
  details, and every failed requirement. The form is pre-filled with the page, element,
  severity, how-to-fix advice and the scan's screenshots. It warns you if the same problem
  already has an open bug.
- Each bug page shows a progress bar, details, all evidence and uploads, and a full
  **history** of who did what and when, with comments, files and screenshots.
- **Re-test on the live site** (QA) re-runs the bug's check on its page and adds the result
  and a fresh screenshot to the history, so the close or reopen decision has proof.
- Developers must say what they fixed; QA must say why they're reopening.

**Dashboards** are different per role: QA sees open bugs, fixes awaiting their check,
reopen rate and average time to fix; developers see their assigned bugs. Both get bugs by
status and severity, a per-developer chart and recent activity.

**Bug report** (Bugs → Bug report / PDF): totals, status and severity breakdowns, per-developer
numbers, average time to fix, reopen rate, every open bug with its evidence images, and a
table of all bugs.

## Starting a scan

- **What to test**: **UI** (accessibility, performance, SEO, mobile, security),
  **Functional** (links, forms, buttons, JavaScript errors, 404 handling), or **Both**.
- **How deep**: Quick (10 pages), Standard (40) or Deep (150).
- **Advanced options**: only scan or skip certain paths, set your own page
  limit, ignore robots.txt, and **log in first** to test pages behind a login.

Pages are found from `sitemap.xml`, `robots.txt` and by following links, so
pages that are only in the sitemap are found too. Several browser workers test
pages at the same time.

## Test requirements: test only what you ask for

On **New scan**, the optional **Test requirements** box takes requirements three ways,
and they can be mixed:

- **Write**: one requirement per line, in plain English. An ID like `R1:` is optional.
- **Checklist**: tick exact checks from the full list, grouped by category.
- **Import file**: `.txt` (one per line), `.csv` with a `requirement` column (and optional `id`),
  `.csv` test cases (`case_id, title, action, target, value`), or `.json`
  (`{"requirements": [...], "test_cases": [...]}`). Examples are in `static/samples/`.

```
R1: All images must have alt text
R2: Pages must load in under 2 seconds
R3: The contact form must reject an empty submission
R4: Logging in with student / library123 should show "Welcome back"
R5: Search for "karachi" on /search should show "A Short History of Karachi"
R6: On /login, type "student" into "Username", type "wrong" into "Password", click "Log in", then see "Wrong username or password"
R7: Only test pages under /blog
```

Each line becomes one of:

| Kind | Written like | What happens |
|---|---|---|
| **Checks** | names what to check: links, images, alt text, forms, titles, contrast, mobile, load time, security… | Only those checks run. Numbers set limits (“under 2 seconds”, “under 1 MB”). A page name (“the contact form”, “on /about”) limits it to matching pages |
| **Scenario** | steps with quoted text: open, type … into …, click, press, select, then see … | The steps run in a real browser, with a screenshot after every step. Shortcuts: “log in with user / password … should show "…"”, “search for "…" … should show "…"” |
| **Scope** | “Only test pages under /blog”, “Skip /admin” | Limits which pages are scanned |
| **Not understood** | anything else | Shown in red in the preview and the report, and not run |

An **Understood as** preview shows what each line turned into before you start. With
requirements, the scan only runs what they need. Without any, it runs the full scan.

Results:
- **Requirements tab**: met / not met donut, a **traceability matrix** (requirement → mapped
  tests → coverage → result), and evidence per requirement: failing pages with the exact
  elements and screenshots, metrics, passing pages, and a screenshot after every scenario step.
- **Requirements report** (Report & tests → Requirements report): the same as a PDF.
- CI: `REQUIREMENTS=requirements.txt pytest` makes every requirement its own test.

## What it checks

| Category | Checks |
|---|---|
| **Accessibility** | Missing alt text, unlabelled fields, buttons and links with no name, colour contrast (calculated per element), page language, heading order, duplicate IDs, empty headings, main landmark, positive tabindex. With axe-core installed: axe's full WCAG rule set instead |
| **Performance** | Full load time, server response (TTFB), Largest Contentful Paint, layout shift (CLS), page weight, request count, oversized images, heaviest files |
| **SEO** | Title missing / length / duplicated across pages, meta description, h1, canonical link, social sharing tags, noindex, pages only reachable from the sitemap |
| **Mobile** | Viewport tag, sideways scrolling on a 375px phone (and which element causes it), tap targets, tiny text |
| **Security** | HTTPS, insecure files on secure pages, Content-Security-Policy, clickjacking protection, nosniff, HSTS, Referrer-Policy, server version leaks |
| **Functionality** | Every link on the site (internal broken links are critical), redirect chains, JavaScript errors, files that fail to load, broken images, every form submitted **empty, with invalid values and with valid values**, stand-alone buttons, proper 404 page |

Each problem has a severity (critical, serious, moderate, minor), the page,
the exact element (CSS selector and HTML), a cropped screenshot of the element
where possible, and advice on how to fix it.

## Scores

Each page gets a score out of 100 per category: failed rules cost points by
severity (critical 25, serious 12, moderate 6, minor 2), with a bit more for
repeat instances. The site's category score is 70% the average page and 30%
the worst page, minus site-wide problems. The overall score is the average of
the categories, graded A (90+) to F (under 60).

## The dashboard

- **Live scan**: pages tested so far, tests run, passed / warnings / failed, a live donut chart and a feed of finished pages.
- **Overview**: overall score gauge and grade, KPIs, a pass/warn/fail donut, a category radar chart, category score bars, issues by severity, *Fix these first*, the pages needing the most work, the slowest pages, and the score over time.
- **Issues**: every problem type grouped, filterable by category, severity and search, with how to fix it and every page, element and screenshot crop affected.
- **Pages**: a sortable table of every page with its scores, load time, size and issues. Click a row for desktop and phone screenshots, performance metrics and every check that ran.
- **Site map**: the whole site as a tree, coloured by page health.
- **Compare**: pick an earlier scan of the same site and see score changes, what got fixed and what newly broke.
- **Report & tests**: download the PDF report, open the HTML report, or download the generated test file.

## The report

*What's lacking and where*: a summary, category scores, the 10 fixes that
matter most (with how to fix each), every issue by category with the pages,
elements and crops, and a page-by-page table. Download it as a PDF.

## Generated test code

**Report & tests → Download test file** gives you a ready-to-run Pytest +
Playwright file built from the scan. It locks in what works today:

- every working page loads with the same title and main heading
- every working internal link still works
- forms that validate empty input keep doing so
- pages without JavaScript errors stay that way

Problems the scan found are included as expected failures (xfail). When one
is fixed, pytest reports it as XPASS. Point it at another server with
`BASE_ORIGIN=https://staging.example.com pytest test_yoursite.py`.

## axe-core (optional)

`python get_assets.py` downloads axe-core, the accessibility engine behind
Google Lighthouse, into `vendor/`. When it's there, QuickCheck Pro uses
axe-core's WCAG rules; when it isn't, the built-in accessibility rules run.
The rest of the app needs no downloads: the charts are drawn in SVG.

## Pytest / CI

```bash
python app.py                      # only needed for the practice site
pytest --html=reports/report.html --self-contained-html
SCAN_URL=https://your-site.com SCAN_MODE=ui SCAN_DEPTH=deep MIN_SCORE=80 pytest
```

Every check on every page becomes a test. Critical and serious problems fail;
moderate and minor ones show as xfail. The GitHub Actions workflow runs a scan
on every push and uploads the pytest report and screenshots. While it points at
the practice site the build is red on purpose.

## Files

```
app.py                      Flask server and API
qcpro/scanner.py            Crawl + parallel browser workers + site-wide checks
qcpro/crawl.py              URL clean-up, sitemap.xml, robots.txt, scope rules
qcpro/checks/probe.js       Runs in each page: gathers everything in one pass
qcpro/checks/ui.py          Accessibility, performance, SEO, mobile, security rules
qcpro/checks/functional.py  Forms, buttons, link checker, 404 handling
qcpro/rules.py              Every rule: category, severity, title, how to fix
qcpro/scoring.py            Page, category and overall scores
qcpro/db.py                 SQLite storage (data/quickcheck.db)
qcpro/views.py              Queries for the dashboard, report and comparisons
qcpro/report.py             HTML and PDF report
qcpro/codegen.py            Generates the Pytest test file
qcpro/requirements.py       Turns text, checklist and files into tests
qcpro/steps.py              Runs scenario steps with a screenshot per step
qcpro/verdicts.py           Decides met / not met and gathers evidence
qcpro/req_report.py         Requirements report (HTML and PDF)
qcpro/auth.py               Users, password hashing, login sessions, role checks
qcpro/bugs.py               Bug life cycle, permissions, history, uploads, re-test, statistics
qcpro/bug_report.py         Bug report (HTML and PDF)
qcpro/whitebox.py           Code upload, static analysis, suggested inputs, running functions
qcpro/fn_runner.py          Runs one function in its own process and measures coverage
qcpro/testcases.py          Test cases: create, upload, run, history, view as code
qcpro/testcase_report.py    Test case report (HTML and PDF)
qcpro/apitest.py            Route discovery, API tests on the live app, route coverage
static/login.html           Login and first-run setup
static/team.js              Dashboards, bugs, bug pages, report-bug form, team management
static/portal.js            White box (code, function lab, coverage) and test case screens
static/                     Dashboard (index.html, app.js, charts.js, style.css)
tests/test_scan.py          Pytest wrapper for CI (website scan)
tests/test_whitebox.py      Tests for the white-box engine, using the practice app
get_assets.py               Optional axe-core download
demo_code/                  Practice app with deliberate bugs: served at /demo and used as practice code
```
