"""Quick checks that the services the chat depends on are reachable.

Each check returns (ok, message) instead of raising, so callers can print
the message as-is.
"""
import json
import os
import socket
from urllib.parse import urlparse
from urllib.request import urlopen

from app.config.settings import Settings

settings = Settings()


def ollama_url() -> str:
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    if not host.startswith("http"):
        host = "http://" + host
    return host.rstrip("/")


def check_ollama(timeout: float = 5) -> tuple[bool, str]:
    """Ollama answers and has both the chat and embedding models pulled."""
    try:
        with urlopen(f"{ollama_url()}/api/tags", timeout=timeout) as res:
            models = {m["name"] for m in json.load(res)["models"]}
    except Exception as e:
        return False, f"Ollama not reachable at {ollama_url()} ({e}). Start Ollama."

    needed = [settings.llm_model, settings.embedding_model]
    missing = [m for m in needed if m not in models]
    if missing:
        return False, f"Ollama is running but missing models: {', '.join(missing)}. Run: ollama pull <model>"
    return True, f"Ollama OK ({', '.join(needed)})"


def check_database() -> tuple[bool, str]:
    """Supabase host resolves, and the rag_chunks table can be read."""
    host = urlparse(settings.project_url).hostname
    try:
        socket.getaddrinfo(host, 443)
    except OSError:
        return False, f"Supabase host {host} not found. The project may be paused or deleted."

    from sql.database import db
    try:
        if db.admin is None:
            db.connect()
        res = db.admin.table("rag_chunks").select("chunk_id", count="exact").limit(1).execute()
    except Exception as e:
        return False, f"Supabase reachable but rag_chunks query failed ({e})."

    rows = res.count or 0
    if rows == 0:
        return True, "Supabase OK, but the index is empty. Run /seed."
    return True, f"Supabase OK ({rows} chunks indexed)"


def check_all() -> list[tuple[str, bool, str]]:
    return [("ollama", *check_ollama()), ("database", *check_database())]
