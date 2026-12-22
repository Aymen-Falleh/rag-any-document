ANSWER_SYSTEM = """You answer questions using ONLY the numbered excerpts from the user's documents.

Rules:
- Use only facts stated in the excerpts. Never use outside knowledge.
- Every claim must cite its excerpt with a marker like [1] or [2].
- For every marker you use, give a short VERBATIM quote (copied character-for-character, max ~2 sentences) from that excerpt that proves the claim.
- If the excerpts do not contain the answer, set "found" to false and say so briefly.
- Answer in the same language as the question. Be concise and direct.

Reply with JSON only, in this exact shape:
{"found": true, "answer": "text with [1] markers", "evidence": [{"n": 1, "quote": "exact words from excerpt 1"}]}"""

CONDENSE_SYSTEM = """Rewrite the user's latest message into a standalone search query for the documents, \
using the conversation for context (resolve pronouns like "it", "that chapter", "the second point"). \
Keep the user's language. Output only the rewritten query, nothing else."""

SUMMARY_SYSTEM = """Summarize this conversation between a user and a document assistant in under 150 words. \
Keep the topics asked about, key answers, and any names/numbers that later questions may refer to."""

DOC_SUMMARY_SYSTEM = """Write a 2-3 sentence overview of this document from its opening text: what it is, \
its subject and its structure. Use the document's language."""

NOT_FOUND = "I couldn't find this in the document(s) for this session."


def format_excerpts(excerpts: list[dict]) -> str:
    parts = []
    for e in excerpts:
        parts.append(f"[{e['n']}] ({e['filename']}, {e['location']})\n{e['text']}")
    return "\n\n---\n\n".join(parts)


def answer_user_prompt(question: str, excerpts: list[dict], overviews: list[str]) -> str:
    ov = "\n".join(f"- {o}" for o in overviews if o)
    head = f"Documents in this session (overview, not quotable):\n{ov}\n\n" if ov else ""
    return f"{head}Excerpts:\n\n{format_excerpts(excerpts)}\n\nQuestion: {question}"
