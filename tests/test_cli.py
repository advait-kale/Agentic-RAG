import pytest

from app import cli
from app.services.RAG import retrieve
from sql.database import db


class Out:
    """Collects everything cli prints, the way print() would join it."""

    def __init__(self):
        self.text = ""

    def __call__(self, *args, end="\n", flush=False):
        self.text += " ".join(str(a) for a in args) + end


@pytest.fixture
def offline(monkeypatch, fake_llm):
    async def fake_embed(text):
        return [0.1] * 1024

    monkeypatch.setattr(retrieve.embedding, "embed_query", fake_embed)
    monkeypatch.setattr(
        db, "vector_search",
        lambda emb, top_k=5, min_similarity=0.0: [
            {"chunk_id": "x_0", "source": "email:1", "text": "DA due Friday", "similarity": 0.9}
        ],
    )
    fake_llm(["<think>hmm</think>", " The DA", " is due Friday."])


def test_question_streams_answer_without_think(offline):
    out = Out()
    assert cli.handle("When is the DA due?", out) is True
    assert "The DA is due Friday." in out.text
    assert "think" not in out.text


def test_session_runs_commands_until_exit(offline, monkeypatch):
    seeded = []

    async def fake_seed():
        seeded.append(True)

    monkeypatch.setattr(cli, "seed", fake_seed)
    lines = iter(["/help", "", "/seed", "/nope", "When is the DA due?", "exit", "never read"])
    out = Out()
    cli.main(read=lambda prompt: next(lines), out=out)

    assert "/seed" in out.text  # help text shown
    assert seeded == [True]
    assert "Unknown command /nope" in out.text
    assert "is due Friday." in out.text
    assert out.text.rstrip().endswith("Bye.")


def test_ctrl_c_quits_cleanly():
    def read(prompt):
        raise KeyboardInterrupt

    out = Out()
    cli.main(read=read, out=out)
    assert "Bye." in out.text


def test_errors_are_reported_not_raised(monkeypatch):
    async def boom(q):
        raise ConnectionError("Ollama not running")

    monkeypatch.setattr(retrieve, "get_context", boom)
    out = Out()
    assert cli.handle("anything", out) is True
    assert "Could not answer: Ollama not running" in out.text


def test_expired_gmail_token_gets_a_hint(monkeypatch):
    async def expired():
        raise RuntimeError("invalid_grant: Bad Request")

    monkeypatch.setattr(cli, "seed", expired)
    out = Out()
    cli.handle("/seed", out)
    assert "Delete gmail_token.json" in out.text


def test_banner_shown_on_start():
    out = Out()
    cli.main(read=lambda prompt: "exit", out=out)
    assert "Agentic RAG Inbox Pilot" in out.text
    assert "\u2593" in out.text  # the block-character design


def test_banner_falls_back_to_ascii_when_console_cant_encode():
    out = Out()

    def cp1252_out(*args, **kw):
        " ".join(str(a) for a in args).encode("cp1252")  # raises on block chars
        out(*args, **kw)

    cli.main(read=lambda prompt: "exit", out=cp1252_out)
    assert "Agentic RAG Inbox Pilot" in out.text
    assert out.text.isascii()
