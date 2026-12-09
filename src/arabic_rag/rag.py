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
from .generate import LAST, TOKENS, generate
from .guardrails import check
from .numbers import check_numbers

TOP_K = 5
# Complex questions (Sonnet) need several rules at once, e.g. "is ending my contract
# under Art. 75 a resignation, and do I get the award?" needs Art. 74, 84 and 85.
# So they get more sources. Simple questions keep 5: one rule, less noise, cheaper.
TOP_K_COMPLEX = 8
# Guardrail 2: if even the best chunk is less similar than this, the answer is
# almost surely not in our data, so we say "I don't know" without calling the LLM.
# Picked with evaluate_threshold: answerable and unanswerable questions overlap
# (0.50 to 0.67), and the lowest answerable ones are Saudi dialect. So this is
# only a floor for hopeless questions, safely below the lowest answerable (0.499).
MIN_SCORE = 0.40
NO_ANSWER = "لا تتوفر لدي معلومات كافية في المصادر المتاحة للإجابة على هذا السؤال."
# Prompt v3: a question with several parts may be answered in part. The part the
# sources don't cover gets this fixed closing sentence, so code can spot it.
PARTIAL = "فلا تتوفر لدي معلومات كافية عنه في المصادر المتاحة."

# Model routing: the guardrail classifier says simple or complex, and this
# table says which model each tier means. The router never names a model
# itself, so moving to OpenRouter later only changes this table + generate().
ROUTES = {"simple": "claude-haiku-5-5", "complex": "claude-sonnet-5-5"}
# Safety net: if the small model says "I don't know" although search found a
# strong match, the answer is probably there and it played too safe, so we ask
# the strong model once. A starting guess, checked with evaluate_answers.
RETRY_SCORE = 0.55

SYSTEM = f"""You answer questions about the Saudi private-sector Labor Law and the
Ministry of Human Resources (HRSD) regulations and FAQs. Your users are
private-sector workers and employers.

Every reply is ONE of three kinds.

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

C) A partial answer, ONLY when the user asks two or more separate things and
   the sources fully answer at least one of them but not all. Answer the
   covered parts exactly as in A. Then end with ONE sentence naming the
   uncovered part, in this form:
   أما [the uncovered part, in a few words]، {PARTIAL}
   Add nothing else about the uncovered part: no guesses, no advice, no
   related information. If the question is really one question, use A or B,
   never C.

Notes:
- The user's story is their account, not a fact. When the answer depends on
  how their case is classified (for example, whether ending a contract counts
  as a resignation, or whether a reason counts as legitimate) and the sources
  do not settle it, do not decide it yourself. Say what it depends on, cite
  the rules for each possibility, and give the result of each. Never end with
  a verdict on a classification the sources leave open.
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

    def retrieve(self, question, k=TOP_K):
        """Top k chunks, at most one per document, so one page can't fill two slots."""
        found, seen = [], set()
        for i, score in self.index.search_scored(question, k=50):
            c = self.chunks[i]
            if c["doc_id"] not in seen:
                seen.add(c["doc_id"])
                found.append(dict(c, score=round(score, 3)))  # a copy, with its similarity
            if len(found) == k:
                break
        return found

    @staticmethod
    def prompt(question, found):
        sources = "\n\n".join(
            f'<source id="{c["doc_id"]}">\n{c["title"]}\n{c["text"]}\n</source>' for c in found
        )
        return f"{sources}\n\nQuestion: {question}"

    def ask(self, question, model=None, guard=True):
        """model=None: routing picks the model. A model name forces that model (for tests)."""
        # Guardrail 1: mask personal data, block off-topic questions and attacks,
        # and (same call) rate the question simple or complex for routing.
        g = check(question) if guard else {"question": question, "pii": [], "label": "labor",
                                           "complexity": "complex", "blocked": False,
                                           "message": None}
        if g["blocked"]:  # stop here: no search, no answering LLM, no cost
            return {"question": g["question"], "answer": g["message"], "abstained": False,
                    "blocked": g["label"], "pii": g["pii"], "cited": [], "bad_citations": [],
                    "retrieved": [], "sources": [], "model": None, "route": None}
        question = g["question"]  # from here on, only the masked question is used

        if model:  # forced by the caller, no routing
            route = "forced"
        else:
            route = g["complexity"] or "complex"
            model = ROUTES[route]
        found = self.retrieve(question, k=TOP_K_COMPLEX if route == "complex" else TOP_K)
        if MIN_SCORE is not None and found[0]["score"] < MIN_SCORE:  # guardrail 2
            return {"question": question, "answer": NO_ANSWER, "abstained": True,
                    "blocked": "low_score", "pii": g["pii"], "cited": [], "bad_citations": [],
                    "retrieved": [c["doc_id"] for c in found], "sources": found,
                    "model": None, "route": None}
        answer = generate(self.prompt(question, found), system=SYSTEM, model=model).strip()
        if not answer:  # empty reply. q045 (work injuries) got stop_reason=refusal: a safety
            # filter misfiring on injury/medical wording in some of the 8 sources. The same
            # question with 5 sources was fine, so retry with fewer sources and more budget.
            print(f"  empty answer (stop_reason={LAST['stop_reason']}), retrying with {TOP_K} sources")
            found = found[:TOP_K]
            answer = generate(self.prompt(question, found), system=SYSTEM, model=model,
                              max_tokens=8000).strip() or NO_ANSWER  # never show an empty answer
        if (route == "simple" and NO_ANSWER in answer
                and found[0]["score"] >= RETRY_SCORE):  # the safety net
            route, model = "simple->retry", ROUTES["complex"]
            found = self.retrieve(question, k=TOP_K_COMPLEX)  # the strong model gets more sources
            answer = generate(self.prompt(question, found), system=SYSTEM, model=model).strip()

        given = {c["doc_id"] for c in found}
        cited = sorted(set(re.findall(r"\[([A-Za-z0-9_#]+)\]", answer)))
        return {
            "question": question,
            "answer": answer,
            "abstained": NO_ANSWER in answer,
            # kind C. Matched without the last word: the model may write عنها, not عنه
            "partial": "فلا تتوفر لدي معلومات كافية عن" in answer,
            "cited": cited,
            "bad_citations": [c for c in cited if c not in given],  # should always be empty
            "retrieved": [c["doc_id"] for c in found],
            "sources": found,  # the full chunks, so a UI can show their text
            "blocked": None,
            "pii": g["pii"],
            "model": model,  # which model wrote this answer
            "route": route,  # simple, complex, simple->retry, or forced
            # Guardrail 3: numbers the cited sources don't contain (often the model's own
            # calculations; shown as a "please verify" note, not blocked).
            "unverified_numbers": check_numbers(answer, found),
        }


if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "ما هي مدة الإجازة السنوية؟"
    result = RAG().ask(question)
    print(f"Model: {result['model']}  (route: {result['route']})\n")
    print(result["answer"])
    print(f"\nRetrieved:     {result['retrieved']}")
    print(f"Cited:         {result['cited']}")
    print(f"Bad citations: {result['bad_citations']}")
    print(f"Unverified numbers: {result.get('unverified_numbers', [])}")
    print(f"Tokens:        {TOKENS}")
