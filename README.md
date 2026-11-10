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
src/arabic_rag/   the package: web (crawl + HTML text), extract (PDF), articles (split legal text), normalize
tests/            pytest
notebooks/        exploration
```

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```
