# server/klika/engine.py
"""Engines. Only the fast engine exists, as a stub that streams an echo."""
from __future__ import annotations

import re
from collections.abc import AsyncIterator

IMPLEMENTED_ENGINES = {"fast"}
KNOWN_ENGINES = {"fast", "pi", "hermes"}


async def fast_echo(text: str) -> AsyncIterator[str]:
    """Yield the echoed answer in word-sized chunks."""
    for chunk in re.findall(r"\S+\s*", f"Echo: {text}"):
        yield chunk
