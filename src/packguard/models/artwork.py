from pydantic import BaseModel, ConfigDict, Field


class ArtworkTextBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1)
    bbox: tuple[float, float, float, float]


def _empty_text_blocks() -> list[ArtworkTextBlock]:
    return []


class ArtworkPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    text_blocks: list[ArtworkTextBlock] = Field(default_factory=_empty_text_blocks)


def _empty_pages() -> list[ArtworkPage]:
    return []


class ArtworkData(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    filename: str = Field(min_length=1)
    page_count: int = Field(ge=1)
    extracted_text: str = ""
    pages: list[ArtworkPage] = Field(default_factory=_empty_pages)
