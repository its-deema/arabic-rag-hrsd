"""Pick the MIN_SCORE for guardrail 2 from data, not by guessing.

For every test question we look at the similarity of the BEST chunk.
Answerable questions should score high, unanswerable ones lower. A threshold
between them stops hopeless questions before the LLM. But the two groups
overlap, so every threshold trades:
  caught = unanswerable questions stopped early   (good: saves an LLM call)
  lost   = answerable questions stopped early     (bad: a real answer refused)
No LLM calls here, so it's free.

Run:  python -m arabic_rag.evaluate_threshold
"""
from .evaluate import ROOT, load
from .rag import RAG


def main():
    questions = load(ROOT / "eval/questions.jsonl")
    rag = RAG()
    rows = []
    for q in questions:
        found = rag.retrieve(q["question"])
        hit = any(c["doc_id"] in q["sources"] for c in found)
        rows.append((found[0]["score"], q["answerable"], hit, q["id"], q["question"]))

    print("Best-chunk similarity per question, lowest first:")
    print("  score  type          id    question")
    for score, ans, hit, qid, text in sorted(rows):
        kind = ("answerable" + ("" if hit else "*")) if ans else "UNANSWERABLE"
        print(f"  {score:.3f}  {kind:13} {qid}  {text[:55]}")
    print("  (* = answerable but the right source wasn't in the top 5 anyway)")

    n_no = sum(not a for _, a, _, _, _ in rows)
    print("\nthreshold  caught (unanswerable stopped)  lost (answerable stopped)")
    for t in [x / 100 for x in range(40, 71, 2)]:
        caught = sum(1 for s, a, _, _, _ in rows if not a and s < t)
        lost = sum(1 for s, a, h, _, _ in rows if a and h and s < t)
        print(f"  {t:.2f}     {caught}/{n_no}                           {lost}")


if __name__ == "__main__":
    main()
