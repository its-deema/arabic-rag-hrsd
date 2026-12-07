"""dense search with embeddings (BGE-M3).

Build once (slow, a few minutes):   python -m arabic_rag.embed
Then evaluate:                       python -m arabic_rag.evaluate dense
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/processed"
MODEL = "BAAI/bge-m3"
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"  # mps = your Mac's GPU


def load_model():
    model = SentenceTransformer(MODEL, device=DEVICE)
    model.max_seq_length = 512  # longer texts are cut; keeps it fast
    return model


def text_hash(chunk):
    """A short fingerprint of a chunk's text: if the text changes, so does this."""
    return hashlib.md5((chunk["title"] + "\n" + chunk["text"]).encode()).hexdigest()[:12]


def build(incremental=False):
    """Embed every chunk. incremental=True: reuse the saved vector of every chunk
    whose text fingerprint didn't change, and only embed new or changed ones."""
    chunks = [json.loads(line) for line in open(DATA / "chunks.jsonl", encoding="utf-8")]
    texts = [c["title"] + "\n" + c["text"] for c in chunks]
    hashes = [text_hash(c) for c in chunks]

    old = {}  # hash -> saved vector
    if incremental and (DATA / "embeddings_hashes.json").exists():
        old_ids = json.loads((DATA / "embeddings_ids.json").read_text())
        old_hashes = json.loads((DATA / "embeddings_hashes.json").read_text())
        old_vectors = np.load(DATA / "embeddings.npy")
        old = {old_hashes[cid]: old_vectors[n] for n, cid in enumerate(old_ids) if cid in old_hashes}

    todo = [n for n, h in enumerate(hashes) if h not in old]
    print(f"{len(chunks)} chunks: reusing {len(chunks) - len(todo)}, embedding {len(todo)} on {DEVICE} ...")
    vectors = np.zeros((len(chunks), 1024), dtype=np.float32)  # BGE-M3 vectors have 1024 numbers
    for n, h in enumerate(hashes):
        if h in old:
            vectors[n] = old[h]
    if todo:
        new = load_model().encode([texts[n] for n in todo], batch_size=16,
                                  show_progress_bar=True, normalize_embeddings=True)
        vectors[todo] = new
    np.save(DATA / "embeddings.npy", vectors)
    (DATA / "embeddings_ids.json").write_text(json.dumps([c["id"] for c in chunks]))
    (DATA / "embeddings_hashes.json").write_text(json.dumps({c["id"]: h for c, h in zip(chunks, hashes)}))
    print("Saved", vectors.shape, "->", DATA / "embeddings.npy")
    return len(todo)


class Dense:
    """Same interface as BM25: search(question, k) -> chunk indexes, best first."""

    def __init__(self, chunk_ids):
        saved = json.loads((DATA / "embeddings_ids.json").read_text())
        row = {cid: n for n, cid in enumerate(saved)}
        missing = [cid for cid in chunk_ids if cid not in row]
        if missing:
            raise SystemExit(f"{len(missing)} chunks have no vector yet: run python -m arabic_rag.embed again")
        # Same ids but changed text would silently give stale vectors, so compare fingerprints.
        hashes_file = DATA / "embeddings_hashes.json"
        saved_hashes = json.loads(hashes_file.read_text()) if hashes_file.exists() else {}
        current = {json.loads(l)["id"]: text_hash(json.loads(l))
                   for l in open(DATA / "chunks.jsonl", encoding="utf-8")}
        changed = [cid for cid in chunk_ids if saved_hashes.get(cid) != current.get(cid)]
        if changed:
            raise SystemExit(f"{len(changed)} chunks changed since embedding: run python -m arabic_rag.embed again")
        # Chunks only removed? Keep just their rows, in chunks.jsonl order. No re-embedding needed.
        self.vectors = np.load(DATA / "embeddings.npy")[[row[cid] for cid in chunk_ids]]
        self.model = load_model()

    def search_scored(self, query, k=5):
        """Like search(), but also returns each chunk's similarity: [(index, score), ...]."""
        q = self.model.encode([query], normalize_embeddings=True)[0]
        scores = self.vectors @ q          # cosine similarity (vectors are normalized)
        best = np.argsort(-scores)[:k]
        return [(int(i), float(scores[i])) for i in best]

    def search(self, query, k=5):
        return [i for i, _ in self.search_scored(query, k)]


if __name__ == "__main__":
    build(incremental="--changed" in sys.argv)  # python -m arabic_rag.embed --changed