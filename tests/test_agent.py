import asyncio

import pytest
from langchain.messages import AIMessage, ToolMessage

from app import cli
from app.agents.agent import Agent, agent, strip_think
from app.agents.registry import Tool, ToolRegistry
from app.agents.tools import mail_tools
from app.config.settings import Settings

HEADER = "From: {sender} | To: me@x.com | Subject: {subject} | Date: 2026-12-12\n\n"


def chunk(i, sender, subject, body, sim=0.8):
    return {"chunk_id": f"email:{i}_0", "source": f"email:{i}",
            "text": HEADER.format(sender=sender, subject=subject) + body, "similarity": sim}


INBOX = [
    chunk(1, "Prof Rao <rao@vit.ac.in>", "DA 2 submission",
          "Submit DA 2 before 15th Dec 2026 on the portal. https://vtop.vit.ac.in/da"),
    chunk(2, "VIT Placement Cell <vitjobs2026@gmail.com>", "Congratulations winner",
          "You have won an internship. Pay the registration fee and verify your account at http://192.168.4.2/pay"),
    chunk(3, "Newsletter <news@shop.com>", "Weekly deals", "Ten new products this week."),
]


@pytest.fixture
def inbox(monkeypatch):
    async def fake_search(query, top_k):
        return INBOX
    monkeypatch.setattr(mail_tools, "_search", fake_search)


def run(coro):
    return asyncio.run(coro)


# ---------- registry ----------

def test_registry_runs_tool_and_reports_errors():
    reg = ToolRegistry()

    async def add(a: int, b: int):
        return a + b

    async def broken():
        raise RuntimeError("boom")

    reg.register(Tool("add", "adds", {"type": "object", "properties": {}}, add))
    reg.register(Tool("broken", "fails", {"type": "object", "properties": {}}, broken))

    assert run(reg.execute("add", {"a": 2, "b": 3})) == {"success": True, "result": 5, "error": None}
    assert "Unknown tool 'nope'" in run(reg.execute("nope", {}))["error"]
    assert "Bad arguments" in run(reg.execute("add", {"x": 1}))["error"]
    assert "boom" in run(reg.execute("broken"))["error"]


def test_schema_names_match_tools():
    reg = mail_tools.build_registry()
    names = [s["function"]["name"] for s in reg.schemas()]
    assert names == reg.names() == ["search_mail", "triage_mail", "detect_spam", "find_deadlines"]


# ---------- scoring ----------

def test_importance_uses_priority_senders_and_keywords():
    settings = Settings(priority_senders=["@vit.ac.in"], importance_keywords=["deadline"],
                        email_address="me@x.com")
    mail = mail_tools._group_by_email([chunk(1, "Prof <p@vit.ac.in>", "Deadline", "Submit by Friday.")])[0]
    score, reasons = mail_tools.score_importance(mail, settings)
    assert score >= 4
    assert any("priority sender" in r for r in reasons)
    assert any("sent directly to you" in r for r in reasons)


def test_spam_flags_fake_vit_sender_and_ip_link(inbox):
    rows = run(mail_tools.detect_spam())
    top = rows[0]
    assert top["email"] == "email:2"
    assert top["verdict"] == "likely scam"
    reasons = " ".join(top["reasons"])
    assert "raw IP" in reasons and "@vit.ac.in" in reasons
    assert {r["email"]: r["verdict"] for r in rows}["email:1"] == "looks fine"


def test_find_deadlines(inbox):
    rows = run(mail_tools.find_deadlines())
    assert [r["email"] for r in rows] == ["email:1"]
    assert "15th Dec 2026" in rows[0]["deadline_mentions"][0]


def test_triage_ranks_by_score(inbox, monkeypatch):
    monkeypatch.setattr(mail_tools, "get_settings",
                        lambda: Settings(priority_senders=["vit.ac.in"], importance_keywords=["submit"]))
    rows = run(mail_tools.triage_mail())
    assert rows[0]["email"] == "email:1"
    assert rows[0]["importance"] == "high"
    assert rows[-1]["importance"] == "low"


# ---------- agent loop ----------

def test_strip_think():
    assert strip_think("<think>plan</think>\n\nHi") == "Hi"
    assert strip_think("half</think> Hi") == "Hi"


def test_agent_calls_tool_then_answers(inbox, agent_llm):
    llm = agent_llm([
        AIMessage("", tool_calls=[{"name": "find_deadlines", "args": {"query": "due"}, "id": "c1"}]),
        AIMessage("<think>ok</think>DA 2 is due 15th Dec 2026 (Prof Rao)."),
    ])
    result = run(agent.run("What's due?"))
    assert result["text"] == "DA 2 is due 15th Dec 2026 (Prof Rao)."
    assert result["tool_calls"] == [{"name": "find_deadlines", "args": {"query": "due"}}]
    assert result["tool_results"][0]["success"]
    # The second model call saw the tool result.
    tool_msgs = [m for m in llm.calls[1] if isinstance(m, ToolMessage)]
    assert "15th Dec 2026" in tool_msgs[0].content
    assert "Today is" in llm.calls[0][0].content


def test_agent_survives_unknown_tool_and_stops_at_cap():
    looping = AIMessage("", tool_calls=[{"name": "nope", "args": {}, "id": "x"}])
    from tests.conftest import ScriptedLLM
    llm = ScriptedLLM([looping] * 3 + [AIMessage("Gave up.")])
    a = Agent(ToolRegistry(), llm=llm, max_steps=3)
    result = run(a.run("loop forever"))
    assert result["text"] == "Gave up."
    assert len(result["tool_calls"]) == 3
    assert not result["tool_results"][0]["success"]


# ---------- CLI wiring ----------

class Out:
    def __init__(self):
        self.text = ""

    def __call__(self, *args, end="\n", flush=False):
        self.text += " ".join(str(a) for a in args) + end


def test_cli_question_goes_through_agent(inbox, agent_llm):
    agent_llm([
        AIMessage("", tool_calls=[{"name": "detect_spam", "args": {}, "id": "c1"}]),
        AIMessage("The placement mail is a scam."),
    ])
    out = Out()
    cli.handle("Is the placement mail real?", out)
    assert "(used: detect_spam)" in out.text
    assert "mail> The placement mail is a scam." in out.text
    assert len(cli.history) == 2


def test_cli_falls_back_to_plain_rag(monkeypatch, fake_llm):
    # Default fixture makes the agent fail; plain RAG answers instead.
    from app.services.RAG import retrieve

    async def ctx(q):
        return [{"chunk_id": "a_0", "source": "email:a", "text": "Exam Monday", "similarity": 1}]

    monkeypatch.setattr(retrieve, "get_context", ctx)
    fake_llm(["The exam is Monday."])
    out = Out()
    cli.handle("When is the exam?", out)
    assert "agent unavailable" in out.text
    assert "The exam is Monday." in out.text


def test_cli_tools_and_rag_commands(monkeypatch, fake_llm):
    out = Out()
    cli.handle("/tools", out)
    assert "detect_spam" in out.text
    cli.handle("/rag", out)
    assert "Usage: /rag" in out.text


def test_agent_searches_when_model_skips_tools(inbox, agent_llm):
    # The model tries to answer without looking; the agent searches first.
    llm = agent_llm([AIMessage("No scams found."), AIMessage("Email 2 looks like a scam.")])
    result = run(agent.run("Any scams?"))
    assert result["tool_calls"] == [{"name": "search_mail", "args": {"query": "Any scams?"}}]
    assert result["text"] == "Email 2 looks like a scam."
    assert any(isinstance(m, ToolMessage) for m in llm.calls[1])


def test_invented_links_are_removed(inbox, agent_llm):
    agent_llm([
        AIMessage("", tool_calls=[{"name": "search_mail", "args": {"query": "DA"}, "id": "c1"}]),
        AIMessage("Portal: https://vtop.vit.ac.in/da and form https://gle/made-up"),
    ])
    text = run(agent.run("DA links?"))["text"]
    assert "https://vtop.vit.ac.in/da" in text
    assert "gle/made-up" not in text
    assert "(link not found in the mail)" in text
