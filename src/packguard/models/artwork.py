from pydantic import BaseModel, ConfigDict, Field


class ArtworkData(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    filename: str = Field(min_length=1)
    page_count: int = Field(ge=1)
    extracted_text: str = ""
