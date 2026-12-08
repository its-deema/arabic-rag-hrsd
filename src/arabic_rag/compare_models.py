"""Routing step 1: where does the small model fall short of the strong one?

Takes two saved answer files (same 50 questions, same prompt) and asks a
JUDGE model to compare each pair. The judge sees the question, the reference
answer, and both answers, and gives one label:
  SAME     the small answer is as good (maybe shorter, nothing important missing)
  MISSING  the small answer leaves out something important (a condition, limit,
           exception, consequence, or the calculation)
  WRONG    the small answer says something incorrect
  BETTER   the small answer is better than the strong one
Refusals are handled by code: if one refused and the other answered, the
question's 'answerable' label decides who was right.

Why a judge? Our code checks (refused? bad citations?) can't see that an
answer is incomplete. Reading 50 pairs by hand is slow, so a strong model
reads them, and we spot-check its labels ourselves.

Run:  python -m arabic_rag.compare_models
      python -m arabic_rag.compare_models small.jsonl strong.jsonl
"""
import json
import re
import sys
from collections import Counter, defaultdict

from .evaluate import ROOT, load
from .generate import TOKENS, generate
from .rag import NO_ANSWER

JUDGE = "claude-opus-5-5"

JUDGE_PROMPT = """You compare two answers to a question about Saudi labor law.
Answer S comes from a small model, answer L from a large model. Both had the same sources.
The reference answer is a short human-written answer; it may leave things out.

Question: {question}
Reference: {reference}

Answer S:
{small}

Answer L:
{large}

Compare S with L (and the reference). Reply with ONE label on the first line, then one short sentence why:
SAME     - S is as good as L for the user (shorter is fine if nothing important is missing)
MISSING  - S leaves out something important that L has (a condition, limit, exception, consequence, or a calculation)
WRONG    - S says something incorrect or contradicts the reference
BETTER   - S is clearly better than L"""

LABELS = ("SAME", "MISSING", "WRONG", "BETTER")


def refused(answer):
    return answer.strip().startswith(NO_ANSWER[:25])


def judge(q, small, large):
    """Return (label, reason). Refusals are decided by code, the rest by the judge."""
    rs, rl = refused(small), refused(large)
    if rs and rl:
        return "SAME", "both refused"
    if rs != rl:
        # one refused: whoever matches the 'answerable' label was right
        small_right = (not rs) == q["answerable"]
        if small_right:
            return "BETTER", "S " + ("answered" if not rs else "refused") + " correctly, L did not"
        if not rs:
            return "WRONG", "S answered a question our data can't answer"
        return "MISSING", "S refused an answerable question"
    reply = generate(JUDGE_PROMPT.format(question=q["question"], reference=q.get("answer") or "-",
                                         small=small, large=large),
                     model=JUDGE, max_tokens=2000)
    first = reply.strip().split("\n")[0].upper()
    label = next((l for l in LABELS if l in first), "SAME")
    reason = reply.strip().split("\n", 1)[-1].strip()[:200]
    return label, reason


def features(q):
    """Simple things we can see in a question BEFORE answering it - router candidates."""
    text = q["question"]
    return {
        "style": q.get("style", "?"),  # msa or saudi dialect
        "has_number": bool(re.search(r"[0-9٠-٩]|سنة|سنين|سنوات|شهر|يوم|ساعة", text)),
        "asks_how_much": bool(re.search(r"(^|\s)كم(\s|$)|حسب", text)),
        "long": len(text.split()) > 12,
    }


def main(small_path=None, large_path=None):
    res = ROOT / "eval/results"
    small_path = small_path or res / "answers_claude-haiku-5-5.jsonl"
    large_path = large_path or res / "answers_claude-sonnet-5-5.jsonl"
    small = {r["id"]: r for r in load(small_path)}
    large = {r["id"]: r for r in load(large_path)}
    questions = load(ROOT / "eval/questions.jsonl")

    rows = []
    for q in questions:
        label, why = judge(q, small[q["id"]]["answer"], large[q["id"]]["answer"])
        rows.append({"id": q["id"], "question": q["question"], "label": label, "why": why, **features(q)})
        print(f"{q['id']} {label:8} {why[:90]}")

    counts = Counter(r["label"] for r in rows)
    print(f"\nSmall vs large on {len(rows)} questions: {dict(counts)}")

    # Which question features go with the small model being worse?
    print("\nQuestions where the small model was WORSE (MISSING or WRONG), per group:")
    for feat in ("style", "has_number", "asks_how_much", "long"):
        groups = defaultdict(list)
        for r in rows:
            groups[r[feat]].append(r["label"] in ("MISSING", "WRONG"))
        parts = [f"{k}: {sum(v)}/{len(v)}" for k, v in sorted(groups.items(), key=str)]
        print(f"  {feat:14} " + "   ".join(parts))

    print("\nWorse questions - read these yourself to check the judge:")
    for r in rows:
        if r["label"] in ("MISSING", "WRONG"):
            print(f"  {r['id']} {r['label']:8} {r['question']}\n           {r['why']}")

    out = res / "compare_small_vs_large.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\nJudge tokens: {TOKENS}\nSaved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
