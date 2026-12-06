"""Find which part of a cited source supports each line of the answer.

The answer looks like:
    - العامل يستحق إجازة 21 يوماً [law109].
For that line we look inside source law109, split it into sentences, and keep
the sentences that share the most meaningful words with the line. The page
then paints those sentences so the reader sees exactly where the claim comes from.

No model call and no embeddings: plain word overlap, fast and easy to check.
"""
import re

from .normalize import normalize

CITE = re.compile(r"\[([A-Za-z0-9_#]+)\]")
# A sentence ends at . ! ? ؟ ؛ or a new line (Arabic "." is often written as plain ".").
SENTENCE = re.compile(r"[^.!?؟؛\n]+[.!?؟؛]?")
WORD = re.compile(r"[ء-ي0-9]+")
PREFIXES = ("وبال", "وال", "بال", "فال", "كال", "لل", "ال")  # longest first


def stem(word):
    """Strip the article "ال" and its common glued prefixes: والعامل -> عامل."""
    for p in PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= 2:
            return word[len(p):]
    if word.startswith("و") and len(word) > 3:  # و + word: وأجر -> اجر
        return word[1:]
    return word


# Very common words that would match everywhere and mean nothing.
STOPWORDS = set(stem(normalize(w)) for w in """
    في من على الى إلى عن مع او أو ان أن إن ما لا لم لن هذا هذه ذلك تلك التي الذي الذين
    كان كانت يكون تكون هو هي هم كل اي أي بعد قبل عند حتى اذا إذا وفق وفقا حسب بين غير
    قد ثم كما ايضا أيضاً منه منها عليه عليها له لها به بها فيه فيها يجب يجوز يحق مثل
    النظام المادة نظام العمل العامل صاحب
""".split())


def words(text):
    """The meaningful words of a text, normalized, as a set."""
    out = set()
    for w in WORD.findall(normalize(text)):
        w = stem(w)
        if w.isdigit() or (len(w) >= 3 and w not in STOPWORDS):
            out.add(w)
    return out


def sentences(text):
    """(start, end) of each sentence in the ORIGINAL text, so the page can mark it."""
    spans = []
    for m in SENTENCE.finditer(text):
        start, end = m.start(), m.end()
        while start < end and text[start].isspace():  # don't mark leading spaces
            start += 1
        if words(text[start:end]):
            spans.append((start, end))
    return spans


def answer_lines(answer):
    """The non-empty lines of the answer, the same way the page splits them."""
    return [l.strip() for l in answer.split("\n") if l.strip()]


def highlight(answer, sources, min_shared=2, per_line=3):
    """For every cited source, the sentences that support the answer.

    Returns {doc_id: [{"start": 10, "end": 80, "line": 0}, ...]} where "line" is
    the answer line (counted like answer_lines) that the sentence supports.
    """
    texts = {s["doc_id"]: s["text"] for s in sources}
    marks = {}
    for i, line in enumerate(answer_lines(answer)):
        claim = words(CITE.sub(" ", line))
        for doc_id in dict.fromkeys(CITE.findall(line)):  # each cited id once, in order
            text = texts.get(doc_id)
            if not text or not claim:
                continue
            scored = [(len(claim & words(text[a:b])), a, b) for a, b in sentences(text)]
            best = max((s for s, _, _ in scored), default=0)
            if best < min_shared:
                continue
            # keep the best sentence and up to 2 more that are nearly as good
            good = [x for x in scored if x[0] >= max(min_shared, best * 0.6)]
            good = sorted(good, reverse=True)[:per_line]
            for score, a, b in good:
                marks.setdefault(doc_id, []).append({"start": a, "end": b, "line": i})
    for spans in marks.values():
        spans.sort(key=lambda s: s["start"])
    return marks
