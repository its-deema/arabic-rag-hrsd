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


def read(name):
    with open(DATA / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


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
        yield {"id": r["id"], "source": "faq", "doc_id": r["id"],
               "title": r["question"],
               "text": r["question"] + "\n" + r["answer"], "url": r["source"]}


def regulation_chunks():
    for r in read("regulations.jsonl"):
        if r["id"][:6] in GOVERNMENT:
            continue
        text = NOISE.sub("", r["text"]).strip()
        pieces = split_words(text)
        for n, piece in enumerate(pieces, start=1):
            yield {"id": r["id"] if len(pieces) == 1 else f"{r['id']}#{n}",
                   "source": "regulation", "doc_id": r["id"],
                   "title": f"{r['title']} (صفحة {r['page']})",
                   "text": piece, "url": r["pdf_url"]}


def main():
    counts = Counter()
    with open(DATA / "chunks.jsonl", "w", encoding="utf-8") as out:
        for make in (law_chunks, faq_chunks, regulation_chunks):
            for chunk in make():
                out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
                counts[chunk["source"]] += 1
    for source, n in counts.items():
        print(f"{source:11} {n:5} chunks")
    print(f"total       {sum(counts.values()):5} -> {DATA / 'chunks.jsonl'}")


if __name__ == "__main__":
    main()