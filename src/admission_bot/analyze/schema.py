"""Strict JSON shape the LLM must return for one admission notice."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

from admission_bot.db.models import EVENT_TYPES


class ExtractedFact(BaseModel):
    event_type: Literal[EVENT_TYPES]  # type: ignore[valid-type]
    unit: str = ""  # faculty/unit/programme the date applies to, if any
    date: dt.date | None = None
    end_date: dt.date | None = None
    time_text: str | None = None
    evidence: str  # verbatim snippet copied from the document
    display_bn: str  # short Bangla label for the post


class ExtractionResult(BaseModel):
    is_admission_notice: bool
    institution_name: str | None = None
    session: str | None = None  # YYYY-YY, e.g. 2026-27
    title_bn: str
    summary_bn: str = Field(max_length=400)
    facts: list[ExtractedFact] = Field(default_factory=list)
    links: dict[str, str] = Field(default_factory=dict)  # apply|admit|result|official
    fee_bn: str | None = None
    eligibility_bn: str | None = None
    exam_pattern_bn: str | None = None
    official_notice_url: str | None = None
    confidence: float = Field(ge=0, le=1)
    transcript: str | None = None  # filled when the input was a scanned PDF
