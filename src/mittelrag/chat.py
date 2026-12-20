"""Follow-up questions: "And on Friday?" becomes a complete question before the search.

Only the question is changed. Search, access rights and answer work as for a first question, so a conversation gives
nobody more rights. Every role has its own conversation: what HR was told never reaches the question of an employee.
Conversations are only in memory, without names, and are gone after a restart.
"""

import json
import re
from collections import OrderedDict
from threading import Lock

from mittelrag import ROOT, llm

PROMPT = "follow_up_v1"
TURNS = 3  # earlier questions and answers that the model sees
MAX_ANSWER = 1500  # characters of each earlier answer
MAX_QUESTION = 1000  # as in the service; a longer reply is not a question
KEEP = 500  # conversations


class OtherChat(Exception):
    """The earlier answer belongs to another role or document, or is no longer known."""


class Chats:
    """The last conversations, found by the id of their last answer."""

    def __init__(self):
        self.known, self.lock = OrderedDict(), Lock()

    def add(self, id: str, role: str, document: str | None, turns: list[dict]):
        with self.lock:
            self.known[id] = {"role": role, "document": document, "turns": turns[-TURNS:]}
            while len(self.known) > KEEP:
                self.known.popitem(last=False)

    def turns(self, id: str, role: str, document: str | None) -> list[dict]:
        """The conversation that ended with this answer. Checked here and not only on the page: never that of another role."""
        with self.lock:
            chat = self.known.get(id)
        if chat is None or (chat["role"], chat["document"]) != (role, document):
            raise OtherChat("This chat is over or belongs to another role. Please ask your question again, it starts a new chat.")
        return chat["turns"]


def complete(question: str, turns: list[dict], model: str) -> str:
    """The question so that it can be understood alone. Unchanged without a conversation or if the reply is unreadable."""
    if not turns:
        return question
    conversation = "\n\n".join(f"Question: {t['question']}\nAnswer: {t['answer'][:MAX_ANSWER] or 'I do not know.'}" for t in turns)
    content = (ROOT / "prompts" / f"{PROMPT}.md").read_text().format(conversation=conversation, question=question)
    reply = llm.chat(model, [{"role": "user", "content": content}], max_tokens=1000, **llm.no_thinking(model))["text"]
    try:
        text = json.loads(re.search(r"\{.*\}", reply, re.DOTALL)[0])["question"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        return question
    return text if 3 <= len(text) <= MAX_QUESTION else question
