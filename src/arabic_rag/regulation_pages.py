"""Step 2 for regulations: build an index from the listing, then download each page and its PDF."""
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import unquote, urljoin

import requests
from lxml import html as lh

BASE = "https://www.hrsd.gov.sa"
RAW = Path("data/raw/regulations")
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


def read_listing() -> list[dict]:
    """One entry per regulation, from the saved listing pages."""
    pages = sorted((RAW / "list").glob("page_*.json"), key=lambda p: int(p.stem.split("_")[1]))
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
                "id": f"reg{len(regs) + 1:03d}",
                "title": text_of(title),
                "url": unquote(urljoin(BASE, href)),
                "summary": text_of(body["items"][0]["content"]["output"]["#markup"]) if body else "",
                "published_hijri": date.get("start_hijri"),
                "published": date.get("start_gregorian"),
                "audience": [text_of(t["content"]["#markup"]) for t in tags["items"]] if tags else [],
            })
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


def main() -> None:
    regs = read_listing()
    print(f"{len(regs)} regulations in the listing")
    (RAW / "pages").mkdir(parents=True, exist_ok=True)
    (RAW / "pdf").mkdir(parents=True, exist_ok=True)

    for reg in regs:
        time.sleep(DELAY)
        r = requests.get(reg["url"], timeout=30)
        r.raise_for_status()
        reg["page_file"] = f"pages/{reg['id']}.html"
        (RAW / reg["page_file"]).write_text(r.text, encoding="utf-8")

        reg["pdfs"] = []
        for i, pdf_url in enumerate(pdf_links(r.text, r.url), start=1):
            time.sleep(DELAY)
            p = requests.get(pdf_url, timeout=120)
            p.raise_for_status()
            name = f"pdf/{reg['id']}_{i}.pdf"
            (RAW / name).write_bytes(p.content)  # bytes, not text: a PDF is a binary file
            reg["pdfs"].append({"url": unquote(pdf_url), "file": name, "kb": len(p.content) // 1024})
        print(f"{reg['id']} {len(reg['pdfs'])} pdf  {reg['title'][:60]}")

    (RAW / "regulations.json").write_text(json.dumps(regs, ensure_ascii=False, indent=2), encoding="utf-8")
    no_pdf = [r["id"] for r in regs if not r["pdfs"]]
    print(f"Done. {len(no_pdf)} regulations without a PDF: {no_pdf}")


if __name__ == "__main__":
    main()
