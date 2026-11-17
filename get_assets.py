"""
Optional: download axe-core, the accessibility engine used by Google Lighthouse.

    python get_assets.py

When vendor/axe.min.js exists, QuickCheck Pro uses axe-core's 90+ WCAG rules
instead of its own built-in accessibility checks. Without it, the built-in
checks are used and everything else works the same.
"""
import urllib.request
from pathlib import Path

URL = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
out = Path(__file__).resolve().parent / "vendor" / "axe.min.js"
out.parent.mkdir(exist_ok=True)
print("Downloading axe-core 4.10.2 ...")
urllib.request.urlretrieve(URL, out)
print(f"Saved {out} ({out.stat().st_size // 1024} KB). Restart app.py to use it.")
