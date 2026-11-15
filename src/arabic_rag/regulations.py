"""Step 1 for regulations: download the listing pages of each category from the site's API.

Run all categories:      python -m arabic_rag.regulations
Run just one category:   python -m arabic_rag.regulations evidence
"""
import json
import sys
import time
from pathlib import Path

import requests

URL = "https://www.hrsd.gov.sa/api/proxy"
API_BASE = "/api/v1/stelios/view/regulations_and_procedures/compiled_"
ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/regulations"
DELAY = 2

# Category (the end of its page URL and API path) -> short prefix for record ids
CATEGORIES = {
    "regulation": "reg",   # اللوائح
    "evidence": "evi",     # الأدلة
    "procedure": "pro",    # الإجراءات
    "system": "sys",       # الأنظمة
    "violations": "vio",   # المخالفات
}


def count_items(data: dict) -> int:
    """How many items are on this listing page (0 means we've gone past the last page)."""
    rows = data["commands"][0]["data"]["rows"]
    if not rows:
        return 0
    return len(rows[0]["rows"])


def download(category: str, max_pages: int | None = None) -> None:
    out = RAW / category / "list"
    out.mkdir(parents=True, exist_ok=True)
    page = 0
    seen = None  # the first page's content, to catch a site that ignores ?page=
    while True:
        if max_pages is not None and page >= max_pages:
            print(f"Stopped at the limit of {max_pages} pages")
            break

        params = {"page": page, "langcode": "ar", "path": API_BASE + category}
        r = requests.get(URL, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()

        n = count_items(data)
        if n == 0:
            print(f"[{category}] page {page} is empty: done")
            break

        rows = json.dumps(data["commands"][0]["data"]["rows"], ensure_ascii=False)
        if page > 0 and rows == seen:
            print(f"[{category}] page {page} is the same as page 0: stopping.")
            break
        if page == 0:
            seen = rows

        file = out / f"page_{page}.json"
        file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        print(f"[{category}] page {page}: {n} items saved")

        page += 1
        time.sleep(DELAY)


if __name__ == "__main__":
    chosen = sys.argv[1:] or list(CATEGORIES)
    for category in chosen:
        download(category)
