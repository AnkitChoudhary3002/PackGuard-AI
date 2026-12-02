from pydantic import BaseModel, ConfigDict, Field


class RegulatoryRule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rule_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    jurisdiction: str = Field(min_length=1)

    source_document: str = Field(min_length=1)
    source_page: int | None = Field(default=None, ge=1)
    source_section: str | None = None
