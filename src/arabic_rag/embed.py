"""dense search with embeddings (BGE-M3).

Build once (slow, a few minutes):   python -m arabic_rag.embed
Then evaluate:                       python -m arabic_rag.evaluate dense
"""
import json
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


def build():
    chunks = [json.loads(line) for line in open(DATA / "chunks.jsonl", encoding="utf-8")]
    texts = [c["title"] + "\n" + c["text"] for c in chunks]
    print(f"Embedding {len(texts)} chunks on {DEVICE} ...")
    vectors = load_model().encode(texts, batch_size=16, show_progress_bar=True,
                                  normalize_embeddings=True)
    np.save(DATA / "embeddings.npy", vectors.astype(np.float32))
    (DATA / "embeddings_ids.json").write_text(json.dumps([c["id"] for c in chunks]))
    print("Saved", vectors.shape, "->", DATA / "embeddings.npy")


class Dense:
    """Same interface as BM25: search(question, k) -> chunk indexes, best first."""

    def __init__(self, chunk_ids):
        saved = json.loads((DATA / "embeddings_ids.json").read_text())
        row = {cid: n for n, cid in enumerate(saved)}
        missing = [cid for cid in chunk_ids if cid not in row]
        if missing:
            raise SystemExit(f"{len(missing)} chunks have no vector yet: run python -m arabic_rag.embed again")
        # Chunks only removed? Keep just their rows, in chunks.jsonl order. No re-embedding needed.
        self.vectors = np.load(DATA / "embeddings.npy")[[row[cid] for cid in chunk_ids]]
        self.model = load_model()

    def search(self, query, k=5):
        q = self.model.encode([query], normalize_embeddings=True)[0]
        scores = self.vectors @ q          # cosine similarity (vectors are normalized)
        return np.argsort(-scores)[:k].tolist()


if __name__ == "__main__":
    build()