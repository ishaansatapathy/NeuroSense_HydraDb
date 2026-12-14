"""The one answer prompt every arm uses. Only the context differs between arms."""
from __future__ import annotations

import os
import re

from . import llm


PROMPTS = {
    # v1: the prompt behind every reported number so far
    "v1": (
        "You answer questions about cancer care using only the numbered context. "
        "Cite the context items you use as [n]. If the context does not contain the answer, say so plainly. "
        "Do not add facts that are not in the context."
    ),
    # v2 (dev experiment): 16% of v1 answers were "the context does not say" (scored 0.32 against 0.76), often when
    # the context held part of the answer; and answers ran 3x longer than the gold ones. Same rules on facts.
    "v2": (
        "You answer questions about cancer care using only the numbered context. "
        "Answer the question directly, as briefly as it allows, and cite the context items you use as [n]. "
        "If the context supports only part of the answer, give that part. Say that the context does not cover the "
        "question only when nothing in it is relevant. Do not add facts that are not in the context."
    ),
}
PROMPT = os.environ.get("ANSWER_PROMPT", "v1")

# "the context does not cover this": the trigger for a second, wider retrieval pass (benchmark runner and rehab Ask)
REFUSAL = re.compile(r"(context|information) (does not|doesn't)|not (mentioned|specified|provided|included) in|"
                     r"no (specific )?information|context (mein|me|main) .{0,60}\bnahi?n?\b|"
                     r"(संदर्भ|कॉन्टेक्स्ट) में .{0,60}(नहीं|नही)|जानकारी (नहीं|नही)", re.I)
# the Hinglish and Devanagari parts only ever fire in the app: benchmark answers are English
SYSTEM = PROMPTS[PROMPT]


def answer(question: str, context: str) -> llm.Reply:
    return llm.chat(SYSTEM, f"Context:\n{context}\n\nQuestion: {question}\n\nAnswer:")
