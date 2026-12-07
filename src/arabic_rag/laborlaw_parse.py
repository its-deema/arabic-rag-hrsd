"""Turn the 16 saved Labor Law chapter pages into one record per article."""
import json
from pathlib import Path
from .ids import IdRegistry

from lxml import html as lh

RAW = Path("data/raw/laborlaw")
OUT = Path("data/processed/laborlaw.jsonl")
BODY = "//div[contains(@class, 'field--name-seeds-body')]"  # the box holding the law text


def clean(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def is_repealed(text: str) -> bool:
    return "ملغاة" in text.replace("ـ", "")  # remove tatweel first: "ملغـــــاة" -> "ملغاة"


def articles_in(page_html: str) -> list[dict]:
    """Walk the law text top to bottom, starting a new article at each 'المادة' heading."""
    body = lh.fromstring(page_html).xpath(BODY)[0]
    articles, section, current = [], None, None
    for el in body.iter("h1", "h2", "h3", "h4", "h5", "p", "li"):
        if el.xpath("ancestor::p | ancestor::li"):
            continue
        text = clean(el.text_content())
        if not text:
            continue
        if el.tag.startswith("h") and text.startswith("الفصل"):
            section = text                       # e.g. الفصل الأول
        elif el.tag.startswith("h") and text.startswith("المادة"):
            current = {"article": text.rstrip(" :"), "section": section, "lines": []}
            articles.append(current)
        elif current is not None:
            current["lines"].append(text)        # paragraph belongs to the current article
    return articles


def main() -> None:
    chapters = json.loads((RAW / "chapters.json").read_text(encoding="utf-8"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # The article heading ("المادة السابعة والسبعون") is the stable key; first time, keep today's ids.
    seed = ({json.loads(l)["article"]: json.loads(l)["id"] for l in OUT.open(encoding="utf-8")}
            if OUT.exists() else {})
    registry = IdRegistry(RAW / "ids.json", "law", 3, seed)
    total = repealed = 0
    with OUT.open("w", encoding="utf-8") as f:
        for ch in chapters:
            arts = articles_in((RAW / ch["file"]).read_text(encoding="utf-8"))
            for a in arts:
                total += 1
                text = "\n".join(a["lines"])
                repealed += is_repealed(text)
                f.write(json.dumps({
                    "id": registry.get(a["article"]),
                    "law": "نظام العمل",
                    "chapter": ch["label"],
                    "chapter_title": ch["title"],
                    "section": a["section"],
                    "article": a["article"],
                    "repealed": is_repealed(text),
                    "text": text,
                    "url": ch["url"],
                }, ensure_ascii=False) + "\n")
            print(f"{ch['label']}: {len(arts)} articles")
    registry.save()
    print(f"{total} articles saved to {OUT} ({repealed} repealed, {len(registry.new)} new ids)")


if __name__ == "__main__":
    main()