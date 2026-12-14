"""Token counting with the same tokenizer for every arm, so the shared budget means the same thing everywhere."""
from __future__ import annotations

from functools import lru_cache

import tiktoken

_enc = tiktoken.get_encoding("cl100k_base")


@lru_cache(maxsize=50_000)
def count(text: str) -> int:
    return len(_enc.encode(text))
