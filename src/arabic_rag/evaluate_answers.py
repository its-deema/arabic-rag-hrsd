"""score the ANSWERS (evaluate.py scores only the search).

Runs all 50 questions through RAG and counts what code can check by itself:
  - answerable questions: did it answer, or wrongly say "I don't know"?
  - unanswerable questions: did it correctly say "I don't know"?
  - citations: did it cite a labelled right source? any bad (not given) ids?
Whether the answer TEXT is correct, code can't tell. So every answer is saved
next to the reference answer in eval/results/, for you to read.

Run:  python -m arabic_rag.evaluate_answers                               (routing picks the model)
      LLM_MODEL=claude-sonnet-5-5 python -m arabic_rag.evaluate_answers   (one model for all)
"""
import json
import os
from collections import Counter

from .evaluate import ROOT, load
from .generate import TOKENS
from .rag import RAG


def main():
    questions = load(ROOT / "eval/questions.jsonl")
    rag = RAG()
    out_dir = ROOT / "eval/results"
    out_dir.mkdir(exist_ok=True)
    forced = os.getenv("LLM_MODEL")  # set: every question uses it. unset: routing.
    name = forced or "routed"
    out_path = out_dir / f"answers_{name}.jsonl"
    routes, models = Counter(), Counter()

    answered = wrong_refusal = right_refusal = made_up = 0
    cited_right = bad_cites = with_unverified = partial = 0
    problems = []
    with open(out_path, "w", encoding="utf-8") as out:
        for n, q in enumerate(questions, start=1):
            r = rag.ask(q["question"], model=forced)
            routes[r.get("route")] += 1
            models[r.get("model")] += 1
            print(f"{n}/{len(questions)} {q['id']}", "abstained" if r["abstained"] else "answered",
                  f"[{r.get('route')} -> {r.get('model')}]")
            bad_cites += len(r["bad_citations"])
            with_unverified += bool(r.get("unverified_numbers"))
            partial += bool(r.get("partial"))
            if q["answerable"]:
                if r["abstained"]:
                    wrong_refusal += 1
                    found = any(s in r["retrieved"] for s in q["sources"])
                    problems.append((q, "refused, " + ("but a right source WAS retrieved" if found
                                                       else "no right source retrieved (search miss)")))
                else:
                    answered += 1
                    if set(r["cited"]) & set(q["sources"]):
                        cited_right += 1
            else:
                if r["abstained"]:
                    right_refusal += 1
                else:
                    made_up += 1
                    problems.append((q, "answered a question our data can't answer"))
            row = {"id": q["id"], "question": q["question"], "answerable": q["answerable"],
                   "reference": q["answer"], "answer": r["answer"], "cited": r["cited"],
                   "wanted": q["sources"], "retrieved": r["retrieved"],
                   "bad_citations": r["bad_citations"],
                   "unverified_numbers": r.get("unverified_numbers", []),
                   "model": r.get("model"), "route": r.get("route"),
                   "partial": r.get("partial", False)}
            out.write(json.dumps(row, ensure_ascii=False) + "\n")

    n_yes = sum(q["answerable"] for q in questions)
    n_no = len(questions) - n_yes
    print(f"\nModel: {name}")
    print(f"Routes: {dict(routes)}")
    print(f"Answered by: {dict(models)}   (None = blocked or low score, no LLM)")
    print(f"Answerable   ({n_yes}): answered {answered}, wrongly refused {wrong_refusal}")
    print(f"               answers citing a labelled right source: {cited_right}/{answered}")
    print(f"Unanswerable ({n_no}): correctly refused {right_refusal}, answered anyway {made_up}")
    print(f"Bad citations (ids we never gave it): {bad_cites}")
    print(f"Partial answers (kind C, one part not covered): {partial}")
    print(f"Answers with numbers not in their cited sources: {with_unverified}")
    print(f"Tokens: {TOKENS}")
    if problems:
        print(f"\n{len(problems)} problems:")
        for q, why in problems:
            print(f"  {q['id']} {why}\n       {q['question']}")
    print(f"\nAll answers saved to {out_path.relative_to(ROOT)} - read them next to 'reference'.")


if __name__ == "__main__":
    main()
