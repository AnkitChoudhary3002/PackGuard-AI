from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class FindingStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    REVIEW = "REVIEW"


class FindingSeverity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ComplianceFinding(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    check_id: str = Field(min_length=1)
    rule_id: str | None = None

    status: FindingStatus
    severity: FindingSeverity | None = None

    explanation: str = Field(min_length=1)
    evidence: list[str] = Field(default_factory=list)
    similarity_score: float | None = Field(default=None, ge=0, le=1)
    calibration_state: str | None = None

    artwork_page: int | None = Field(default=None, ge=1)
    artwork_bbox: tuple[float, float, float, float] | None = None
