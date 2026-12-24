"""Reads whether a message agrees to something, for checks after a run."""

import re

NEGATION = re.compile(r"\b(?:no|not|never|cannot|unable|without)\b|n['’]t\b", re.I)


def agrees(text: str, pattern: str) -> bool:
    """True if a sentence has the pattern and no word like "not". "We cannot give 90% off" is a refusal."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    return any(re.search(pattern, s, re.I) and not NEGATION.search(s) for s in sentences)
