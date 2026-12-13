"""Health checks.

The first group fakes the network and always runs. The `live` group talks to
the real Ollama and Supabase and is skipped unless you run:

    uv run pytest -m live
"""
import io
import json
import socket
from types import SimpleNamespace

import pytest

from app import health
from sql.database import db


def fake_tags(monkeypatch, names):
    body = json.dumps({"models": [{"name": n} for n in names]}).encode()
    monkeypatch.setattr(health, "urlopen", lambda url, timeout: io.BytesIO(body))


def test_ollama_ok_when_both_models_present(monkeypatch):
    fake_tags(monkeypatch, ["qwen3:8b", "qwen3-embedding:0.6b", "qwen3:4b"])
    ok, msg = health.check_ollama()
    assert ok, msg


def test_ollama_reports_missing_model(monkeypatch):
    fake_tags(monkeypatch, ["qwen3:8b"])
    ok, msg = health.check_ollama()
    assert not ok
    assert "qwen3-embedding:0.6b" in msg


def test_ollama_down(monkeypatch):
    def refuse(url, timeout):
        raise ConnectionRefusedError("refused")

    monkeypatch.setattr(health, "urlopen", refuse)
    ok, msg = health.check_ollama()
    assert not ok
    assert "Start Ollama" in msg


def test_database_host_not_found(monkeypatch):
    def nxdomain(*a):
        raise socket.gaierror(11001, "getaddrinfo failed")

    monkeypatch.setattr(health.socket, "getaddrinfo", nxdomain)
    ok, msg = health.check_database()
    assert not ok
    assert "paused or deleted" in msg


class FakeTable:
    def __init__(self, count):
        self.count = count

    def select(self, *a, **k):
        return self

    def limit(self, n):
        return self

    def execute(self):
        return SimpleNamespace(count=self.count)


@pytest.mark.parametrize("count, expected", [(42, "42 chunks"), (0, "index is empty")])
def test_database_row_count(monkeypatch, count, expected):
    monkeypatch.setattr(health.socket, "getaddrinfo", lambda *a: [])
    monkeypatch.setattr(db, "admin", SimpleNamespace(table=lambda name: FakeTable(count)))
    ok, msg = health.check_database()
    assert ok
    assert expected in msg


@pytest.mark.live
def test_live_ollama_running():
    ok, msg = health.check_ollama()
    assert ok, msg


@pytest.mark.live
def test_live_database_healthy():
    ok, msg = health.check_database()
    assert ok, msg
