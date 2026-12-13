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
    os.environ.setdefault("PROJECT_URL", "https://test-project.supabase.co")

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


class ScriptedLLM:
    """Stands in for the tool-bound agent model: invoke() returns the next
    scripted AIMessage, or raises it if it's an exception."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def invoke(self, messages):
        self.calls.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture(autouse=True)
def no_real_agent(monkeypatch):
    """Never let a test reach a real Ollama through the agent. By default the
    agent fails, so the CLI falls back to plain RAG; tests that want the agent
    install their own replies with the `agent_llm` fixture."""
    from app.agents.agent import agent
    from app import cli

    monkeypatch.setattr(agent, "_llm", ScriptedLLM([ConnectionError("no agent in tests")] * 20))
    monkeypatch.setattr(cli, "history", [])


@pytest.fixture
def agent_llm(monkeypatch):
    from app.agents.agent import agent

    def _install(replies):
        llm = ScriptedLLM(replies)
        monkeypatch.setattr(agent, "_llm", llm)
        return llm

    return _install
