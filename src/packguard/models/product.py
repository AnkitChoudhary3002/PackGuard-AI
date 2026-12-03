from pydantic import BaseModel, ConfigDict, Field


class ProductSpecification(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_name: str = Field(min_length=1)
    category: str = Field(min_length=1)

    net_quantity: str | None = None
    brand_name: str | None = None
    manufacturer: str | None = None
    country: str | None = None
    ingredients: list[str] = Field(default_factory=list)
