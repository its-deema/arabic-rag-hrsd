"""Fetch HRSD (hrsd.gov.sa) pages politely and pull out the main text.

A website is harder than a PDF in one specific way: every page repeats the
same menu, footer and sidebar. If that boilerplate goes into the index,
every search hits it. trafilatura keeps only the page's main content.
"""
from dataclasses import dataclass, asdict
from datetime import date
import time
from urllib import robotparser
from urllib.parse import unquote, urlparse

import requests

USER_AGENT = "arabic-rag-learning-project (educational, low rate)"
DELAY_SECONDS = 2.0  # be gentle: one request every 2 s


@dataclass
class WebPage:
    url: str
    title: str
    section: str  # first path segment, e.g. "knowledge-centre", "contact-us"
    date: str | None  # date the page states, if any
    crawled: str  # when we fetched it (pages change!)
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


def allowed(url: str) -> bool:
    """Check robots.txt before fetching."""
    parts = urlparse(url)
    rp = robotparser.RobotFileParser(f"{parts.scheme}://{parts.netloc}/robots.txt")
    try:
        rp.read()
    except OSError:
        return True  # no robots.txt reachable -> no stated rule
    return rp.can_fetch(USER_AGENT, url)


def fetch(url: str) -> str:
    time.sleep(DELAY_SECONDS)
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    r.raise_for_status()
    r.encoding = r.apparent_encoding or "utf-8"
    return r.text


def section_of(url: str) -> str:
    # HRSD URLs often contain Arabic (percent-encoded), e.g. /knowledge-centre/نظام-العمل
    path = unquote(urlparse(url).path)
    segs = [s for s in path.split("/") if s and s not in ("ar", "en")]
    return segs[0] if segs else "home"


def extract_page(html: str, url: str) -> WebPage:
    import trafilatura

    text = trafilatura.extract(html, url=url, include_tables=True, favor_precision=True) or ""
    meta = trafilatura.extract_metadata(html, default_url=url)
    return WebPage(
        url=url,
        title=(meta.title if meta and meta.title else ""),
        section=section_of(url),
        date=(meta.date if meta else None),
        crawled=date.today().isoformat(),
        text=text,
    )
