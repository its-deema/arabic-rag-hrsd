"""Guardrail 3: every number in an answer must appear in the sources it cites.

A wrong number with a real citation is the most dangerous mistake a legal
assistant can make ("15 days" instead of "30 days"), and it looks perfectly
trustworthy. Checking it needs no LLM: pull the numbers out of the answer and
out of the cited sources, and compare.

The hard part is Arabic: the same number can be written "12", "١٢",
"اثنا عشر", "اثني عشر" or "(12)". So we turn number WORDS into integers too.

Run alone:  python -m arabic_rag.numbers   (checks the saved Sonnet answers, free)
"""
import json
import re

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
DIACRITICS = re.compile(r"[ً-ْـ]")

UNITS = {"واحد": 1, "واحده": 1, "اثنان": 2, "اثنين": 2, "اثنا": 2, "اثني": 2, "اثنتان": 2,
         "اثنتين": 2, "اثنتا": 2, "اثنتي": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4,
         "خمس": 5, "خمسه": 5, "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثماني": 8,
         "ثمانيه": 8, "تسع": 9, "تسعه": 9}
TEN = {"عشر", "عشره"}
TENS = {"عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "اربعون": 40, "اربعين": 40,
        "خمسون": 50, "خمسين": 50, "ستون": 60, "ستين": 60, "سبعون": 70, "سبعين": 70,
        "ثمانون": 80, "ثمانين": 80, "تسعون": 90, "تسعين": 90}
HUNDREDS = {"مائه": 100, "مئه": 100, "مائتان": 200, "مائتين": 200, "مئتان": 200, "مئتين": 200}
# Duals mean 2: "شهرين" = two months, "أسبوعين" = two weeks.
DUALS = {"يومين", "يومان", "شهرين", "شهران", "اسبوعين", "اسبوعان", "سنتين", "سنتان",
         "ساعتين", "ساعتان", "عامين", "عامان"}


def _clean(word):
    word = DIACRITICS.sub("", word)
    word = re.sub("[أإآ]", "ا", word).replace("ة", "ه").replace("ى", "ي")
    for prefix in ("وال", "بال", "لل", "ال", "و"):  # "والعشرين" -> "عشرين"
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            return word[len(prefix):]
    return word


def _word_value(word):
    if word in UNITS:
        return UNITS[word]
    if word in TEN:
        return 10
    if word in TENS:
        return TENS[word]
    if word in HUNDREDS:
        return HUNDREDS[word]
    if word.endswith("مائه") and word[:-4] in UNITS:  # ثلاثمائة
        return UNITS[word[:-4]] * 100
    return None


def numbers_in(text):
    """All numbers in a text, written as digits or as Arabic words: a set of ints."""
    text = text.translate(ARABIC_DIGITS)
    found = {int(n) for n in re.findall(r"\d+", text)}
    words = [_clean(w) for w in re.findall(r"[؀-ۿ]+", text)]
    total = None
    for i, w in enumerate(words):
        value = _word_value(w)
        if w in DUALS:
            found.add(2)
        if value is None:
            if total is not None:
                found.add(total)
            total = None
            continue
        if value == 10 and total is not None and total < 10:
            total += 10  # "خمسة عشر" = 15, "اثنا عشر" = 12
        elif total is None:
            total = value
        else:
            total += value  # "خمسة وعشرون" = 25, "مائة وثمانين" = 180
    if total is not None:
        found.add(total)
    return found


def check_numbers(answer, sources):
    """Numbers in the answer that none of the cited sources contain.

    sources: the chunks given to the model. Only cited ones count, and each
    sentence is checked against the sources IT cites (or all cited, if none).
    """
    by_id = {}
    for c in sources:
        by_id.setdefault(c["doc_id"], set()).update(numbers_in(c["title"] + " " + c["text"]))
    all_cited = set()
    for cid in re.findall(r"\[([A-Za-z0-9_#]+)\]", answer):
        all_cited |= by_id.get(cid, set())

    answer = re.sub(r"(?m)^\s*\d+\s*[.)-]\s", "", answer)  # list numbering "1. " isn't a fact
    unverified = set()
    for sentence in re.split(r"(?<=[.؟!\n])", answer):
        cited = re.findall(r"\[([A-Za-z0-9_#]+)\]", sentence)
        plain = re.sub(r"\[[A-Za-z0-9_#]+\]", "", sentence)  # ids like law111 aren't numbers
        allowed = set().union(*(by_id.get(c, set()) for c in cited)) if cited else all_cited
        unverified |= numbers_in(plain) - allowed
    return sorted(unverified)


if __name__ == "__main__":
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    chunks = {}
    for line in open(root / "data/processed/chunks.jsonl", encoding="utf-8"):
        c = json.loads(line)
        chunks.setdefault(c["doc_id"], []).append(c)
    flagged = 0
    for line in open(root / "eval/results/answers_claude-sonnet-5-5.jsonl", encoding="utf-8"):
        r = json.loads(line)
        given = [c for d in r["retrieved"] for c in chunks.get(d, [])]
        bad = check_numbers(r["answer"], given)
        if bad:
            flagged += 1
            print(f"{r['id']} unverified numbers {bad}\n   {r['answer'][:300]}\n")
    print(f"{flagged} answers with numbers not found in their cited sources")
