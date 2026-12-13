"""Terminal chat over the indexed inbox.

Type a question and the answer streams back. Commands start with "/".
Run with: uv run python run.py
"""
import asyncio

from app.services.RAG import retrieve

HELP = """Commands:
  /seed   fetch recent Gmail and add it to the index
  /health check that Ollama and Supabase are reachable
  /help   show this message
  /exit   quit (also /quit, exit, quit, or Ctrl+C)
Anything else is asked as a question about your mail."""

EXIT_WORDS = {"/exit", "/quit", "exit", "quit"}


async def ask(question: str, out=print) -> str:
    """Retrieve context for the question and stream the answer to `out`."""
    context = await retrieve.get_context(question)
    answer = ""
    out("mail> ", end="", flush=True)
    async for token in retrieve.chat.generate_answer(question, context):
        out(token, end="", flush=True)
        answer += token
    out()
    return answer


async def seed() -> None:
    # Imported here so starting the chat doesn't touch Gmail.
    from app.agents.tools.email_tool import seed_mail
    await seed_mail()


def handle(line: str, out=print) -> bool:
    """Run one line of input. Returns False when the user wants to quit."""
    line = line.strip()
    if not line:
        return True
    if line.lower() in EXIT_WORDS:
        return False
    if line == "/help":
        out(HELP)
    elif line == "/health":
        from app.health import check_all
        for name, ok, msg in check_all():
            out(f"[{'ok' if ok else 'FAIL'}] {msg}")
    elif line == "/seed":
        out("Fetching and indexing mail...")
        try:
            asyncio.run(seed())
            out("Done.")
        except Exception as e:
            out(f"Seeding failed: {e}")
    elif line.startswith("/"):
        out(f"Unknown command {line}. Type /help.")
    else:
        try:
            asyncio.run(ask(line, out))
        except Exception as e:
            out(f"\nCould not answer: {e}")
    return True


def main(read=input, out=print) -> None:
    out("Agentic RAG mail chat. Ask about your inbox, or type /help.")
    while True:
        try:
            line = read("\nyou> ")
        except (EOFError, KeyboardInterrupt):
            out()
            break
        if not handle(line, out):
            break
    out("Bye.")


if __name__ == "__main__":
    main()
