"""Refresh everything from the HRSD site, safely, in one command.

  1. snapshot   copy today's processed data, so we can compare (and go back)
  2. download   fresh FAQ pages, Labor Law pages, regulation listings + pages,
                and only the PDFs that are new or whose link changed
  3. rebuild    parse -> chunk -> embed ONLY new/changed chunks
  4. report     what was added, changed, removed (data/updates/<date>.md)
  5. check      run the search evaluation and warn if the score dropped

Run from the repo root:
  python -m arabic_rag.update               # the full refresh
  python -m arabic_rag.update --offline     # skip downloading: rebuild + report only
"""
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/processed"
UPDATES = ROOT / "data/updates"
SNAPSHOTS = ROOT / "data/snapshots"
TRACKED = ["laborlaw.jsonl", "faq.jsonl", "regulations.jsonl"]
KEEP = ["chunks.jsonl", "embeddings.npy", "embeddings_ids.json", "embeddings_hashes.json"]


def fingerprint(record):
    text = record.get("text") or (record.get("question", "") + "\n" + record.get("answer", ""))
    return hashlib.md5(text.encode()).hexdigest()


def read(path):
    if not path.exists():
        return {}
    return {r["id"]: r for r in map(json.loads, path.open(encoding="utf-8"))}


def snapshot(stamp):
    folder = SNAPSHOTS / stamp
    folder.mkdir(parents=True, exist_ok=True)
    for name in TRACKED + KEEP:
        if (DATA / name).exists():
            shutil.copy2(DATA / name, folder / name)
    print(f"1. Snapshot saved to {folder.relative_to(ROOT)}")
    for extra in sorted(SNAPSHOTS.iterdir())[:-5]:  # keep the 5 newest (each is ~40 MB)
        shutil.rmtree(extra)
    return folder


def clear_pages(folder):
    """Old listing pages must go: if the site now has fewer pages, a stale
    page_63.json would bring back records that were removed."""
    for page in folder.glob("page_*.json"):
        page.unlink()


def download():
    from . import faq, laborlaw, regulation_pages, regulations
    print("2. Downloading (this takes a while: the scripts wait between requests)")
    clear_pages(ROOT / "data/raw/faq")
    faq.download()
    laborlaw.main()
    for category in regulations.CATEGORIES:
        clear_pages(regulations.RAW / category / "list")
        regulations.download(category)
        regulation_pages.download_category(category, refresh=True)


def rebuild():
    from . import chunk, embed, faq_parse, laborlaw_parse, regulations_parse
    print("3. Rebuilding: parse -> chunk -> embed (changed chunks only)")
    faq_parse.main()
    laborlaw_parse.main()
    regulations_parse.main()
    chunk.main()
    return embed.build(incremental=True)


def report(old_folder, stamp, embedded):
    lines = [f"# Data update {stamp}", ""]
    total_changes = 0
    for name in TRACKED:
        before, after = read(old_folder / name), read(DATA / name)
        added = sorted(set(after) - set(before))
        removed = sorted(set(before) - set(after))
        changed = sorted(i for i in set(before) & set(after)
                         if fingerprint(before[i]) != fingerprint(after[i]))
        total_changes += len(added) + len(removed) + len(changed)
        lines.append(f"## {name}: {len(after)} records")
        for label, ids in (("Added", added), ("Changed", changed), ("Removed", removed)):
            if ids:
                lines.append(f"- {label} ({len(ids)}): " + ", ".join(ids[:40]) + (" ..." if len(ids) > 40 else ""))
        if not (added or removed or changed):
            lines.append("- no changes")
        lines.append("")
    lines.append(f"Chunks embedded this run: {embedded}")
    return lines, total_changes


def check(lines):
    from .evaluate import main as evaluate
    print("5. Checking search quality")
    recall, mrr = evaluate("dense")
    last_file = UPDATES / "last_score.json"
    last = json.loads(last_file.read_text()) if last_file.exists() else None
    lines.append(f"Search: Recall@5 {recall:.0%}, MRR {mrr:.2f}"
                 + (f" (last time {last['recall']:.0%}, {last['mrr']:.2f})" if last else ""))
    if last and recall < last["recall"]:
        lines.append("WARNING: search got worse. Check the changes above; the snapshot has the old data.")
        return  # keep the good score as the baseline, so the next run still compares with it
    last_file.write_text(json.dumps({"recall": recall, "mrr": mrr}))


def main():
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    UPDATES.mkdir(parents=True, exist_ok=True)
    old = snapshot(stamp)
    if "--offline" not in sys.argv:
        download()
    embedded = rebuild()
    lines, changes = report(old, stamp, embedded)
    check(lines)
    out = UPDATES / f"{stamp}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\n4. Report saved to {out.relative_to(ROOT)} ({changes} record changes)")


if __name__ == "__main__":
    main()
