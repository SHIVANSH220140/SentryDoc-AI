"""Pydantic models. Model output is untrusted and strictly validated."""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Severity = Literal["low", "medium", "high"]
Category = Literal[
    "typography", "alignment", "spacing", "background", "pasted_element", "seal_stamp",
    "signature", "date", "numeric", "structure", "cross_page", "image_quality", "other",
]
RiskCategory = Literal["low", "moderate", "elevated", "high", "inconclusive"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ExtractedField(Strict):
    name: str = Field(min_length=1, max_length=120)
    value: str = Field(max_length=1000)
    page: Optional[int] = Field(default=None, ge=1)


class Finding(Strict):
    id: int = Field(ge=0)
    page: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=200)
    severity: Severity
    category: Category
    description: str = Field(min_length=1, max_length=2000)
    evidence: str = Field(min_length=1, max_length=2000)
    bbox: Optional[list[int]] = None  # [ymin, xmin, ymax, xmax], 0-1000

    @field_validator("bbox")
    @classmethod
    def _bbox(cls, v):
        if v is None:
            return v
        if len(v) != 4 or any(not 0 <= n <= 1000 for n in v):
            raise ValueError("bbox must be 4 integers in 0..1000")
        ymin, xmin, ymax, xmax = v
        if ymin >= ymax or xmin >= xmax:
            raise ValueError("bbox must have min < max")
        return v


class Report(Strict):
    document_type: str = Field(min_length=1, max_length=200)
    extracted_fields: list[ExtractedField] = Field(default_factory=list, max_length=60)
    risk_score: int = Field(ge=0, le=100)
    risk_category: RiskCategory
    image_quality: Literal["good", "fair", "poor"]
    findings: list[Finding] = Field(default_factory=list, max_length=25)
    limitations: list[str] = Field(default_factory=list, max_length=15)
    summary: str = Field(min_length=1, max_length=3000)
    next_steps: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("risk_score", mode="before")
    @classmethod
    def _round(cls, v):
        if isinstance(v, float):
            return round(v)
        return v

    @model_validator(mode="after")
    def _no_dup_ids(self):
        if len({f.id for f in self.findings}) != len(self.findings):
            raise ValueError("duplicate finding ids")
        return self


def normalize_report(report: Report, page_count: int) -> dict:
    """Server-side consistency: page bounds, sequential ids, score-derived category."""
    for f in report.findings:
        if f.page > page_count:
            raise ValueError(f"finding references page {f.page} but document has {page_count}")
    for fld in report.extracted_fields:
        if fld.page and fld.page > page_count:
            fld.page = None
    for i, f in enumerate(report.findings, 1):
        f.id = i
    if report.risk_category != "inconclusive":
        s = report.risk_score
        report.risk_category = "low" if s < 25 else "moderate" if s < 50 else "elevated" if s < 75 else "high"
    return report.model_dump()


# ---- request models ----
class OtpRequest(Strict):
    email: str = Field(max_length=254)
    accept_terms: bool
    confirm_adult: bool


class VerifyRequest(Strict):
    email: str = Field(max_length=254)
    code: str = Field(pattern=r"^\d{6}$")


class ChatRequest(Strict):
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=2000)


class PreferencesUpdate(Strict):
    preferred_model: Optional[str] = Field(default=None, max_length=80)
    language: Optional[Literal["en", "hi"]] = None


class AccountDelete(Strict):
    confirm: Literal["DELETE"]
