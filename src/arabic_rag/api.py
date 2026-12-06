"""A tiny web server: the HTML page talks to the RAG system through it.

  browser (web/index.html)  --POST /ask {question, model}-->  this server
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

WEB = Path(__file__).resolve().parents[2] / "web"
MODELS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]

app = FastAPI()
rag = RAG()  # loads BGE-M3 once, when the server starts, not on every question


class Question(BaseModel):  # the shape of the JSON the page sends
    question: str
    model: str = MODELS[0]


@app.get("/")
def page():
    return FileResponse(WEB / "index.html")


@app.post("/ask")
def ask(q: Question):
    model = q.model if q.model in MODELS else MODELS[0]
    result = rag.ask(q.question.strip(), model=model)
    result["model"] = model
    # where, inside each cited source, the answer's claims come from (for the yellow marks)
    result["highlights"] = highlight(result["answer"], result["sources"])
    result["tokens"] = dict(TOKENS)
    return result  # FastAPI turns the dict into JSON
