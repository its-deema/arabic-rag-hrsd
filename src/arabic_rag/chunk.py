""" cut all sources into chunks, the pieces that search returns.

Reads data/processed/{laborlaw,faq,regulations}.jsonl
Writes data/processed/chunks.jsonl  (one chunk per line)

Run from the repo root:  python -m arabic_rag.chunk
"""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/processed"

MAX_WORDS = 300   # pages longer than this get split
SIZE = 250        # words per piece
OVERLAP = 50      # words shared between two neighbouring pieces
NOISE = re.compile(r"^.*Classification:.*$", re.MULTILINE)  # repeated PDF header
DECOR = re.compile(r'^\s*!".*$', re.MULTILINE)  # decorative-font titles that come out as symbols
WORD = re.compile(r"[\u0621-\u064A]+")
BULLET = re.compile(r"^[ \t]*([•▪◦●○■□➢✓o\-–])[ \t]*\n[ \t]*", re.MULTILINE)  # "•" alone on its line
ICON_NUMBER = re.compile(r"^[ \t]*0\d[ \t]*\n", re.MULTILINE)  # "01", "02": numbers drawn inside icons
TATWEEL = "\u0640"  # the stretching line in يـجوز: decoration, not a letter

# Civil-service (government employee) documents. Our users are private-sector,
# and these rules differ (e.g. 36 leave days), so they only confuse answers.
GOVERNMENT = {
    "sys011",  # نظام الخدمة المدنية
    "sys006", "reg018",  # نظام الانضباط الوظيفي ولائحته
    "reg039", "reg025",  # اللائحة التنفيذية للموارد البشرية في الخدمة المدنية + أطرها
    "reg011", "reg032",  # لائحة الوظائف الدبلوماسية
    "reg016",  # لائحة الوظائف الصحية
    "reg026", "reg033",  # لائحة الوظائف التعليمية + إطارها
    "reg031",  # لائحة المعينين على بند الأجور في الجهات الإدارية
    "reg034",  # لائحة المستخدمين
    "reg038",  # لائحة الحقوق والمزايا المالية
    "evi043",  # دليل الموظف الجديد - لائحة الموارد البشرية
    "evi045",  # التدريب والابتعاث والإيفاد
    "evi053",  # الأجهزة الحكومية والتمركز حول المستفيد
    "evi078",  # التخطيط الاستراتيجي للقوى العاملة في القطاع الحكومي
    "evi087",  # نقاط الترقية بالمفاضلة
}

# The FAQ pages also hold a civil-service section: faq0503 to faq0718 (site
# pages 43-61), questions about government employees (بند الأجور, المرتبة,
# الانتداب, لائحة الحقوق والمزايا المالية). Like GOVERNMENT above, they are the
# wrong rules for our users, and they crowd out labor-law sources: an
# end-of-service question got 3 of its 5 slots from them. Ids are stable (ids.py),
# so a range is safe; new FAQs get new numbers after the current last one.
GOVERNMENT_FAQ = range(503, 719)

# Records that still state a rule the Labor Law amendments changed. The site
# didn't update them, and a model that trusts them gives the OLD rule (q017:
# Haiku quoted faq0321's 90-day probation). Everything still true in them is
# also in a law article, so skipping them loses nothing. Add new finds here.
OUTDATED = {
    "faq0321": "probation 90 days, extendable to 180; law054 now: 180 in total",
    "faq0325": "maternity leave 10 weeks; law154 now: 12 weeks (iddah part is in law163)",
    "faq0318": "60 days' notice for both sides; law076 now: 30 from the worker, 60 from the employer",
}


def read(name):
    with open(DATA / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


class ArabicFixer:
    """Repairs the two most common PDF extraction bugs in Arabic text.

    Some PDFs store the lam-alef ligature (لا) in visual order, so it comes out
    as "ال", and lam-meem (لم) as "مل":
        االجتماعية -> الاجتماعية   (a word never starts with اال)
        املوارد    -> الموارد      (only if the fixed word is a known word)
        ال يجوز    -> لا يجوز      (a lone "ال" is never a real word)
        ال تي      -> التي         (...but sometimes it's a split word)
    For the lone "ال", we let the data decide: how often does the next word
    follow "لا", and how often does it appear glued to "ال", in all our text?
    """

    def __init__(self, texts):
        texts = [t.replace(TATWEEL, "") for t in texts]
        self.vocab = Counter(w for t in texts for w in WORD.findall(t))
        self.after_la = Counter(m.group(1) for t in texts
                                for m in re.finditer(r"(?<!\S)لا\s+([\u0621-\u064A]+)", t))
        self.counts = Counter()

    def _alef_lam(self, m):
        self.counts["اال -> الا"] += 1
        return "الا" + m.group(1)

    def _lam_meem(self, m):
        word = m.group(0)
        fixed = "الم" + word[3:]
        if self.vocab[fixed] > self.vocab[word]:
            self.counts["امل -> الم"] += 1
            return fixed
        return word

    def _lone_al(self, m):
        word = m.group(1)
        as_la, as_glued = self.after_la[word], self.vocab["ال" + word]
        verb_like = word[0] in "يتنأ"  # present-tense verbs start with ي ت ن أ
        if (as_la and verb_like) or as_la >= max(as_glued, 1) or (not as_glued and verb_like and len(word) >= 3):
            self.counts["ال x -> لا x"] += 1
            return "لا " + word
        if as_glued:
            self.counts["ال x -> الx"] += 1
            return "ال" + word
        return m.group(0)  # not sure: leave it

    def fix(self, text):
        text = DECOR.sub("", text).replace(TATWEEL, "")
        text = re.sub(r"(?<![\u0621-\u064A])اال([\u0621-\u064A]*)", self._alef_lam, text)
        text = re.sub(r"(?<![\u0621-\u064A])امل[\u0621-\u064A]*", self._lam_meem, text)
        text = re.sub(r"(?<![\u0621-\u0652])ال\s+([\u0621-\u064A]{2,})", self._lone_al, text)
        return text


def split_words(text):
    """Cut a long text into overlapping pieces of SIZE words."""
    words = text.split()
    if len(words) <= MAX_WORDS:
        return [text]
    step = SIZE - OVERLAP
    return [" ".join(words[i:i + SIZE]) for i in range(0, len(words) - OVERLAP, step)]


def law_chunks():
    for r in read("laborlaw.jsonl"):
        if r["repealed"]:
            continue  # a repealed article would give a wrong answer
        yield {"id": r["id"], "source": "law", "doc_id": r["id"],
               "title": f"نظام العمل - {r['article']}",
               "text": r["text"], "url": r["url"]}


def faq_chunks():
    for r in read("faq.jsonl"):
        if r["id"] in OUTDATED or int(r["id"][3:]) in GOVERNMENT_FAQ:
            continue
        yield {"id": r["id"], "source": "faq", "doc_id": r["id"],
               "title": r["question"],
               "text": r["question"] + "\n" + r["answer"], "url": r["source"]}


def regulation_chunks(fixer):
    for r in read("regulations.jsonl"):
        if r["id"][:6] in GOVERNMENT:
            continue
        text = fixer.fix(NOISE.sub("", r["text"]))
        text = ICON_NUMBER.sub("", BULLET.sub(r"\1 ", text)).strip()  # glue each bullet to its line
        pieces = split_words(text)
        for n, piece in enumerate(pieces, start=1):
            yield {"id": r["id"] if len(pieces) == 1 else f"{r['id']}#{n}",
                   "source": "regulation", "doc_id": r["id"],
                   "title": f"{r['title']} (صفحة {r['page']})",
                   "text": piece, "url": f"{r['pdf_url']}#page={r['page']}"}  # opens at that page


def main():
    counts = Counter()
    # Word counts from ALL our text (the clean HTML law + FAQ, and the PDFs).
    fixer = ArabicFixer([r["text"] for r in read("laborlaw.jsonl")]
                        + [r["question"] + " " + r["answer"] for r in read("faq.jsonl")]
                        + [r["text"] for r in read("regulations.jsonl")])
    with open(DATA / "chunks.jsonl", "w", encoding="utf-8") as out:
        for make in (law_chunks, faq_chunks, lambda: regulation_chunks(fixer)):
            for chunk in make():
                out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
                counts[chunk["source"]] += 1
    for source, n in counts.items():
        print(f"{source:11} {n:5} chunks")
    print(f"total       {sum(counts.values()):5} -> {DATA / 'chunks.jsonl'}")
    print("\nPDF Arabic repairs:")
    for kind, n in fixer.counts.items():
        print(f"  {kind:14} {n:6}")
    print("If chunk text changed, embed again: python -m arabic_rag.embed --changed")


if __name__ == "__main__":
    main()