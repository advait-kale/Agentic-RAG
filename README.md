# Agentic RAG Inbox Pilot

A local email agent you chat with in the terminal. It reads your recent Gmail, stores it in Supabase (pgvector), and answers questions about it with a local Ollama model. An agent picks the right tool for each question: search, importance triage, spam/scam checks or deadlines. If the agent fails, it falls back to plain RAG.

Everything runs on your machine except Supabase. The agent only reads mail; it never sends, moves or deletes anything.

```text
/seed:    Gmail -> clean text + links -> chunks -> Ollama embeddings -> Supabase
question: agent (qwen3:8b + tools) -> search / triage / spam / deadlines -> answer
          (on agent error: embed -> vector search -> Ollama answer)
```

## Requirements

- Python 3.14+ and [uv](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com/) running, with:

  ```bash
  ollama pull qwen3:8b
  ollama pull qwen3-embedding:0.6b
  ```

- A Supabase project
- A Google Cloud OAuth client of type **Desktop app**, with the Gmail API enabled

## Setup

1. Install dependencies:

   ```bash
   uv sync
   ```

2. Copy `.env.example` to `.env` and fill in at least:

   ```dotenv
   PROJECT_URL=https://your-project-ref.supabase.co
   ANON_PUBLIC_KEY=your_supabase_anon_key
   SERVICE_ROLE=your_supabase_service_role_key
   EMAIL_ADDRESS=you@gmail.com
   ```

3. In the Supabase SQL editor, run [`sql/init_supabase.sql`](sql/init_supabase.sql) once. It creates the `rag_chunks` table (1024-dim vectors), the `match_chunks` search function and an index.

4. Download your OAuth client JSON from Google Cloud and save it in the repo root as `client_secret.json`. If the consent screen is in testing mode, add your Google account as a test user.

5. Start the chat and run `/seed`. The first time, a browser opens to sign in to Gmail, and the token is saved as `gmail_token.json`.

`.env`, `client_secret.json` and the token files are gitignored. Never commit them.

## Use

```bash
uv run python run.py
```

| Command | What it does |
|---|---|
| any question | Answered by the agent; `(used: ...)` shows which tools it called |
| `/seed` | Fetch recent Gmail and index it |
| `/health` | Check Ollama (and both models) and Supabase |
| `/rag <question>` | Ask with plain RAG only, no agent |
| `/tools` | List the agent's tools |
| `/help` | Show commands |
| `/exit` | Quit (also `exit`, `quit`, Ctrl+C) |

Example questions: "What deadlines do I have?", "Which emails are important?", "Is the placement mail a scam?", "What's the registration link for the hackathon?"

### Agent tools

| Tool | What it does |
|---|---|
| `search_mail` | Finds the most relevant email chunks |
| `triage_mail` | Ranks mail by priority senders, keywords, mail sent directly to you and deadlines |
| `detect_spam` | Flags scam wording, raw-IP / shortened / non-https links, and senders who claim to be an organisation (or VIT) from the wrong address |
| `find_deadlines` | Pulls out sentences that mention a due date, exam or event date |

The agent only gives links that really appear in your mail; any other URL in its answer is replaced with "(link not found in the mail)".

### HTTP API

```bash
uv run python run.py --server
```

Serves `POST /query?query=...` (plain RAG) at `http://127.0.0.1:8000`, with docs at `/docs`.

## Configuration

All settings come from `.env` (see `.env.example`).

| Setting | Default | Purpose |
|---|---|---|
| `PROJECT_URL` | required | Supabase project URL |
| `ANON_PUBLIC_KEY`, `SERVICE_ROLE` | required | Supabase keys |
| `EMAIL_ADDRESS` | required | Your address; mail sent directly to it ranks higher |
| `LLM_MODEL` / `EMBEDDING_MODEL` | `qwen3:8b` / `qwen3-embedding:0.6b` | Ollama models |
| `GMAIL_CLIENT_SECRET` / `GMAIL_TOKEN` | `client_secret.json` / `gmail_token.json` | Gmail OAuth files |
| `EMAIL_FETCH_DAYS` | `3` | How far back `/seed` looks |
| `EMAIL_FETCH_LIMIT` | `50` | Most messages per seed |
| `EMAIL_LINKS_PER_MAIL` | `10` | Links kept from each mail |
| `PRIORITY_SENDERS` | `[]` | JSON list, e.g. `["vit.ac.in"]`; these senders rank higher |
| `IMPORTANCE_KEYWORDS` | `["invoice","deadline","action required","urgent"]` | JSON list of words that raise importance |

Chunk ids are `email:<gmail id>_<n>`, so seeding the same mail again updates its rows instead of duplicating them.

## Tests

```bash
uv run pytest            # offline: Ollama, Supabase and Gmail are faked
uv run pytest -m live    # also checks the real Ollama and Supabase
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `/seed` says `invalid_grant` or "Gmail sign-in has expired" | Delete `gmail_token.json` and run `/seed` again to sign in. Tokens from a consent screen in testing mode expire after 7 days. |
| `/health`: "Supabase host ... not found" | The Supabase project is paused (free tier pauses when idle) or `PROJECT_URL` is wrong. Restore it in the Supabase dashboard. |
| `/health`: "missing models" | `ollama pull` the model it names. |
| `/health`: "Ollama not reachable" | Start Ollama. |
| "index is empty" or answers find nothing | Run `/seed`. |
| Banner shows `#` instead of blocks | Your console can't print the block characters; the ASCII banner is the fallback. |

## Project layout

```text
app/
  cli.py                      Terminal chat (banner, commands)
  agents/
    agent.py                  Agent loop: LLM + tool calls, link check
    registry.py               Tool registry and schemas
    tools/mail_tools.py       search, triage, spam and deadline tools
    tools/email_tool.py       /seed pipeline: Gmail -> Supabase
  services/
    RAG.py                    Plain retrieval + answer
    chat.py                   Ollama chat, email-assistant prompt
    chunking.py               Text splitting, stable chunk ids
    embeddings.py             Ollama embeddings
  config/settings.py          Settings from .env
  health.py                   /health checks
  main.py                     FastAPI app
sql/
  database.py                 Supabase upsert and vector search
  init_supabase.sql           Table, search function, index
GmailAPI.py                   Gmail OAuth, mail cleanup, link extraction
run.py                        Entry point: chat, or --server
```

## Limitations

- Triage and spam scores are simple rules, not a trained classifier.
- The HTTP API uses plain RAG, not the agent.
- Gmail fetch is read-only; the agent can't reply, label or delete.
