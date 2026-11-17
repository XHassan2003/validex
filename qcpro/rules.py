"""
Every rule QuickCheck Pro can report, with its category, default severity,
a plain title, and advice on how to fix it.

Severity: critical > serious > moderate > minor
Category: accessibility, performance, seo, mobile, security, functionality
"""

UI_CATEGORIES = ["accessibility", "performance", "seo", "mobile", "security"]
FUNCTIONAL_CATEGORIES = ["functionality"]
CATEGORIES = UI_CATEGORIES + FUNCTIONAL_CATEGORIES
CATEGORY_LABEL = {"accessibility": "Accessibility", "performance": "Performance", "seo": "SEO",
                  "mobile": "Mobile", "security": "Security", "functionality": "Functionality"}
SEVERITIES = ["critical", "serious", "moderate", "minor"]

R = {}


def rule(rid, category, severity, title, fix):
    R[rid] = {"id": rid, "category": category, "severity": severity, "title": title, "fix": fix}


# ---------------------------------------------------------------- accessibility
rule("image-alt", "accessibility", "serious", "Images without alt text",
     "Add an alt attribute describing the image, e.g. alt=\"Students reading in the library\". Use alt=\"\" for purely decorative images.")
rule("label", "accessibility", "serious", "Form fields without a label",
     "Connect a <label for=\"fieldId\"> to every input, or wrap the input in a <label>. Placeholders are not labels.")
rule("button-name", "accessibility", "critical", "Buttons with no accessible name",
     "Give each button visible text, or an aria-label if it only shows an icon.")
rule("link-name", "accessibility", "serious", "Links with no accessible name",
     "Put text inside every link, or give icon links an aria-label describing where they go.")
rule("color-contrast", "accessibility", "serious", "Text with low colour contrast",
     "Make text at least 4.5:1 against its background (3:1 for large text). Darken the text or lighten the background.")
rule("html-has-lang", "accessibility", "serious", "Page language not set",
     "Add the language to the html tag: <html lang=\"en\">.")
rule("heading-order", "accessibility", "moderate", "Heading levels skipped",
     "Use headings in order (h1, then h2, then h3). Don't jump from h1 to h3 just for a smaller size; use CSS for size.")
rule("duplicate-id", "accessibility", "minor", "Duplicate element IDs",
     "Every id must be unique on the page. Rename the duplicates.")
rule("empty-heading", "accessibility", "moderate", "Empty headings",
     "Remove empty heading tags or put text in them.")
rule("landmark-main", "accessibility", "minor", "No main landmark",
     "Wrap the page's main content in a <main> element so screen-reader users can jump to it.")
rule("tabindex", "accessibility", "moderate", "Positive tabindex values",
     "Avoid tabindex greater than 0; it breaks the natural keyboard order. Use tabindex=\"0\" or reorder the HTML.")

# ---------------------------------------------------------------- performance
rule("slow-load", "performance", "serious", "Slow page load",
     "Reduce what the page loads before it is usable: compress images, defer non-critical scripts, and cache static files.")
rule("slow-server", "performance", "moderate", "Slow server response (TTFB)",
     "The server takes too long to start sending the page. Add caching, optimise database queries, or use a CDN.")
rule("lcp", "performance", "serious", "Main content appears late (LCP)",
     "The largest element (usually a hero image or heading) shows late. Make that image smaller, preload it, and avoid render-blocking CSS/JS.")
rule("cls", "performance", "moderate", "Layout shifts while loading (CLS)",
     "Content jumps as the page loads. Set width and height on images and embeds, and reserve space for banners and ads.")
rule("page-weight", "performance", "moderate", "Heavy page",
     "The page downloads a lot of data. Compress and resize images, use modern formats (WebP/AVIF), and remove unused scripts.")
rule("request-count", "performance", "minor", "Too many requests",
     "The page makes many separate requests. Combine files, lazy-load below-the-fold images, and remove unused third-party scripts.")
rule("large-image", "performance", "moderate", "Oversized images",
     "Serve images close to the size they're displayed at, and compress them.")

# ---------------------------------------------------------------- seo
rule("title-missing", "seo", "serious", "Missing page title",
     "Add a unique, descriptive <title> of about 30–60 characters.")
rule("title-length", "seo", "minor", "Title too short or too long",
     "Keep titles between about 15 and 60 characters so search results show them in full.")
rule("duplicate-title", "seo", "moderate", "Same title on several pages",
     "Give every page its own title describing that page.")
rule("meta-description", "seo", "moderate", "Missing meta description",
     "Add <meta name=\"description\" content=\"…\"> with a 70–160 character summary of the page.")
rule("h1-missing", "seo", "moderate", "No h1 heading",
     "Give every page one h1 that says what the page is about.")
rule("h1-multiple", "seo", "minor", "More than one h1",
     "Use a single h1 per page and h2–h6 for sections.")
rule("canonical", "seo", "minor", "No canonical link",
     "Add <link rel=\"canonical\" href=\"…\"> so search engines know the preferred URL.")
rule("social-tags", "seo", "minor", "No social sharing tags",
     "Add Open Graph tags (og:title, og:description, og:image) so links look good when shared.")
rule("noindex", "seo", "moderate", "Page hidden from search engines",
     "This page has a noindex robots tag. Remove it if the page should appear in search results.")
rule("orphan-page", "seo", "minor", "Page only reachable from the sitemap",
     "No other page links here. Link to it from navigation or related pages.")

# ---------------------------------------------------------------- mobile
rule("viewport", "mobile", "serious", "No mobile viewport tag",
     "Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"> to the head.")
rule("horizontal-scroll", "mobile", "serious", "Page scrolls sideways on phones",
     "Something is wider than the screen. Use max-width: 100% on images and tables, and avoid fixed pixel widths.")
rule("tap-target", "mobile", "moderate", "Tap targets too small",
     "Make buttons, fields and block links at least 44×44 px on phones, with space between them.")
rule("small-text", "mobile", "minor", "Text too small on phones",
     "Use at least 12px (ideally 16px) for body text.")

# ---------------------------------------------------------------- security
rule("not-https", "security", "serious", "Page not served over HTTPS",
     "Serve the whole site over HTTPS and redirect http:// to https://.")
rule("mixed-content", "security", "serious", "Insecure files on a secure page",
     "Load every image, script and stylesheet over https://.")
rule("header-csp", "security", "moderate", "No Content-Security-Policy header",
     "Add a Content-Security-Policy header to limit where scripts and other files can load from.")
rule("header-frame", "security", "moderate", "Page can be embedded by other sites",
     "Add X-Frame-Options: DENY (or CSP frame-ancestors) to stop clickjacking.")
rule("header-nosniff", "security", "minor", "No X-Content-Type-Options header",
     "Add X-Content-Type-Options: nosniff.")
rule("header-hsts", "security", "moderate", "No HSTS header",
     "Add Strict-Transport-Security so browsers always use HTTPS.")
rule("header-referrer", "security", "minor", "No Referrer-Policy header",
     "Add Referrer-Policy: strict-origin-when-cross-origin.")
rule("server-banner", "security", "minor", "Server reveals its software version",
     "Hide version numbers in the Server / X-Powered-By headers.")

# ---------------------------------------------------------------- functionality
rule("page-error", "functionality", "critical", "Page returns an error",
     "This page answers with an HTTP error. Fix the page, or remove links to it and redirect the old URL.")
rule("broken-link", "functionality", "critical", "Broken links",
     "Fix or remove links that lead to error pages. Internal links are critical; external ones still frustrate users.")
rule("redirect-chain", "functionality", "minor", "Links that redirect several times",
     "Point links straight at the final URL instead of going through several redirects.")
rule("js-error", "functionality", "serious", "JavaScript errors",
     "Open the browser console on this page and fix the errors listed; they can stop buttons, menus and forms from working.")
rule("failed-resource", "functionality", "serious", "Files that fail to load",
     "Images, scripts, styles or fonts on this page return errors. Fix their paths or remove them.")
rule("broken-image", "functionality", "serious", "Broken images",
     "These images don't load. Check the file paths and that the files exist on the server.")
rule("form-no-validation", "functionality", "moderate", "Form accepts empty input",
     "Mark required fields with the required attribute and validate on the server too.")
rule("form-error", "functionality", "critical", "Form submission fails",
     "Submitting the form gives a server or script error. Check the form's action URL and the code that handles it.")
rule("form-no-feedback", "functionality", "minor", "Form gives no feedback",
     "After submitting, show a clear success or error message.")
rule("button-error", "functionality", "serious", "Button causes an error",
     "Clicking this button throws an error or opens an error page. Fix its click handler.")
rule("soft-404", "functionality", "moderate", "Missing pages don't return 404",
     "Unknown URLs should return HTTP 404 with a helpful page, not 200, so users and search engines know the page doesn't exist.")
rule("no-404-page", "functionality", "minor", "Plain 404 page",
     "Your 404 page has no links back into the site. Add navigation or a link to the home page.")

WEIGHT = {"critical": 25, "serious": 12, "moderate": 6, "minor": 2}


def info(rid):
    return R.get(rid) or {"id": rid, "category": "accessibility", "severity": "moderate", "title": rid, "fix": ""}
