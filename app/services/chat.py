from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage, SystemMessage, AIMessage
from app.config.settings import Settings

settings = Settings()

llm_model = settings.llm_model
llm_provider = settings.llm_provider
llm_temperature = 0.0

SYSTEM_PROMPT = """You are an email assistant. You answer questions about the user's own inbox using only the emails given in the context.

Rules:
1. Answer only from the context. If the emails don't contain the answer, say you couldn't find it in the indexed mail.
2. Mention the sender and any due date or event date when the email gives them. Leave them out when it doesn't.
3. Never invent links. Only give a URL that appears word for word in the context. If no link is given for something, say so instead of guessing one.
4. Put any links you do give at the end, under "Links:", one per line.
5. When several emails match, list them briefly, most recent or most urgent first.
6. Be concise. Greetings and small talk can be answered naturally."""

# Terms that show up in the user's college mail.
COLLEGE_TERMS = """College terms (VIT):
- CAT-1 and CAT-2 are continuous assessment exams (CAT-2 allows handwritten open notes). FAT is the final exam.
- DA means digital assignment. Teachers often email about DA deadlines.
- Mail may also announce college events and their dates."""

RAG_PROMPT = """<context>
{context}
</context>

<query>
{query}
</query>"""


def format_context(context) -> str:
    """Turn search results into readable text for the prompt.

    Accepts the list of {chunk_id, source, text, similarity} dicts that
    vector_search returns, or a plain string.
    """
    if isinstance(context, str):
        return context
    if not context:
        return "(no matching emails)"
    return "\n\n---\n\n".join(f"[{c.get('chunk_id', '?')}]\n{c.get('text', '')}" for c in context)


class ChatService:
    def __init__(self):
        self.llm = init_chat_model(
            model=llm_model,
            model_provider=llm_provider,
            temperature = llm_temperature,
            reasoning=False
            # max_tokens = 
            # timeout = 
        )
    async def generate_answer(self, query: str, context):
        messages = [
            SystemMessage(SYSTEM_PROMPT + "\n\n" + COLLEGE_TERMS),
            HumanMessage(RAG_PROMPT.format(context=format_context(context), query=query)),
        ]

        buffer = ""
        passed_think = False
        started = False        
        for ans in self.llm.stream(messages):
            token = ans.content or ""
            if passed_think:
                if not started:
                    token = token.lstrip()
                    if not token:
                        continue
                    started = True
                yield token
                continue
            buffer += token
            if "</think>" in buffer:
                passed_think = True
                after = buffer.split("</think>", 1)[1].lstrip()
                buffer = ""
                if after:
                    started = True
                    yield after

        if not passed_think and buffer:
            yield buffer.lstrip()


chat = ChatService()
    
    