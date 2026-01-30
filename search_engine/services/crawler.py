from __future__ import annotations

import json
import logging
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from django.conf import settings
from django.db import transaction

from search_engine.models import CrawlState, Publication
from search_engine.services.browser_fetch import fetch_html_with_playwright


logger = logging.getLogger(__name__)


PURE_DOMAIN = "pureportal.coventry.ac.uk"


def canonicalize_url(url: str) -> str:
    """Normalize URLs to reduce duplicates in the BFS visited set."""

    p = urlparse(url)
    p = p._replace(fragment="")
    # Keep query (pagination relies on it), but normalize empty path.
    path = p.path or "/"
    p = p._replace(path=path)
    return urlunparse(p)


def is_allowed_domain(url: str) -> bool:
    try:
        return urlparse(url).netloc == PURE_DOMAIN
    except Exception:
        return False


def is_relevant_url(url: str, org_prefix: str) -> bool:
    """Allowlist org->people->publications paths.

    PurePortal organisation pages link to many irrelevant sections (projects,
    activities, clippings). For coursework we restrict to:
    - the organisation home page
    - the organisation persons/publications listing pages (+ pagination)
    - individual person pages
    - individual publication pages
    """

    path = urlparse(url).path
    if "/en/persons/" in path:
        return True
    if "/en/publications/" in path:
        return True

    if "/en/organisations/" in path:
        # Keep the crawl within the target organisation section.
        if not canonicalize_url(url).startswith(org_prefix):
            return False
        if path.rstrip("/") == urlparse(org_prefix).path.rstrip("/"):
            return True
        if path.endswith("/persons/"):
            return True
        if path.endswith("/publications/"):
            return True
    return False


def guess_page_kind(url: str) -> str:
    path = urlparse(url).path
    if "/en/persons/" in path:
        return "person"
    if "/en/publications/" in path:
        return "publication"
    if "/en/organisations/" in path:
        return "organisation"
    return "other"


@dataclass
class CrawlResult:
    pages_fetched: int
    errors: int
    publications_upserted: int


class PoliteFetcher:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": settings.USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-GB,en;q=0.9",
                "Referer": f"https://{PURE_DOMAIN}/",
                "Connection": "keep-alive",
            }
        )
        self.last_request_at = 0.0
        self.robots = self._load_robots()

    def _load_robots(self) -> RobotFileParser:
        robots_url = f"https://{PURE_DOMAIN}/robots.txt"
        rp = RobotFileParser()
        try:
            resp = self.session.get(robots_url, timeout=15)
            resp.raise_for_status()
            rp.parse(resp.text.splitlines())
        except Exception as e:
            logger.warning("Failed to load robots.txt (%s): %s", robots_url, e)
            # If robots fails to load, default to permissive but still polite.
            rp.parse(["User-agent: *", "Disallow:"])
        return rp

    def can_fetch(self, url: str) -> bool:
        # Use '*' to honour broad rules regardless of our exact UA string.
        try:
            return self.robots.can_fetch("*", url)
        except Exception:
            return False

    def get(self, url: str) -> requests.Response:
        delay = max(0.0, settings.POLITE_DELAY_SECONDS - (time.time() - self.last_request_at))
        if delay:
            time.sleep(delay)
        self.last_request_at = time.time()

        backoff = 1.0
        last_exc: Exception | None = None
        for attempt in range(4):
            try:
                resp = self.session.get(url, timeout=20)
                if resp.status_code >= 500:
                    raise requests.HTTPError(f"{resp.status_code} server error", response=resp)
                return resp
            except Exception as e:
                last_exc = e
                time.sleep(backoff)
                backoff *= 2
        raise last_exc or RuntimeError("fetch failed")


def extract_links(base_url: str, soup: BeautifulSoup, org_prefix: str) -> set[str]:
    out: set[str] = set()
    for a in soup.select("a[href]"):
        href = a.get("href")
        if not href:
            continue
        u = urljoin(base_url, href)
        u = canonicalize_url(u)
        if is_allowed_domain(u) and is_relevant_url(u, org_prefix):
            out.add(u)
    return out


def parse_publication_page(url: str, soup: BeautifulSoup) -> dict:
    """Extract minimal required publication fields.

    PurePortal layouts vary slightly; use multiple fallbacks.
    """

    title = None
    h1 = soup.select_one("h1")
    if h1:
        title = h1.get_text(" ", strip=True)

    # Year: try meta tags first, then visible date.
    year = None
    meta_date = soup.select_one('meta[name="citation_publication_date"], meta[name="citation_date"]')
    if meta_date and meta_date.get("content"):
        txt = meta_date["content"]
        for part in txt.split("-"):
            if part.isdigit() and len(part) == 4:
                year = int(part)
                break
    if year is None:
        date_el = soup.select_one(".date")
        if date_el:
            txt = date_el.get_text(" ", strip=True)
            m = None
            import re

            m = re.search(r"\b(19\d{2}|20\d{2})\b", txt)
            if m:
                year = int(m.group(1))

    authors: list[str] = []
    author_profiles: list[str] = []

    # Common pattern: list of person links.
    for a in soup.select('a[href*="/en/persons/"]'):
        name = a.get_text(" ", strip=True)
        href = urljoin(url, a.get("href"))
        href = canonicalize_url(href)
        if name and name not in authors:
            authors.append(name)
        if is_allowed_domain(href) and href not in author_profiles:
            author_profiles.append(href)

    authors_text = ", ".join(authors)

    abstract = ""
    # PurePortal often has an abstract/description block.
    for sel in (".textblock", ".rendering", "#abstract", "div.abstract"):
        el = soup.select_one(sel)
        if el:
            abstract = el.get_text(" ", strip=True)
            if abstract:
                break

    return {
        "title": title or "(untitled)",
        "year": year,
        "authors_text": authors_text,
        "abstract": abstract,
        "publication_url": url,
        "author_profile_urls": author_profiles,
    }


def _should_enqueue(url: str, depth: int) -> bool:
    if depth > settings.CRAWL_MAX_DEPTH:
        return False
    return True


def crawl_pureportal(start_url: str | None = None) -> CrawlResult:
    start = canonicalize_url(start_url or settings.START_URL)
    org_prefix = start.rstrip("/")
    fetcher = PoliteFetcher()
    state, _ = CrawlState.objects.get_or_create(id=1)
    state.last_run_at = datetime.now(timezone.utc)
    state.pages_fetched = 0
    state.errors_count = 0
    state.last_error = ""
    state.save()

    visited: set[str] = set()
    q: deque[tuple[str, int]] = deque([(start, 0)])
    pubs_upserted = 0

    while q and state.pages_fetched < settings.CRAWL_MAX_PAGES:
        url, depth = q.popleft()
        url = canonicalize_url(url)
        if url in visited:
            continue
        visited.add(url)

        if not is_allowed_domain(url):
            continue
        if not is_relevant_url(url, org_prefix):
            continue
        if not fetcher.can_fetch(url):
            logger.info("Robots disallow: %s", url)
            continue

        kind = guess_page_kind(url)
        try:
            resp = fetcher.get(url)
            state.pages_fetched += 1
            state.save(update_fields=["pages_fetched"])
            html_text = resp.text
            if resp.status_code in (401, 403):
                is_cf = ("just a moment" in html_text.lower()) or ("cloudflare" in html_text.lower())
                if settings.CRAWLER_USE_PLAYWRIGHT and is_cf:
                    try:
                        html_text = fetch_html_with_playwright(url)
                        logger.info("Playwright bypass for: %s", url)
                    except Exception as e:
                        logger.warning("Playwright fetch failed for %s: %s", url, e)
                        continue
                else:
                    logger.warning("Forbidden (%s): %s", resp.status_code, url)
                    continue
            if resp.status_code >= 400:
                logger.warning("HTTP %s: %s", resp.status_code, url)
                continue

            soup = BeautifulSoup(html_text, "html.parser")

            if kind == "publication":
                data = parse_publication_page(url, soup)
                pub, created = Publication.objects.update_or_create(
                    publication_url=data["publication_url"],
                    defaults={
                        "title": data["title"],
                        "year": data["year"],
                        "authors_text": data["authors_text"],
                        "abstract": data.get("abstract", ""),
                        "author_profile_urls_json": json.dumps(data["author_profile_urls"]),
                    },
                )
                pubs_upserted += 1 if created else 0

            links = extract_links(url, soup, org_prefix)
            # Pagination: add next-page links even if not matched by extract_links selectors.
            for a in soup.select("a[href]"):
                txt = (a.get_text(" ", strip=True) or "").lower()
                if txt in ("next", "next page") or ("page=" in (a.get("href") or "")):
                    u = canonicalize_url(urljoin(url, a.get("href")))
                    if is_allowed_domain(u) and is_relevant_url(u, org_prefix):
                        links.add(u)

            for u in links:
                if u not in visited and _should_enqueue(u, depth + 1):
                    q.append((u, depth + 1))

        except Exception as e:
            state.errors_count += 1
            state.last_error = str(e)
            state.save(update_fields=["errors_count", "last_error"])
            logger.exception("Error fetching %s", url)

    state.last_success_at = datetime.now(timezone.utc)
    state.save(update_fields=["last_success_at"])

    return CrawlResult(
        pages_fetched=state.pages_fetched,
        errors=state.errors_count,
        publications_upserted=pubs_upserted,
    )
