from pydantic import model_validator, BaseModel, ConfigDict, Field, field_validator


class Detail(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=60)
    value: str = Field(min_length=1, max_length=300)


class Option(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", strict=True, from_attributes=True)
    size: str = Field(default="", max_length=32)
    height: str = Field(default="", max_length=32)
    color: str = Field(default="", max_length=64)
    stock: int = Field(ge=0, le=999_999_999)


class ProductInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", strict=True)
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)
    price_kopecks: int = Field(ge=0, le=999_999_999_999)
    discount_percent: int = Field(default=0, ge=0, le=99)
    stock: int = Field(ge=0, le=999_999_999)
    tags: list[str] = Field(default_factory=list, max_length=100)
    audience: int = Field(default=0, ge=0, le=3)
    published: bool = False
    variants: list[Option] = Field(default_factory=list, max_length=200)
    attributes: list[Detail] = Field(default_factory=list, max_length=50)
    size_guide: list[Detail] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def check_options(self):
        if self.discount_percent:
            price = (self.price_kopecks * (100 - self.discount_percent) + 50) // 100
            if not 0 < price < self.price_kopecks:
                raise ValueError("Проверьте цену со скидкой")
        if len({a.name.casefold() for a in self.size_guide}) != len(self.size_guide):
            raise ValueError("Размеры не должны повторяться")
        names = {a.name.casefold() for a in self.attributes}
        if len(names) != len(self.attributes):
            raise ValueError("Повтор названия характеристики")
        seen = set()
        for v in self.variants:
            option = tuple(s.casefold() for s in (v.size, v.height, v.color))
            if not any(option) or option in seen:
                raise ValueError("Пустой или повторный вариант")
            seen.add(option)
        if self.variants and sum(v.stock for v in self.variants) > 999_999_999:
            raise ValueError("Превышен общий остаток")
        return self

    @field_validator("sku", mode="before")
    @classmethod
    def normalize(cls, value):
        return value.upper() if isinstance(value, str) else value


class ProductUpdate(ProductInput):
    color_photos: dict[str, str] = Field(default_factory=dict, max_length=200)
    version: int = Field(ge=1)


class ProductView(ProductUpdate):
    variant_reserves: list[int]
    model_config = ConfigDict(from_attributes=True)
    id: int
    archived: bool
    reserved: int
    photos: list[str]
