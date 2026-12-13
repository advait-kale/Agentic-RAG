"""Shared fixtures. Everything external (Ollama, Supabase, Gmail) is faked so
the suite runs offline with no .env file."""
import os

from pathlib import Path

# Settings() is built at import time and needs these, so set them before any
# app module is imported. Env vars beat .env, so only fake them when there is
# no .env; otherwise the live tests would get the fake keys.
if not (Path(__file__).parent.parent / ".env").exists():
    os.environ.setdefault("ANON_PUBLIC_KEY", "test-anon-key")
    os.environ.setdefault("SERVICE_ROLE", "test-service-role")
    os.environ.setdefault("EMAIL_ADDRESS", "test@example.com")

from types import SimpleNamespace

import pytest


class FakeLLM:
    """Stands in for the LangChain chat model: stream() yields chunks with .content."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.messages = None

    def stream(self, messages):
        self.messages = messages
        for t in self.tokens:
            yield SimpleNamespace(content=t)


@pytest.fixture
def fake_llm(monkeypatch):
    from app.services.chat import chat

    def _install(tokens):
        llm = FakeLLM(tokens)
        monkeypatch.setattr(chat, "llm", llm)
        return llm

    return _install
