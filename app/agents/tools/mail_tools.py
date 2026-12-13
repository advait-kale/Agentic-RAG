"""Tools the agent can call. Each one searches the indexed mail first, then
works on the matching emails.

Everything here is rule based on purpose: the scores are cheap, predictable
and easy to test, and the LLM does the reading and explaining on top.
"""
import re
from collections import OrderedDict

from app.agents.registry import Tool, ToolRegistry
from app.config.settings import get_settings
from app.services.RAG import retrieve

HEADER_RE = re.compile(
    r"From: (?P<sender>.*?) \| To: (?P<recipient>.*?) \| "
    r"Subject: (?P<subject>.*?) \| Date: (?P<date>[^\n]*)"
)
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")

MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DATE_RE = re.compile(
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH}(?:,?\s+\d{{4}})?"   # 12th Dec 2026
    rf"|\b{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?"   # Dec 12, 2026
    r"|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b"                         # 12/12/2026
    r"|\b(?:today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    re.IGNORECASE,
)
DEADLINE_WORDS = re.compile(
    r"\b(?:due|deadline|last date|submit|submission|before|by|until|closes?|ends?|register|exam|schedul)",
    re.IGNORECASE,
)

SCAM_PHRASES = [
    "verify your account", "confirm your password", "account suspended", "account will be",
    "act now", "urgent action", "lottery", "you have won", "winner", "claim your prize",
    "bank details", "otp", "gift card", "wire transfer", "bitcoin", "crypto",
    "processing fee", "registration fee", "work from home", "earn ₹", "earn $",
    "limited time", "click here", "kyc",
]
SHORTENERS = ("bit.ly", "tinyurl.com", "t.co/", "goo.gl", "is.gd", "cutt.ly", "rb.gy")
FREE_MAIL = ("@gmail.com", "@yahoo.", "@outlook.", "@hotmail.", "@proton")
OFFICIAL_CLAIMS = ("vit", "bank", "support", "security", "admin", "official", "hr ")


# ---------- helpers ----------

async def _search(query: str, top_k: int) -> list[dict]:
    return await retrieve.get_context(query, top_k=top_k)


def _group_by_email(chunks: list[dict]) -> list[dict]:
    """Merge chunks from the same email into one record with its header."""
    mails: "OrderedDict[str, dict]" = OrderedDict()
    for c in chunks:
        m = mails.setdefault(c["source"], {
            "source": c["source"], "sender": "", "recipient": "", "subject": "",
            "date": "", "text": "", "chunk_ids": [],
        })
        m["chunk_ids"].append(c["chunk_id"])
        m["text"] += ("\n" if m["text"] else "") + c["text"]
        h = HEADER_RE.search(c["text"])
        if h and not m["sender"]:
            m.update({k: v.strip() for k, v in h.groupdict().items()})
    return list(mails.values())


def _sender_email(sender: str) -> str:
    m = re.search(r"<([^>]+)>", sender)
    return (m.group(1) if m else sender).strip().lower()


def _brief(m: dict) -> dict:
    return {"email": m["source"], "from": m["sender"], "subject": m["subject"],
            "date": m["date"], "chunk_ids": m["chunk_ids"]}


# ---------- scoring (pure functions, tested directly) ----------

def score_importance(m: dict, settings=None) -> tuple[int, list[str]]:
    s = settings or get_settings()
    score, reasons = 0, []
    sender = m["sender"].lower()
    for p in s.priority_senders:
        if p and p.lower() in sender:
            score += 3
            reasons.append(f"priority sender ({p})")
            break
    text = (m["subject"] + " " + m["text"]).lower()
    hits = [k for k in s.importance_keywords if k.lower() in text]
    if hits:
        score += 2 * min(len(hits), 2)
        reasons.append("keywords: " + ", ".join(hits))
    if s.email_address and s.email_address.lower() in m["recipient"].lower():
        score += 1
        reasons.append("sent directly to you")
    if find_dates(m["text"]):
        score += 2
        reasons.append("mentions a deadline or date")
    return score, reasons


def score_spam(m: dict) -> tuple[int, list[str]]:
    score, reasons = 0, []
    text = (m["subject"] + " " + m["text"]).lower()
    phrases = [p for p in SCAM_PHRASES if p in text]
    if phrases:
        score += min(len(phrases), 3)
        reasons.append("pressure/scam wording: " + ", ".join(phrases[:5]))

    urls = URL_RE.findall(m["text"])
    if any(re.match(r"https?://\d+\.\d+\.\d+\.\d+", u) for u in urls):
        score += 2
        reasons.append("link to a raw IP address")
    if any(sh in u.lower() for u in urls for sh in SHORTENERS):
        score += 1
        reasons.append("shortened link hides the destination")
    if any(u.lower().startswith("http://") for u in urls):
        score += 1
        reasons.append("non-https link")

    addr = _sender_email(m["sender"])
    name = m["sender"].lower().split("<")[0]
    if addr.endswith(FREE_MAIL) and any(w in name for w in OFFICIAL_CLAIMS):
        score += 2
        reasons.append("claims to be an organisation but sends from a free mail account")
    if "vit" in name and "@" in addr and not addr.endswith("vit.ac.in"):
        score += 2
        reasons.append("says it's from VIT but the address isn't @vit.ac.in")
    return score, reasons


def find_dates(text: str) -> list[str]:
    """Sentences that mention both a deadline-like word and a date."""
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        if DATE_RE.search(sentence) and DEADLINE_WORDS.search(sentence):
            s = sentence.strip()
            if s and s not in out and not HEADER_RE.match(s):
                out.append(s[:240])
    return out


# ---------- tools ----------

async def search_mail(query: str, top_k: int = 5) -> list[dict]:
    chunks = await _search(query, top_k)
    return [{"chunk_id": c["chunk_id"], "email": c["source"],
             "similarity": round(c.get("similarity", 0), 3), "text": c["text"]}
            for c in chunks]


async def triage_mail(query: str = "important emails that need action", top_k: int = 15) -> list[dict]:
    mails = _group_by_email(await _search(query, top_k))
    rows = []
    for m in mails:
        score, reasons = score_importance(m)
        level = "high" if score >= 4 else "medium" if score >= 2 else "low"
        rows.append({**_brief(m), "importance": level, "score": score, "reasons": reasons})
    return sorted(rows, key=lambda r: -r["score"])


async def detect_spam(query: str = "offers prizes verify account payment urgent", top_k: int = 15) -> list[dict]:
    mails = _group_by_email(await _search(query, top_k))
    rows = []
    for m in mails:
        score, reasons = score_spam(m)
        verdict = "likely scam" if score >= 4 else "suspicious" if score >= 2 else "looks fine"
        rows.append({**_brief(m), "verdict": verdict, "score": score, "reasons": reasons})
    return sorted(rows, key=lambda r: -r["score"])


async def find_deadlines(query: str = "deadline due date submit before", top_k: int = 15) -> list[dict]:
    mails = _group_by_email(await _search(query, top_k))
    rows = []
    for m in mails:
        dates = find_dates(m["text"])
        if dates:
            rows.append({**_brief(m), "deadline_mentions": dates[:5]})
    return rows


def _query_params(default: str, extra: dict | None = None) -> dict:
    props = {
        "query": {"type": "string", "description": f"What to look for in the inbox. Default: '{default}'."},
        "top_k": {"type": "integer", "description": "How many matching chunks to look at."},
    }
    return {"type": "object", "properties": {**props, **(extra or {})}, "required": []}


def build_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(Tool(
        "search_mail",
        "Search the user's indexed emails and return the most relevant chunks with their ids. "
        "Use it for any question about what an email says.",
        {"type": "object",
         "properties": {"query": {"type": "string", "description": "What to search for."},
                        "top_k": {"type": "integer", "description": "Number of chunks, default 5."}},
         "required": ["query"]},
        search_mail,
    ))
    reg.register(Tool(
        "triage_mail",
        "Rank emails by importance (priority senders, important keywords, mail sent directly to the user, deadlines). "
        "Use it when the user asks what is important, urgent or needs action.",
        _query_params("important emails that need action"),
        triage_mail,
    ))
    reg.register(Tool(
        "detect_spam",
        "Check emails for spam, scam or phishing signs (pressure wording, suspicious links, fake senders). "
        "Use it when the user asks whether mail is spam, a scam, fake or safe.",
        _query_params("offers prizes verify account payment urgent"),
        detect_spam,
    ))
    reg.register(Tool(
        "find_deadlines",
        "Find sentences in emails that mention a deadline, due date, exam or event date. "
        "Use it for questions about what is due or coming up.",
        _query_params("deadline due date submit before"),
        find_deadlines,
    ))
    return reg


registry = build_registry()
