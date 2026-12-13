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
