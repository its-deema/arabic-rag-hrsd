import json
import time
from pathlib import Path

import requests

URL = "https://www.hrsd.gov.sa/api/proxy"
API_PATH = "/api/v1/stelios/view/faqs/compiled"
OUT = Path("data/raw/faq")
DELAY = 2  


def count_faqs(data: dict) -> int:
    """How many FAQs are on this page (0 means we've gone past the last page)."""
    rows = data["commands"][0]["data"]["rows"]
    if not rows:
        return 0
    return len(rows[0]["rows"])


def download(max_pages: int | None = None) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page = 0
    while True:
        if max_pages is not None and page >= max_pages:
            print(f"Stopped at the limit of {max_pages} pages")
            break

        params = {"page": page, "langcode": "ar", "path": API_PATH}
        r = requests.get(URL, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()

        n = count_faqs(data)
        if n == 0:
            print(f"Page {page} is empty: done")
            break

        file = OUT / f"page_{page}.json"
        file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        print(f"Page {page}: {n} FAQs saved to {file}")

        page += 1
        time.sleep(DELAY)


if __name__ == "__main__":
    download()  # test with 3 pages first; use download() for all of them