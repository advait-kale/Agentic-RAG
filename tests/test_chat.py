import asyncio

from app.services.chat import chat


def collect(query="q", context="ctx"):
    async def run():
        return [t async for t in chat.generate_answer(query, context)]
    return "".join(asyncio.run(run()))


def test_think_block_is_stripped(fake_llm):
    fake_llm(["<think>", "planning...", "</think>", "\n\nThe ", "answer"])
    assert collect() == "The answer"


def test_think_close_tag_split_across_tokens(fake_llm):
    fake_llm(["<think>hmm</thi", "nk>  Final", " text"])
    assert collect() == "Final text"


def test_output_without_think_tags_is_kept(fake_llm):
    fake_llm(["  Plain ", "reply"])
    assert collect() == "Plain reply"


def test_query_and_context_reach_the_prompt(fake_llm):
    llm = fake_llm(["</think>ok"])
    collect(query="When is the DA due?", context="DA due Friday")
    human = llm.messages[-1].content
    assert "When is the DA due?" in human
    assert "DA due Friday" in human


def test_prompt_is_for_email_not_customer_support(fake_llm):
    llm = fake_llm(["ok"])
    collect()
    system = llm.messages[0].content
    assert "email assistant" in system
    assert "customer support" not in system
    assert "Disclaimer" not in system
    assert "Never invent links" in system


def test_search_results_are_formatted_with_ids(fake_llm):
    llm = fake_llm(["ok"])
    context = [
        {"chunk_id": "email:1_0", "source": "email:1", "text": "Register at https://example.com/form", "similarity": 0.8},
        {"chunk_id": "email:2_0", "source": "email:2", "text": "Second mail", "similarity": 0.7},
    ]
    collect(context=context)
    human = llm.messages[-1].content
    assert "[email:1_0]" in human and "[email:2_0]" in human
    assert "https://example.com/form" in human
    assert "similarity" not in human


def test_empty_context_is_explicit(fake_llm):
    llm = fake_llm(["ok"])
    collect(context=[])
    assert "(no matching emails)" in llm.messages[-1].content
