"""The agent loop: the LLM decides which mail tools to call, sees their
results, and writes the final answer.

    question -> LLM (with tools) -> run tool calls -> LLM ... -> answer

The loop stops when the model answers without calling a tool, or after
MAX_STEPS rounds. qwen3 may emit <think>...</think>; it's stripped from the
final text.
"""
import asyncio
import json
import re
from datetime import date

from langchain.chat_models import init_chat_model
from langchain.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.agents.registry import ToolRegistry
from app.agents.tools.mail_tools import registry as mail_registry
from app.config.settings import get_settings

MAX_STEPS = 5

AGENT_PROMPT = """You are an email assistant for the user's own Gmail inbox. Today is {today}.

You have tools that search and analyse the user's indexed emails. Use them before answering any question about mail:
- search_mail: what an email says
- triage_mail: what is important or needs action
- detect_spam: whether mail is spam, a scam or phishing
- find_deadlines: what is due or coming up

Rules:
1. Answer only from tool results. If nothing matches, say you couldn't find it in the indexed mail.
2. Mention the sender and any date that matters. Compare dates with today and say plainly when a date has already passed.
3. Never invent links. Only give a URL that appears word for word in a tool result.
4. Genuine VIT mail comes from an @vit.ac.in address. Treat mail that claims to be from VIT but isn't as suspicious.
5. Be concise. For greetings or small talk, answer directly without tools.

College terms: CAT-1/CAT-2 are assessment exams, FAT is the final exam, DA is a digital assignment."""


def strip_think(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL)
    if "</think>" in text:          # opening tag was never sent
        text = text.split("</think>", 1)[1]
    return text.strip()


URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")


def drop_invented_links(text: str, results: list) -> str:
    """Replace any URL in the answer that never appeared in a tool result.

    The prompt already says not to invent links, but qwen3 still pads
    fragments like "gle/abc" into "https://gle/abc". Checking against what
    the tools returned is the reliable fix.
    """
    seen = json.dumps(results, default=str)
    def check(m):
        url = m.group(0).rstrip(".,;:")
        return m.group(0) if url in seen else "(link not found in the mail)"
    return URL_RE.sub(check, text)


class Agent:
    def __init__(self, registry: ToolRegistry, llm=None, max_steps: int = MAX_STEPS):
        self.registry = registry
        self.max_steps = max_steps
        self._llm = llm

    @property
    def llm(self):
        # Built on first use so importing the CLI never touches Ollama.
        if self._llm is None:
            s = get_settings()
            base = init_chat_model(model=s.llm_model, model_provider=s.llm_provider,
                                   temperature=0.0, reasoning=False)
            self._llm = base.bind_tools(self.registry.schemas())
        return self._llm

    @llm.setter
    def llm(self, value):
        self._llm = value

    async def run(self, question: str, history: list | None = None) -> dict:
        messages = [SystemMessage(AGENT_PROMPT.format(today=date.today().strftime("%A %d %B %Y")))]
        messages += history or []
        messages.append(HumanMessage(question))

        calls, results = [], []
        for _ in range(self.max_steps):
            reply: AIMessage = await asyncio.to_thread(self.llm.invoke, messages)
            if not reply.tool_calls and not calls and self.registry.tools.get("search_mail"):
                # qwen3 sometimes answers straight from nothing ("no scams
                # found") without looking. Make the first step a real search.
                reply = AIMessage("", tool_calls=[{"name": "search_mail",
                                                   "args": {"query": question}, "id": "auto_search"}])
            messages.append(reply)
            if not reply.tool_calls:
                return {"text": drop_invented_links(strip_think(reply.content), results), "tool_calls": calls,
                        "tool_results": results, "steps": len(calls)}
            for call in reply.tool_calls:
                out = await self.registry.execute(call["name"], call.get("args") or {})
                calls.append({"name": call["name"], "args": call.get("args") or {}})
                results.append(out)
                messages.append(ToolMessage(json.dumps(out, default=str)[:12000],
                                            tool_call_id=call.get("id") or call["name"]))

        # Out of steps: ask for an answer with what it has, no more tools.
        messages.append(HumanMessage("Stop calling tools and answer now with what you found."))
        reply = await asyncio.to_thread(self.llm.invoke, messages)
        text = drop_invented_links(strip_think(reply.content), results) or "I couldn't finish working that out. Try asking more specifically."
        return {"text": text, "tool_calls": calls,
                "tool_results": results, "steps": len(calls)}


agent = Agent(mail_registry)
