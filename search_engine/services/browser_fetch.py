from __future__ import annotations

from django.conf import settings


def fetch_html_with_playwright(url: str) -> str:
    """Fetch rendered HTML using Playwright.

    PurePortal list pages can be protected by Cloudflare (JS challenge). Requests may
    get HTTP 403 "Just a moment...". For coursework completeness, enable the
    Playwright fallback:

    - install: `pip install playwright`
    - install browser: `python -m playwright install chromium`
    - set env: `CRAWLER_USE_PLAYWRIGHT=1`
    """

    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        raise RuntimeError(
            "Playwright not installed. Install it and set CRAWLER_USE_PLAYWRIGHT=1"
        ) from e

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent=settings.USER_AGENT)
        page = context.new_page()
        page.goto(url, wait_until="networkidle", timeout=45000)
        html = page.content()
        context.close()
        browser.close()
        return html
