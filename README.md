# Arabic RAG over the HRSD website

An assistant that answers Arabic questions (MSA and Saudi dialect) from the Saudi
Ministry of Human Resources and Social Development website (hrsd.gov.sa): Labor Law,
regulations, guides and FAQs. It cites the article or page it used, and says when the
site doesn't contain the answer.


## Layout
```
data/raw/         crawled HTML pages and downloaded PDFs (not committed)
data/processed/   extracted text + metadata (not committed)
eval/             eval questions (committed: this is the ground truth)
src/arabic_rag/   the package: one download + one parse script per source, plus helpers
                  (web: HTML text, extract: PDF, articles: split legal text, normalize)
tests/            pytest
notebooks/        exploration
```

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Collecting the data
Run from the repo root (the site must be reachable from your machine):
```bash
python -m arabic_rag.faq              # FAQ pages from the site's JSON API -> data/raw/faq/
python -m arabic_rag.faq_parse        # -> data/processed/faq.jsonl (739 Q&A)
python -m arabic_rag.laborlaw         # Labor Law index + 16 chapters -> data/raw/laborlaw/
python -m arabic_rag.laborlaw_parse   # -> data/processed/laborlaw.jsonl (249 articles, 38 repealed)
```

## Status
Week 1: FAQs and Labor Law collected. Next: regulation pages and their PDFs, then the eval set.
