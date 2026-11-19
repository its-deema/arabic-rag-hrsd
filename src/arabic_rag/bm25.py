"""BM25, the classic keyword search.

A chunk scores high if it contains the question's words,
especially RARE words (a word in every chunk, like "المادة", tells us nothing).
"""
import math
import re
from collections import Counter

from .normalize import normalize

WORD = re.compile(r"[ء-ي]+|[A-Za-z]+|\d+")
# very common words that appear everywhere and only add noise
STOPWORDS = {"في", "من", "على", "الى", "إلى", "عن", "او", "أو", "و", "ما", "هل", "اذا", "إذا",
             "ان", "أن", "التي", "الذي", "هذا", "هذه", "مع", "كل", "لا", "به", "بها", "ذلك", "كان"}


def tokenize(text):
    """Text -> list of normalized words."""
    text = normalize(text, teh_marbuta=True, alef_maqsura=True)
    return [w for w in WORD.findall(text) if w not in STOPWORDS]


class BM25:
    def __init__(self, k1=1.5, b=0.75):
        self.k1, self.b = k1, b  # k1: how fast repeats stop helping; b: how much long chunks are punished

    def fit(self, texts):
        self.docs = [Counter(tokenize(t)) for t in texts]          # word counts per chunk
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_len = sum(self.lengths) / len(self.lengths)
        df = Counter(w for d in self.docs for w in d)               # in how many chunks each word appears
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}  # rare word -> big idf
        return self

    def scores(self, query):
        words = tokenize(query)
        out = []
        for d, length in zip(self.docs, self.lengths):
            s = 0.0
            for w in words:
                tf = d.get(w, 0)
                if tf:
                    s += self.idf[w] * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * length / self.avg_len))
            out.append(s)
        return out

    def search(self, query, k=5):
        """Indexes of the k best chunks, best first."""
        s = self.scores(query)
        return sorted(range(len(s)), key=lambda i: -s[i])[:k]