"""Strict JSON shape the LLM must return for one admission notice."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from admission_bot.db.models import EVENT_TYPES
from admission_bot.text import has_mixed_letters


class ExtractedFact(BaseModel):
    event_type: Literal[EVENT_TYPES]  # type: ignore[valid-type]
    unit: str = ""  # faculty/unit/programme the date applies to, if any
    date: dt.date | None = None
    end_date: dt.date | None = None
    time_text: str | None = None
    evidence: str  # verbatim snippet copied from the document
    display_bn: str  # short Bangla label for the post


class Links(BaseModel):
    """Closed shape (no open map): Gemini's response_schema does not reliably accept dict fields."""

    apply: str | None = None
    admit: str | None = None
    result: str | None = None
    official: str | None = None


Audience = Literal["undergraduate", "postgraduate", "current_students", "other"]


class ExtractionResult(BaseModel):
    is_admission_notice: bool
    # Who can act on it. Only undergraduate notices reach the channel.
    audience: Audience = "undergraduate"
    institution_name: str | None = None
    session: str | None = None  # YYYY-YY, e.g. 2026-27
    title_bn: str
    summary_bn: str
    facts: list[ExtractedFact] = Field(default_factory=list)
    links: Links = Field(default_factory=Links)
    fee_bn: str | None = None
    eligibility_bn: str | None = None
    exam_pattern_bn: str | None = None
    official_notice_url: str | None = None
    confidence: float = Field(ge=0, le=1)
    transcript: str | None = None  # filled when the input was a scanned PDF

    @field_validator("summary_bn", mode="after")
    @classmethod
    def _truncate_summary_bn(cls, value: str) -> str:
        return value[:400]

    def has_mixed_letters(self) -> bool:
        """Any text written by the AI (not copied evidence) with foreign letters inside Bangla words."""
        written = [self.title_bn, self.summary_bn, self.fee_bn, self.eligibility_bn, self.exam_pattern_bn]
        for fact in self.facts:
            written += [fact.display_bn, fact.time_text, fact.unit]
        return any(has_mixed_letters(t) for t in written)
