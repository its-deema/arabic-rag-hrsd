"""Download the 16 Labor Law chapter pages and save them with an index."""
import json
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from lxml import html as lh

BASE = "https://www.hrsd.gov.sa"
INDEX_URL = BASE + "/knowledge-centre/نظام-العمل"
OUT = Path("data/raw/laborlaw")
DELAY = 2
# A div whose class list contains the word "card" (not "card-content")
CARD = "//div[contains(concat(' ', @class, ' '), ' card ')]"


def find_chapters(index_html: str) -> list[dict]:
    """Read the chapter links from the Labor Law index page."""
    tree = lh.fromstring(index_html)
    chapters = []
    for card in tree.xpath(CARD):
        label = " ".join(card.xpath("string(.//h2)").split()).rstrip(":")
        links = card.xpath(".//h4/a")
        if not label.startswith("الباب") or not links:
            continue  # some other box on the page
        chapters.append({
            "number": len(chapters) + 1,
            "label": label,                                  # الباب الأول
            "title": " ".join(links[0].text_content().split()),  # التعريفات / الأحكام العامة
            "link": urljoin(BASE, links[0].get("href")),     # https://www.hrsd.gov.sa/node/5575978
        })
    return chapters


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    r = requests.get(INDEX_URL, timeout=30)
    r.raise_for_status()
    (OUT / "index.html").write_text(r.text, encoding="utf-8")

    chapters = find_chapters(r.text)
    print(f"Found {len(chapters)} chapters")

    for ch in chapters:
        time.sleep(DELAY)
        r = requests.get(ch["link"], timeout=30)
        r.raise_for_status()
        ch["url"] = r.url  # the real address after the /node/ redirect
        ch["file"] = f"chapter_{ch['number']:02d}.html"
        (OUT / ch["file"]).write_text(r.text, encoding="utf-8")
        print(f"{ch['label']}: {ch['title']}  ({len(r.text):,} chars)")

    (OUT / "chapters.json").write_text(json.dumps(chapters, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()