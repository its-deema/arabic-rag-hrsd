"""Step 3 for regulations: extract the text of every PDF and grade its quality.

Writes:
- data/processed/regulations.jsonl   one record per PDF page that has usable text
- data/processed/pdf_quality.csv     one row per PDF, with a verdict you can sort by
"""
import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import pymupdf  # PyMuPDF

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/regulations"
CATEGORIES = ["regulation", "evidence", "procedure", "system", "violations"]
OUT = ROOT / "data/processed"

ARABIC = re.compile(r"[\u0621-\u064A]")  # the 28 base letters plus hamza forms
PRESENTATION_FORMS = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
LATIN = re.compile(r"[A-Za-z]")
BIDI_MARKS = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # invisible direction marks
# Word pairs that always come in this order in correct Arabic. If we mostly see them
# the other way round ("التنفيذية اللائحة"), the words on each line are reversed.
ORDER_PAIRS = {("وزارة", "الموارد"), ("الموارد", "البشرية"), ("اللائحة", "التنفيذية"),
               ("المملكة", "العربية"), ("العربية", "السعودية"), ("التنمية", "الاجتماعية"),
               ("هذه", "اللائحة"), ("هذا", "النظام")}
SKIP = {"sys003"}

def fix_lam_alef(text: str) -> str:
    """Fix the لأ / لإ / لآ ligature that came out swapped: واألفكار -> والأفكار."""
    return text.replace("األ", "الأ").replace("اإل", "الإ").replace("اآل", "الآ")

def clean(text: str) -> str:
    """Fix the two problems that are cheap to fix; leave the rest to the quality report."""
    text = fix_lam_alef(text)
    text = unicodedata.normalize("NFKC", text)  # presentation forms ﻫ ﺎ -> normal letters ه ا
    text = BIDI_MARKS.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def arabic_share(text: str) -> float:
    """Share of the letters that are Arabic. Garbage text and English pages score low."""
    letters = [c for c in text if c.isalpha()]
    return len(ARABIC.findall(text)) / max(len(letters), 1)


def word_order(text: str) -> tuple[int, int]:
    """(pairs seen in the right order, pairs seen reversed)."""
    forward = backward = 0
    for line in text.splitlines():
        words = line.split()
        for a, b in zip(words, words[1:]):
            forward += (a, b) in ORDER_PAIRS
            backward += (b, a) in ORDER_PAIRS
    return forward, backward


def flip_words(text: str) -> str:
    """Reverse the word order of every line (fixes PDFs stored in visual order)."""
    return "\n".join(" ".join(reversed(line.split())) for line in text.splitlines())


def grade(raw: str, pages: int) -> dict:
    """Simple numbers about the raw text, and a verdict from them."""
    chars = [c for c in raw if not c.isspace()]
    n = len(chars) or 1
    lines = [l for l in raw.splitlines() if l.strip()]
    stats = {
        "pages": pages,
        "chars_per_page": len(chars) // max(pages, 1),
        "arabic": round(len(ARABIC.findall(raw)) / n, 2),
        "presentation_forms": round(len(PRESENTATION_FORMS.findall(raw)) / n, 2),
        "latin": round(len(LATIN.findall(raw)) / n, 2),
        # many 1-character lines = words were broken into single letters
        "one_letter_lines": round(sum(len(l.strip()) <= 2 for l in lines) / max(len(lines), 1), 2),
    }
    words = [w for w in clean(raw).split() if ARABIC.search(w)]
    stats["avg_word_len"] = round(sum(map(len, words)) / max(len(words), 1), 1)  # normal Arabic: about 5
    stats["order_ok"], stats["order_reversed"] = word_order(clean(raw))
    if stats["chars_per_page"] < 50:
        verdict = "scanned: needs OCR"
    elif stats["latin"] > 0.3 and stats["arabic"] + stats["presentation_forms"] < 0.2:
        verdict = "garbled: bad text layer, needs OCR"
    elif stats["one_letter_lines"] > 0.5 or stats["avg_word_len"] < 3.5:
        verdict = "broken words: needs OCR"
    elif stats["avg_word_len"] > 7.5:
        verdict = "glued words (no spaces): needs OCR"
    elif stats["order_reversed"] > stats["order_ok"] and stats["order_reversed"] >= 3:
        verdict = "ok after flipping word order"
    elif stats["presentation_forms"] > 0.05:
        verdict = "ok after NFKC"
    else:
        verdict = "ok"
    return {**stats, "verdict": verdict}


def main() -> None:
    regs = []
    for category in CATEGORIES:  # one combined file for all categories
        index = RAW / category / "regulations.json"
        if index.exists():
            for reg in json.loads(index.read_text(encoding="utf-8")):
                regs.append({**reg, "category": category})
    OUT.mkdir(parents=True, exist_ok=True)
    seen_hashes: dict[str, str] = {}
    report, kept_pages, dropped_pages = [], 0, 0

    with (OUT / "regulations.jsonl").open("w", encoding="utf-8") as out:
        for reg in regs:
            if reg["id"] in SKIP:
                continue
            
            for pdf in reg["pdfs"]:
                path = RAW / reg["category"] / pdf["file"]
                digest = hashlib.sha1(path.read_bytes()).hexdigest()
                if digest in seen_hashes:  # the same file attached twice
                    report.append({"file": pdf["file"], "regulation": reg["title"],
                                   "verdict": f"duplicate of {seen_hashes[digest]}"})
                    continue
                seen_hashes[digest] = pdf["file"]

                with pymupdf.open(path) as doc:
                    # No sort=True: sorting puts words left-to-right, which reverses Arabic lines.
                    raw_pages = [page.get_text("text") for page in doc]
                row = {"file": pdf["file"], "regulation": reg["title"],
                       **grade("\n".join(raw_pages), len(raw_pages))}
                report.append(row)
                if not row["verdict"].startswith("ok"):
                    continue  # don't index text we know is bad

                flip = row["verdict"] == "ok after flipping word order"
                for number, raw in enumerate(raw_pages, start=1):
                    text = flip_words(clean(raw)) if flip else clean(raw)
                    if len(text) < 30:
                        continue  # blank or near-blank page
                    if arabic_share(text) < 0.6:
                        dropped_pages += 1
                        continue  # mostly non-Arabic letters: garbage text layer or an English page
                    kept_pages += 1
                    out.write(json.dumps({
                        "id": f"{pdf['file'][4:-4]}_p{number}",  # e.g. reg012_1_p3
                        "regulation_id": reg["id"],
                        "category": reg["category"],
                        "title": reg["title"],
                        "published": reg["published"],
                        "audience": reg["audience"],
                        "page_url": reg["url"],
                        "pdf_url": pdf["url"],
                        "page": number,
                        "text": text,
                    }, ensure_ascii=False) + "\n")

    with (OUT / "pdf_quality.csv").open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["file", "verdict", "pages", "chars_per_page", "arabic", "presentation_forms",
                  "latin", "one_letter_lines", "avg_word_len", "order_ok", "order_reversed",
                  "regulation"]
        w = csv.DictWriter(f, fieldnames=fields, restval="")
        w.writeheader()
        w.writerows(report)

    verdicts: dict[str, int] = {}
    for row in report:
        key = row["verdict"].split(" of ")[0]
        verdicts[key] = verdicts.get(key, 0) + 1
    print(f"{len(report)} PDFs checked")
    for verdict, count in sorted(verdicts.items(), key=lambda kv: -kv[1]):
        print(f"  {count:3}  {verdict}")
    print(f"{dropped_pages} pages dropped because they were mostly non-Arabic letters")
    print(f"{kept_pages} pages of usable text saved to {OUT / 'regulations.jsonl'}")
    print(f"Full report: {OUT / 'pdf_quality.csv'}")


if __name__ == "__main__":
    main()
