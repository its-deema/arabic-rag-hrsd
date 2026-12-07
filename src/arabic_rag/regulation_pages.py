"""Step 2 for regulations: build an index from the listing, then download each page and its PDF.

Run all categories:      python -m arabic_rag.regulation_pages
Run just one category:   python -m arabic_rag.regulation_pages evidence
"""
import html
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urljoin

import requests
from lxml import html as lh

from .ids import IdRegistry
from .regulations import CATEGORIES, RAW

BASE = "https://www.hrsd.gov.sa"
DELAY = 2


def text_of(markup: str) -> str:
    """HTML snippet -> plain text."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).replace("\xa0", " ").split())


def field(slots: dict, name: str) -> dict | None:
    """First real field in a slot. Some slots start with an empty [] before the real field."""
    for item in slots.get(name) or []:
        if isinstance(item, dict):
            return item
    return None


def read_listing(raw: Path, prefix: str) -> list[dict]:
    """One entry per regulation, from the saved listing pages."""
    pages = sorted((raw / "list").glob("page_*.json"), key=lambda p: int(p.stem.split("_")[1]))
    # The URL is the stable key. The first time, keep the ids already in regulations.json.
    old = raw / "regulations.json"
    seed = {r["url"]: r["id"] for r in json.loads(old.read_text(encoding="utf-8"))} if old.exists() else {}
    registry = IdRegistry(raw / "ids.json", prefix, 3, seed)
    regs = []
    for path in pages:
        data = json.loads(path.read_text(encoding="utf-8"))
        for row in data["commands"][0]["data"]["rows"][0]["rows"]:
            slots = row["content"]["content"]["slots"]
            title = field(slots, "title")["items"][0]["content"][0]["#markup"]
            href = re.search(r'href="([^"]+)"', title).group(1)
            date = field(slots, "date")
            date = date["items"][0]["content"] if date else {}
            body = field(slots, "body")
            tags = field(slots, "tags")
            regs.append({
                "id": registry.get(unquote(urljoin(BASE, href))),
                "title": text_of(title),
                "url": unquote(urljoin(BASE, href)),
                "summary": text_of(body["items"][0]["content"]["output"]["#markup"]) if body else "",
                "published_hijri": date.get("start_hijri"),
                "published": date.get("start_gregorian"),
                "audience": [text_of(t["content"]["#markup"]) for t in tags["items"]] if tags else [],
            })
    registry.save()
    if registry.new:
        print(f"  {len(registry.new)} new items got ids: {[registry.ids[k] for k in registry.new]}")
    return regs


def pdf_links(page_html: str, page_url: str) -> list[str]:
    """Every link on the page that points to a PDF file."""
    tree = lh.fromstring(page_html)
    links = []
    for href in tree.xpath("//a/@href"):
        url = urljoin(page_url, href)
        if url.lower().split("?")[0].endswith(".pdf") and url not in links:
            links.append(url)
    return links


def is_complete_pdf(path: Path) -> bool:
    """True if the file exists and ends with the %%EOF marker every finished PDF has."""
    if not path.exists():
        return False
    with path.open("rb") as f:
        f.seek(max(path.stat().st_size - 1024, 0))
        return b"%%EOF" in f.read()


def download_pdf(url: str, path: Path, tries: int = 3) -> bool:
    """Download a PDF, retrying slow or broken downloads. Returns False if every try failed."""
    for attempt in range(1, tries + 1):
        time.sleep(DELAY * attempt)  # wait a bit longer after each failure
        try:
            p = requests.get(url, timeout=(15, 180))  # 15 s to connect, 180 s between chunks
            p.raise_for_status()
            path.write_bytes(p.content)  # bytes, not text: a PDF is a binary file
            return True
        except requests.RequestException as e:
            print(f"    try {attempt}/{tries} failed for {unquote(url)[-60:]}: {type(e).__name__}")
    return False


def download_category(category: str, refresh: bool = False) -> None:
    """refresh=True (used by update.py): re-read every page, and re-download a PDF
    when its link changed (the site publishes a new version under a new link)."""
    raw = RAW / category
    index = raw / "regulations.json"
    old_pdf_urls = {}
    if refresh and index.exists():
        old_pdf_urls = {p["file"]: p["url"] for r in json.loads(index.read_text(encoding="utf-8"))
                        for p in r.get("pdfs", [])}
    elif index.exists():
        done = json.loads(index.read_text(encoding="utf-8"))
        if not any(r.get("failed_pdfs") for r in done):
            print(f"[{category}] already downloaded, skipping (delete regulations.json to redo it)")
            return
        print(f"[{category}] retrying the PDFs that failed last time")
    regs = read_listing(raw, CATEGORIES[category])
    print(f"[{category}] {len(regs)} items in the listing")
    (raw / "pages").mkdir(parents=True, exist_ok=True)
    (raw / "pdf").mkdir(parents=True, exist_ok=True)

    for reg in regs:
        reg["page_file"] = f"pages/{reg['id']}.html"
        page_path = raw / reg["page_file"]
        if page_path.exists() and not refresh:  # saved by an earlier run that was interrupted: reuse it
            page_html = page_path.read_text(encoding="utf-8")
        else:
            time.sleep(DELAY)
            r = requests.get(reg["url"], timeout=30)
            r.raise_for_status()
            page_html = r.text
            page_path.write_text(page_html, encoding="utf-8")

        reg["pdfs"] = []
        for i, pdf_url in enumerate(pdf_links(page_html, reg["url"]), start=1):
            name = f"pdf/{reg['id']}_{i}.pdf"
            pdf_path = raw / name
            changed = name in old_pdf_urls and old_pdf_urls[name] != unquote(pdf_url)
            if (changed or not is_complete_pdf(pdf_path)) and not download_pdf(pdf_url, pdf_path):
                reg.setdefault("failed_pdfs", []).append(unquote(pdf_url))
                continue  # give up on this one file, keep going with the rest
            reg["pdfs"].append({"url": unquote(pdf_url), "file": name, "kb": pdf_path.stat().st_size // 1024})
        print(f"{reg['id']} {len(reg['pdfs'])} pdf  {reg['title'][:60]}")

    (raw / "regulations.json").write_text(json.dumps(regs, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [(r["id"], u) for r in regs for u in r.get("failed_pdfs", [])]
    if failed:
        print(f"[{category}] {len(failed)} PDFs could not be downloaded (re-run later to retry): {failed}")
    no_pdf = [r["id"] for r in regs if not r["pdfs"]]
    print(f"Done. {len(no_pdf)} regulations without a PDF: {no_pdf}")


if __name__ == "__main__":
    for category in sys.argv[1:] or list(CATEGORIES):
        download_category(category)
