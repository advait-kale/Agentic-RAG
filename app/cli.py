"""Terminal chat over the indexed inbox.

Questions go to the agent, which picks mail tools (search, triage, spam,
deadlines). If the agent fails, the question falls back to plain RAG.
Commands start with "/".
Run with: uv run python run.py
"""
import asyncio

from langchain.messages import AIMessage, HumanMessage

from app.agents.agent import agent
from app.services.RAG import retrieve

HELP = """Commands:
  /seed      fetch recent Gmail and add it to the index
  /health    check that Ollama and Supabase are reachable
  /rag <q>   ask with plain RAG only (no agent tools)
  /tools     list the agent's tools
  /help      show this message
  /exit      quit (also /quit, exit, quit, or Ctrl+C)
Anything else is asked as a question about your mail."""

# Banner design by Advait. Falls back to ASCII_BANNER on consoles that
# can't print the block characters.
BANNER = """
   ▓▓▓   ▓▓▓  ▓▓▓▓▓ ▓   ▓ ▓▓▓▓▓ ▓▓▓  ▓▓▓▓   ▓▓▓▓   ▓▓▓   ▓▓▓
  ▓   ▓ ▓     ▓     ▓▓  ▓   ▓    ▓  ▓       ▓   ▓ ▓   ▓ ▓
  ▓▓▓▓▓ ▓  ▓▓ ▓▓▓▓  ▓ ▓ ▓   ▓    ▓  ▓       ▓▓▓▓  ▓▓▓▓▓ ▓  ▓▓
  ▓   ▓ ▓   ▓ ▓     ▓  ▓▓   ▓    ▓  ▓       ▓  ▓  ▓   ▓ ▓   ▓
  ▓   ▓  ▓▓▓  ▓▓▓▓▓ ▓   ▓   ▓   ▓▓▓  ▓▓▓▓   ▓   ▓ ▓   ▓  ▓▓▓

  ▓▓▓ ▓   ▓ ▓▓▓▓   ▓▓▓  ▓   ▓ ▓▓▓▓  ▓▓▓ ▓      ▓▓▓  ▓▓▓▓▓
   ▓  ▓▓  ▓ ▓   ▓ ▓   ▓  ▓ ▓  ▓   ▓  ▓  ▓     ▓   ▓   ▓
   ▓  ▓ ▓ ▓ ▓▓▓▓  ▓   ▓   ▓   ▓▓▓▓   ▓  ▓     ▓   ▓   ▓
   ▓  ▓  ▓▓ ▓   ▓ ▓   ▓  ▓ ▓  ▓      ▓  ▓     ▓   ▓   ▓
  ▓▓▓ ▓   ▓ ▓▓▓▓   ▓▓▓  ▓   ▓ ▓     ▓▓▓ ▓▓▓▓▓  ▓▓▓    ▓

  Agentic RAG Inbox Pilot - a local email agent (Ollama + Supabase)
  Ask about your inbox, or type /help for commands."""

ASCII_BANNER = r"""
   ###   ###  ##### #   # ##### ###  ####   ####   ###   ###
  #   # #     #     ##  #   #    #  #       #   # #   # #
  ##### #  ## ####  # # #   #    #  #       ####  ##### #  ##
  #   # #   # #     #  ##   #    #  #       #  #  #   # #   #
  #   #  ###  ##### #   #   #   ###  ####   #   # #   #  ###

  ### #   # ####   ###  #   # ####  ### #      ###  #####
   #  ##  # #   # #   #  # #  #   #  #  #     #   #   #
   #  # # # ####  #   #   #   ####   #  #     #   #   #
   #  #  ## #   # #   #  # #  #      #  #     #   #   #
  ### #   # ####   ###  #   # #     ### #####  ###    #

  Agentic RAG Inbox Pilot - a local email agent (Ollama + Supabase)
  Ask about your inbox, or type /help for commands."""

EXIT_WORDS = {"/exit", "/quit", "exit", "quit"}
HISTORY_TURNS = 3   # earlier question/answer pairs the agent sees

history: list = []


async def ask_agent(question: str, out=print) -> str:
    """Answer through the agent loop, falling back to plain RAG on error."""
    try:
        result = await agent.run(question, history[-2 * HISTORY_TURNS:])
    except Exception as e:
        out(f"(agent unavailable: {e}; using plain search)")
        return await ask(question, out)
    if result["tool_calls"]:
        out("(used: " + ", ".join(c["name"] for c in result["tool_calls"]) + ")")
    out("mail> " + result["text"])
    history.extend([HumanMessage(question), AIMessage(result["text"])])
    return result["text"]


async def ask(question: str, out=print) -> str:
    """Plain RAG: retrieve context for the question and stream the answer to `out`."""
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
            if "invalid_grant" in str(e):
                out("Your Gmail sign-in has expired. Delete gmail_token.json and run /seed again to sign in.")
    elif line == "/tools":
        for name, tool in agent.registry.tools.items():
            out(f"  {name}: {tool.description}")
    elif line.startswith("/rag"):
        question = line[len("/rag"):].strip()
        if not question:
            out("Usage: /rag <question>")
            return True
        try:
            asyncio.run(ask(question, out))
        except Exception as e:
            out(f"\nCould not answer: {e}")
    elif line.startswith("/"):
        out(f"Unknown command {line}. Type /help.")
    else:
        try:
            asyncio.run(ask_agent(line, out))
        except Exception as e:
            out(f"\nCould not answer: {e}")
    return True


def main(read=input, out=print) -> None:
    try:
        out(BANNER)
    except UnicodeEncodeError:
        out(ASCII_BANNER)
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
