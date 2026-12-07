"""Score a search method on eval/questions.jsonl.

Recall@k: share of answerable questions with a right source in the top k.
MRR: 1/rank of the first right source (1st=1, 2nd=0.5 ...), averaged.

Run from the repo root:  python -m arabic_rag.evaluate
"""
import json
from pathlib import Path
import sys
from .bm25 import BM25

ROOT = Path(__file__).resolve().parents[2]
K = 5


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def main(method=None):
    """Prints the scores and returns (recall, mrr), so update.py can use them."""
    chunks = load(ROOT / "data/processed/chunks.jsonl")
    questions = [q for q in load(ROOT / "eval/questions.jsonl") if q["answerable"]]

    method = method or (sys.argv[1] if len(sys.argv) > 1 else "bm25")
    print(f"Method: {method}, {len(chunks)} chunks")
    texts = [c["title"] + "\n" + c["text"] for c in chunks]
    ids = [c["id"] for c in chunks]
    if method == "dense":
        from .embed import Dense
        index = Dense(ids)
    elif method == "hybrid":
        from .embed import Dense
        from .hybrid import Hybrid
        index = Hybrid(BM25().fit(texts), Dense(ids))
    else:
        index = BM25().fit(texts)

    hits, rr, misses = 0, 0.0, []
    for q in questions:
        found = []
        for i in index.search(q["question"], k=50):
            d = chunks[i]["doc_id"]
            if d not in found:
                found.append(d)
            if len(found) == K:
                break
        rank = next((n for n, d in enumerate(found, start=1) if d in q["sources"]), None)
        if rank:
            hits += 1
            rr += 1 / rank
        else:
            misses.append((q, found))

    n = len(questions)
    print(f"\nRecall@{K}: {hits}/{n} = {hits / n:.0%}")
    print(f"MRR:       {rr / n:.2f}")
    print(f"\nMissed {len(misses)} questions:")
    for q, found in misses:
        print(f"  {q['id']} [{q['style']}] {q['question'][:60]}")
        print(f"       wanted {q['sources']}  got {found}")
    return hits / n, rr / n


if __name__ == "__main__":
    main()