"""A tiny web server: the HTML page talks to the RAG system through it.

  browser (web/index.html)  --POST /ask {question}-->  this server
  this server  --rag.ask()-->  search + LLM  --JSON-->  browser shows it

Run from the repo root:  uvicorn arabic_rag.api:app
Then open http://127.0.0.1:8000
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .generate import TOKENS
from .highlight import highlight
from .rag import RAG
from .related import pick_related

WEB = Path(__file__).resolve().parents[2] / "web"
RELATED_MIN_SCORE = 0.5  # FAQ questions less similar than this are not suggested

app = FastAPI()
rag = RAG()  # loads BGE-M3 once, when the server starts, not on every question


class Question(BaseModel):  # the shape of the JSON the page sends
    question: str


@app.get("/")
def page():
    return FileResponse(WEB / "index.html")


@app.post("/ask")
def ask(q: Question):
    # no model from the page any more: routing picks it, result["model"] says which
    result = rag.ask(q.question.strip())
    # where, inside each cited source, the answer's claims come from (for the yellow marks)
    result["highlights"] = highlight(result["answer"], result["sources"])
    result["tokens"] = dict(TOKENS)
    # official FAQ questions close to this one, shown as "related questions" (skipped if blocked)
    result["related"] = [] if result.get("blocked") in ("offtopic", "attack") else pick_related(
        result["question"],
        [rag.chunks[i] for i, score in rag.index.search_scored(result["question"], k=60)
         if score >= RELATED_MIN_SCORE],
        cited=set(result["cited"]),
    )
    return result  # FastAPI turns the dict into JSON
