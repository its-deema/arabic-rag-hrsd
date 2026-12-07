"""Stable ids: a record keeps the same id forever, even when the site changes.

Before, an id was just a position ("the 13th guide in the listing"). The
listing is newest-first, so one new guide would shift every id by one and
silently break the test labels. Now each record has a KEY that doesn't move
(its URL, the FAQ's uuid, the article's heading), and a small JSON file
remembers key -> id. Known keys keep their id; new keys get the next number.
"""
import json
import re
from pathlib import Path


class IdRegistry:
    def __init__(self, path: Path, prefix: str, width: int, seed: dict | None = None):
        """seed: {key: id} used only the first time, to keep today's ids."""
        self.path, self.prefix, self.width = path, prefix, width
        if path.exists():
            self.ids = json.loads(path.read_text(encoding="utf-8"))
        else:
            self.ids = dict(seed or {})
        self.new = []  # keys that got a brand-new id in this run

    def get(self, key: str) -> str:
        if key not in self.ids:
            numbers = [int(m.group(1)) for v in self.ids.values()
                       if (m := re.fullmatch(re.escape(self.prefix) + r"(\d+)", v))]
            self.ids[key] = f"{self.prefix}{max(numbers, default=0) + 1:0{self.width}d}"
            self.new.append(key)
        return self.ids[key]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.ids, ensure_ascii=False, indent=1), encoding="utf-8")
