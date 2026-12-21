# Validex in a container: used by Render (free web service), and works on any Docker host.
#   docker build -t validex .
#   docker run -p 7860:7860 -e ADMIN_PASSWORD=choose-a-strong-one validex
# Debian 12 (bookworm): a release Playwright's --with-deps installer supports
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HOST=0.0.0.0 \
    PORT=7860 \
    VALIDEX_BEHIND_PROXY=1 \
    VALIDEX_EMBEDDED=1 \
    VALIDEX_NO_WEB_SETUP=1 \
    VALIDEX_MAX_WORKERS=1

WORKDIR /app
COPY requirements.txt .
# Chromium and the system libraries it needs, installed where every user can run it.
# libatomic1 first: Playwright's own Node.js helper needs it before it can install anything.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libatomic1 \
 && pip install --no-cache-dir -r requirements.txt \
 && python -m playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*

COPY . .
# Optional accessibility engine; the built-in checks are used if the download fails
RUN python get_assets.py || echo "axe-core not downloaded: built-in accessibility checks will be used"

# Run as a normal user, not root; data/ must be writable by it
RUN useradd -m -u 1000 user && mkdir -p data && chown -R user /app
USER user

EXPOSE 7860
CMD ["python", "app.py"]
