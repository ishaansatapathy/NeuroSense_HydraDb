"""The one answer prompt every arm uses. Only the context differs between arms."""
from __future__ import annotations

from . import llm

SYSTEM = (
    "You answer questions about cancer care using only the numbered context. "
    "Cite the context items you use as [n]. If the context does not contain the answer, say so plainly. "
    "Do not add facts that are not in the context."
)


def answer(question: str, context: str) -> llm.Reply:
    return llm.chat(SYSTEM, f"Context:\n{context}\n\nQuestion: {question}\n\nAnswer:")
