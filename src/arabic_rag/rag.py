"""the full RAG loop. Question -> search -> prompt -> answer.

Three walls keep the model from answering out of its own memory:
  1. The prompt: either a full answer ONLY from the given sources with a
     citation per fact, or the fixed "I don't know" sentence. Never a mix.
  2. A code check: every id the model cites must be one we actually gave it.
     A made-up or remembered source gets caught here, not trusted.
  3. The evaluation (next step): we measure how often it obeys, including on
     the 8 questions whose answer is NOT in our data.

Run:  python -m arabic_rag.rag "ما هي مدة الإجازة السنوية؟"
"""
import re
import sys

from .evaluate import ROOT, load
from .generate import MODEL, TOKENS, generate

TOP_K = 5
NO_ANSWER = "لا تتوفر لدي معلومات كافية في المصادر المتاحة للإجابة على هذا السؤال."

SYSTEM = f"""You answer questions about the Saudi private-sector Labor Law and the
Ministry of Human Resources (HRSD) regulations and FAQs. Your users are
private-sector workers and employers.

Every reply is ONE of two kinds. Never mix them.

A) A full answer, when the sources answer the question. Applying a rule in
   the sources to the user's situation counts, when the user's case clearly
   falls under that rule. Using facts that are not in the sources does not.
   - Use ONLY the information inside the <source> tags. Do not use your own
     knowledge, even if you are sure it is correct.
   - After every sentence that states a fact, cite the source id in square
     brackets, for example [law110]. Cite only ids that appear in the sources,
     and only for facts that source actually states.
   - Answer the question that was asked. Do not add related topics the user
     did not ask about.
   - But DO include every condition, exception, limit or amount in the sources
     that changes the answer for some users: time limits, exceptions for some
     groups of workers, maximums, and what happens if the rule is broken.
     If the user gives numbers, do the calculation.

B) Otherwise, reply with exactly this sentence and nothing else:
   {NO_ANSWER}
   Use B when the sources only touch the topic without answering it, when the
   question is about government (civil service) employees, or when you are
   unsure. Never explain what the sources do or do not contain.

Notes:
- The Labor Law sets minimums. An employer's guide giving more (for example
  more leave days) is not a contradiction. If the question is general, answer
  with what the law says.
- Answer in clear Modern Standard Arabic, even if the question is in Saudi
  dialect. Be direct: a few sentences or a short list, with no repetition. No greeting,
  no advice to contact anyone, no questions back to the user."""


class RAG:
    def __init__(self):
        from .embed import Dense  # loads BGE-M3, takes a few seconds
        self.chunks = load(ROOT / "data/processed/chunks.jsonl")
        self.index = Dense([c["id"] for c in self.chunks])

    def retrieve(self, question):
        """Top 5 chunks, at most one per document, so one page can't fill two slots."""
        found, seen = [], set()
        for i in self.index.search(question, k=50):
            c = self.chunks[i]
            if c["doc_id"] not in seen:
                seen.add(c["doc_id"])
                found.append(c)
            if len(found) == TOP_K:
                break
        return found

    def ask(self, question, model=None):
        found = self.retrieve(question)
        sources = "\n\n".join(
            f'<source id="{c["doc_id"]}">\n{c["title"]}\n{c["text"]}\n</source>' for c in found
        )
        prompt = f"{sources}\n\nQuestion: {question}"
        answer = generate(prompt, system=SYSTEM, model=model).strip()

        given = {c["doc_id"] for c in found}
        cited = sorted(set(re.findall(r"\[([A-Za-z0-9_#]+)\]", answer)))
        return {
            "question": question,
            "answer": answer,
            "abstained": NO_ANSWER in answer,
            "cited": cited,
            "bad_citations": [c for c in cited if c not in given],  # should always be empty
            "retrieved": [c["doc_id"] for c in found],
            "sources": found,  # the full chunks, so a UI can show their text
        }


if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "ما هي مدة الإجازة السنوية؟"
    result = RAG().ask(question)
    print(f"Model: {MODEL}\n")
    print(result["answer"])
    print(f"\nRetrieved:     {result['retrieved']}")
    print(f"Cited:         {result['cited']}")
    print(f"Bad citations: {result['bad_citations']}")
    print(f"Tokens:        {TOKENS}")
