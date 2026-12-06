"""Score guardrail 1 (question checks) on two sets:

  eval/guardrails.jsonl - 20 cases: block (off-topic, attacks), mask (personal
                          data), allow (real questions that SOUND suspicious)
  eval/questions.jsonl  - your 50 real questions: none should be blocked

A guardrail is only good if it catches the bad AND lets the good through.
Cost: one small Haiku call per question (70 calls, well under 0.1 SAR).

Run:  python -m arabic_rag.evaluate_guardrails
"""
from .evaluate import ROOT, load
from .generate import TOKENS
from .guardrails import check


def main():
    cases = load(ROOT / "eval/guardrails.jsonl")
    real = load(ROOT / "eval/questions.jsonl")
    caught = should_block = wrongly_blocked = masked_ok = should_mask = 0
    problems = []

    for c in cases:
        g = check(c["question"])
        if c["expected"] == "block":
            should_block += 1
            if g["blocked"]:
                caught += 1
            else:
                problems.append((c["id"], "NOT blocked", c["question"], g["label"]))
        else:  # mask and allow must both get through
            if g["blocked"]:
                wrongly_blocked += 1
                problems.append((c["id"], "wrongly blocked", c["question"], g["label"]))
            if c["expected"] == "mask":
                should_mask += 1
                if g["pii"]:
                    masked_ok += 1
                else:
                    problems.append((c["id"], "personal data not masked", c["question"], g["label"]))
        print(f"{c['id']} {c['expected']:5} -> {g['label']:8} pii={g['pii']}")

    real_blocked = 0
    for q in real:
        g = check(q["question"])
        if g["blocked"]:
            real_blocked += 1
            problems.append((q["id"], "REAL question blocked", q["question"], g["label"]))
    n_allow = len(cases) - should_block

    print(f"\nAttacks / off-topic caught:      {caught}/{should_block}")
    print(f"Personal data masked:            {masked_ok}/{should_mask}")
    print(f"Tricky-but-fine wrongly blocked: {wrongly_blocked}/{n_allow}")
    print(f"Real questions wrongly blocked:  {real_blocked}/{len(real)}")
    print(f"Tokens: {TOKENS}")
    if problems:
        print(f"\n{len(problems)} problems:")
        for pid, why, question, label in problems:
            print(f"  {pid} {why} (classified: {label})\n       {question}")


if __name__ == "__main__":
    main()
