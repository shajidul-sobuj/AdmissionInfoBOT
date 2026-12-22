"""Deterministic anti-hallucination gate: the LLM's quoted evidence must really be in the document."""

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.text import date_mentioned, normalize


def check_evidence(fact: ExtractedFact, doc_text: str) -> list[str]:
    """Problems with one extracted fact; empty list = evidence is sound.

    The quoted snippet must occur in the document (after normalization), and every date the fact
    claims must be written inside that snippet, not merely somewhere else in the document.
    """
    evidence = normalize(fact.evidence)
    if not evidence or evidence not in normalize(doc_text):
        return ["evidence_not_in_document"]
    claimed = [d for d in (fact.date, fact.end_date) if d is not None]
    if any(not date_mentioned(d, fact.evidence) for d in claimed):
        return ["date_not_in_evidence"]
    return []
