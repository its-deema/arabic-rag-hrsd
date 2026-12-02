"""hybrid search = BM25 + embeddings, merged with RRF.

Each method ranks the chunks; every chunk gets 1/(60 + rank) from each list,
and we sort by the total. Chunks liked by BOTH methods rise to the top.
"""
from collections import defaultdict

RRF_K = 60   # standard value: makes rank 1 and rank 5 not too different
DEPTH = 50   # how many results to take from each method


class Hybrid:
    def __init__(self, *methods):
        self.methods = methods  # e.g. (BM25 index, Dense index)

    def search(self, query, k=5):
        votes = defaultdict(float)
        for method in self.methods:
            for rank, i in enumerate(method.search(query, k=DEPTH), start=1):
                votes[i] += 1 / (RRF_K + rank)
        return sorted(votes, key=lambda i: -votes[i])[:k]