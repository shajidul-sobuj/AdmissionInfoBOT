"""Deterministic anti-hallucination gate: the LLM's quoted evidence must really be in the document."""

import re

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.text import date_reading, normalize

_WORD = r"\w\u0980-\u09ff"  # Bangla vowel signs are not \w
_CONTEXT = 12  # characters of document kept around the evidence so an adjacent year is visible


def _contexts(evidence: str, doc: str) -> list[str]:
    """Document windows around each token-aligned occurrence of `evidence` (both normalized)."""
    pattern = re.compile(rf"(?<![{_WORD}]){re.escape(evidence)}(?![{_WORD}])")
    out = []
    for m in pattern.finditer(doc):
        s, e = max(0, m.start() - _CONTEXT), min(len(doc), m.end() + _CONTEXT)
        while s < m.start() and doc[s - 1].isdigit() and doc[s].isdigit():
            s += 1  # never show half a number
        while e > m.end() and e < len(doc) and doc[e - 1].isdigit() and doc[e].isdigit():
            e -= 1
        out.append(doc[s:e])
    return out


def check_evidence(fact: ExtractedFact, doc_text: str) -> list[str]:
    """Problems with one extracted fact; empty list = evidence is sound.

    The quoted snippet must occur in the document as whole tokens (so "2 Jan" is not evidence
    from "12 Jan"), and every date the fact claims must be written inside that snippet in a way
    that also holds with its immediate surroundings (an omitted year next to the snippet counts).
    If the snippet states no year, the claimed year must at least occur in the document.
    """
    evidence, doc = normalize(fact.evidence), normalize(doc_text)
    windows = _contexts(evidence, doc) if evidence else []
    if not windows:
        return ["evidence_not_in_document"]
    problems: list[str] = []
    for d in (fact.date, fact.end_date):
        if d is None:
            continue
        readings = {r for w in windows if date_reading(d, evidence) and (r := date_reading(d, w))}
        problem = None
        if not readings:
            problem = "date_not_in_evidence"
        elif "year" not in readings and not re.search(rf"(?<!\d){d.year}(?!\d)", doc):
            problem = "year_not_in_document"
        if problem and problem not in problems:
            problems.append(problem)
    return problems
