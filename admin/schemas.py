from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", strict=True)
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    price_kopecks: int = Field(ge=0, le=999_999_999_999)
    stock: int = Field(ge=0, le=999_999_999)
    tags: list[str] = Field(default_factory=list, max_length=100)
    audience: int = Field(default=0, ge=0, le=3)
    published: bool = False

    @field_validator("sku", mode="before")
    @classmethod
    def normalize(cls, value):
        return value.upper() if isinstance(value, str) else value


class ProductUpdate(ProductInput):
    version: int = Field(ge=1)


class ProductView(ProductUpdate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    archived: bool
    photos: list[str]
