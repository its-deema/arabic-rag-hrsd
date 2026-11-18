"""Print records in a readable way.

python -m arabic_rag.show law056 faq0291          # by id
python -m arabic_rag.show --find "الراحة الأسبوعية"  # by word
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = ["laborlaw.jsonl", "faq.jsonl", "regulations.jsonl"]


def records():
    for name in FILES:
        for line in (ROOT / "data/processed" / name).open(encoding="utf-8"):
            yield json.loads(line)


def show(r):
    title = r.get("article") or r.get("question") or f"{r.get('title')} (page {r.get('page')})"
    print("=" * 60)
    print(r["id"], "|", title)
    print("-" * 60)
    print(r.get("text") or r.get("answer"))
    print()


args = sys.argv[1:]
if args[:1] == ["--find"]:
    word = args[1]
    hits = [r for r in records() if word in " ".join(str(v) for v in r.values())]
    for r in hits[:10]:
        show(r)
    print(len(hits), "records contain", word, "(showing up to 10)")
else:
    for r in records():
        if r["id"] in args:
            show(r)