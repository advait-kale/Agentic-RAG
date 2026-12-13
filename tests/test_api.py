import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.RAG import retrieve
from sql.database import db


@pytest.fixture
def client(monkeypatch, fake_llm):
    monkeypatch.setattr(db, "connect", lambda: None)

    async def fake_embed(text):
        return [0.1] * 1024

    calls = {}

    def fake_search(embedding, top_k=5, min_similarity=0.0):
        calls["embedding"], calls["top_k"] = embedding, top_k
        return [{"chunk_id": "x_0", "source": "email:1", "text": "Exam on Monday", "similarity": 0.9}]

    monkeypatch.setattr(retrieve.embedding, "embed_query", fake_embed)
    monkeypatch.setattr(db, "vector_search", fake_search)
    llm = fake_llm(["<think>reasoning</think>", " The exam is on Monday."])
    with TestClient(app) as c:
        yield c, calls, llm


def test_query_returns_answer(client):
    c, calls, llm = client
    res = c.post("/query", params={"query": "When is the exam?"})
    assert res.status_code == 200
    assert res.json() == "The exam is on Monday."
    assert len(calls["embedding"]) == 1024
    assert calls["top_k"] == 5
    assert "Exam on Monday" in llm.messages[-1].content


def test_query_param_is_required(client):
    c, _, _ = client
    assert c.post("/query").status_code == 422
