"""Suggest related questions: the official FAQ questions closest to what the user asked.

Uses the same search index as the answer (no extra model call), keeps only FAQ chunks,
and skips the ones already cited and the ones that are just the user's own question again.
"""
from .highlight import words


def too_similar(a, b, limit=0.7):
    """True if two questions share most of their meaningful words (same question, reworded)."""
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / len(wa | wb) >= limit


def pick_related(question, candidates, cited=(), k=3):
    """candidates: chunks in search order (best first). Returns up to k FAQ question titles."""
    out = []
    for c in candidates:
        if c.get("source") != "faq" or c["doc_id"] in cited:
            continue
        title = c["title"].strip()
        if len(title) > 140:  # very long questions make poor suggestions
            continue
        if too_similar(title, question) or any(too_similar(title, t) for t in out):
            continue
        out.append(title)
        if len(out) == k:
            break
    return out
