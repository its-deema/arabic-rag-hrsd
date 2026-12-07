"""Turn the raw FAQ JSON pages into clean question/answer records."""
import html
import json
import re
from pathlib import Path

from .ids import IdRegistry

RAW = Path("data/raw/faq")
OUT = Path("data/processed/faq.jsonl")


def clean(markup: str) -> str:
    """HTML snippet -> plain text."""
    text = re.sub(r"<br\s*/?>|</p>", "\n", markup)  # keep line breaks
    text = re.sub(r"<[^>]+>", "", text)              # drop all other tags
    text = html.unescape(text)                       # &nbsp; -> space, &amp; -> &
    text = text.replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", text)).strip()


def faqs_in(data: dict) -> list[dict]:
    rows = data["commands"][0]["data"]["rows"]
    if not rows:
        return []
    out = []
    for row in rows[0]["rows"]:
        slots = row["content"]["content"]["slots"]
        q = slots["title"][0]["items"][0]["content"][0]["#markup"] 
        if "body" not in slots: ## to handle questions with no answer case
            print(f"  skipped (no answer): {clean(q)}")
            continue
        a = slots["body"][0]["items"][0]["content"]["#markup"]
        out.append({"question": clean(q), "answer": clean(a)})
    return out


def page_number(path: Path) -> int:
    return int(path.stem.split("_")[1])  # "page_12" -> 12


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # The question text is the stable key. (We first tried the site's "uuid", but the
    # API makes a new one on every request, so every FAQ looked new. Measure, don't assume.)
    # The first time, keep today's ids from the current faq.jsonl.
    seed = ({json.loads(l)["question"]: json.loads(l)["id"] for l in OUT.open(encoding="utf-8")}
            if OUT.exists() else {})
    registry = IdRegistry(RAW / "ids_by_question.json", "faq", 4, seed)
    seen = set()
    total = dupes = 0
    with OUT.open("w", encoding="utf-8") as f:
        for path in sorted(RAW.glob("page_*.json"), key=page_number):
            data = json.loads(path.read_text(encoding="utf-8"))
            for faq in faqs_in(data):
                if faq["question"] in seen:
                    dupes += 1
                    continue
                seen.add(faq["question"])
                total += 1
                faq["id"] = registry.get(faq["question"])
                faq["source"] = "https://www.hrsd.gov.sa/contact-us/faq"
                faq["page"] = page_number(path)
                f.write(json.dumps(faq, ensure_ascii=False) + "\n")
    registry.save()
    print(f"{total} FAQs saved to {OUT} ({dupes} duplicates skipped, {len(registry.new)} new ids)")


if __name__ == "__main__":
    main()