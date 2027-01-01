from typing import Annotated, Literal

from pydantic import Field, model_validator

from .order import Checkout, Input, Line


class Details(Input):
    name: str = Field(min_length=2, max_length=160)
    inn: str = Field(pattern=r"^(?:[0-9]{10}|[0-9]{12})$")
    kpp: str = Field(default="", pattern=r"^(?:[0-9]{9})?$")
    ogrn: str = Field(default="", pattern=r"^(?:[0-9]{13}|[0-9]{15})?$")
    address: str = Field(min_length=5, max_length=500)


class OrganizationData(Details):
    contact: str = Field(min_length=2, max_length=120)
    phone: str = Field(max_length=32, pattern=r"^\+?[0-9 ()-]+$")
    version: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def phone_length(self):
        if not 10 <= sum(c.isdigit() for c in self.phone) <= 15:
            raise ValueError("Проверьте телефон")
        return self


class SellerData(Details):
    bank: str = Field(min_length=2, max_length=160)
    bik: str = Field(pattern=r"^[0-9]{9}$")
    account: str = Field(pattern=r"^[0-9]{20}$")
    correspondent: str = Field(pattern=r"^[0-9]{20}$")
    tax_note: str = Field(min_length=1, max_length=160)


class RequestedLine(Input):
    product_id: int = Field(gt=0, le=2147483647)
    variant: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    quantity: int = Field(ge=1, le=10000)


class RequestData(Input):
    method: Literal["pickup", "delivery"]
    address: str = Field(default="", max_length=500)
    comment: str = Field(default="", max_length=1000)
    lines: list[RequestedLine] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def valid(self):
        if self.method == "pickup":
            self.address = ""
        elif len(self.address) < 5:
            raise ValueError("Укажите адрес")
        if len({(l.product_id,l.variant) for l in self.lines}) != len(self.lines):
            raise ValueError("Повтор позиции")
        return self


class WholesaleLine(Line):
    quantity: int = Field(ge=1, le=10000)


class WholesaleCheckout(Checkout):
    lines: list[WholesaleLine] = Field(min_length=1, max_length=50)


class OfferData(Input):
    version: int = Field(ge=1)
    prices: list[Annotated[int, Field(ge=0, le=999999999999)]] = Field(min_length=1, max_length=50)
    delivery_fee: int = Field(ge=0, le=999999999999)
    valid_days: int = Field(ge=1, le=90)
    terms: str = Field(default="", max_length=1000)


class Version(Input):
    version: int = Field(ge=1)


class Verify(Version):
    verified: bool
