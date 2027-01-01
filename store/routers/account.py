import asyncio
from collections import deque
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.broker import enqueue
from core.crud import orders, commerce
from core.database import get_session
from core.models import Customer, CustomerOrder, CustomerSession, Order


async def transaction(response: Response, db: AsyncSession = Depends(get_session)):
    response.headers["Cache-Control"] = "no-store"
    async with db.begin():
        yield db


DB = Annotated[AsyncSession, Depends(transaction, scope="function")]
Auth = Annotated[str | None, Header(alias="Authorization")]
router = APIRouter(prefix="/account")
hasher = PasswordHasher()
attempts = deque()


def limit(request: Request):
    now = time()
    host = request.client.host if request.client else ""
    while attempts and attempts[0][0] < now - 60:
        attempts.popleft()
    if sum(ip == host for _, ip in attempts) >= 15:
        raise HTTPException(429, "Повторите через минуту")
    attempts.append((now, host))


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Credentials(Payload):
    email: str = Field(max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: SecretStr = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return value.lower()


class Recovery(Credentials):
    code: SecretStr = Field(min_length=16, max_length=100)


class Profile(Payload):
    name: str = Field(max_length=120)
    phone: str = Field(max_length=32, pattern=r"^[0-9+ ()-]*$")
    addresses: list[Annotated[str, Field(min_length=5, max_length=500)]] = Field(max_length=10)


class Shopping(Payload):
    revision: int = Field(ge=1)
    cart: dict[Annotated[str, Field(pattern=r"^(?:[1-9][0-9]{0,9}|demo-[0-9]+)(?::[a-f0-9]{1,32})?$", max_length=60)],
               Annotated[int, Field(ge=1, le=100)]] = Field(max_length=500)
    favorites: list[Annotated[int, Field(gt=0, le=2147483647)] |
                    Annotated[str, Field(pattern=r"^demo-[0-9]{1,4}$")]] = Field(max_length=500)


def digest(value):
    return sha256(value.encode()).hexdigest()


def public(user):
    return {k: getattr(user, k) for k in ("email", "name", "phone", "addresses", "cart", "favorites", "revision")}


def token_hash(auth):
    if not auth or not auth.startswith("Bearer "):
        raise HTTPException(401, "Войдите в личный кабинет")
    return digest(auth[7:])


async def identify(db, auth):
    user = await db.scalar(select(Customer).join(CustomerSession).where(
        CustomerSession.digest == token_hash(auth), CustomerSession.expires > int(time()), Customer.blocked.is_(False)))
    if not user:
        raise HTTPException(401, "Сеанс завершён. Войдите снова.")
    return user


async def issue(db, user):
    token = token_urlsafe(32)
    await db.execute(delete(CustomerSession).where(CustomerSession.expires <= int(time())))
    db.add(CustomerSession(digest=digest(token), customer_id=user.id, expires=int(time()) + 86400 * 14))
    return dict(token=token, profile=public(user))


@router.post("/register", status_code=201, dependencies=[Depends(limit)])
async def register(data: Credentials, db: DB):
    code = token_urlsafe(24)
    user = Customer(email=data.email, password_hash=await asyncio.to_thread(
        hasher.hash, data.password.get_secret_value()), recovery=digest(code))
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(409, "Этот адрес уже используется") from None
    enqueue(db, "customer.registered", user.id)
    return dict(await issue(db, user), code=code)


@router.post("/login", dependencies=[Depends(limit)])
async def login(data: Credentials, db: DB):
    user = await db.scalar(select(Customer).where(Customer.email == data.email))
    password = data.password.get_secret_value()
    if user and not user.blocked:
        try:
            await asyncio.to_thread(hasher.verify, user.password_hash, password)
            return await issue(db, user)
        except VerifyMismatchError:
            pass
    else:
        await asyncio.to_thread(hasher.hash, password)
    raise HTTPException(401, "Проверьте почту и пароль")


@router.post("/recover", dependencies=[Depends(limit)])
async def recover(data: Recovery, db: DB):
    code = token_urlsafe(24)
    uid = await db.scalar(update(Customer).where(Customer.email == data.email,
        Customer.recovery == digest(data.code.get_secret_value()), Customer.blocked.is_(False)).values(
        recovery=digest(code), password_hash=await asyncio.to_thread(
            hasher.hash, data.password.get_secret_value())).returning(Customer.id))
    if not uid:
        raise HTTPException(400, "Проверьте адрес и резервный код")
    await db.execute(delete(CustomerSession).where(CustomerSession.customer_id == uid))
    enqueue(db, "customer.password_changed", uid)
    return dict(await issue(db, await db.get(Customer, uid)), code=code)


@router.post("/logout", status_code=204)
async def logout(db: DB, auth: Auth = None):
    await db.execute(delete(CustomerSession).where(CustomerSession.digest == token_hash(auth)))


@router.get("")
async def profile(db: DB, auth: Auth = None):
    return public(await identify(db, auth))


@router.put("/profile")
async def edit(data: Profile, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    user.name, user.phone, user.addresses = data.name.strip(), data.phone.strip(), data.addresses
    return data


@router.put("/shopping")
async def shopping(data: Shopping, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    result = await db.execute(update(Customer).where(Customer.id == user.id,
        Customer.revision == data.revision).values(cart=data.cart, favorites=data.favorites,
                                                  revision=data.revision + 1))
    if not result.rowcount:
        raise HTTPException(409, "Корзина изменилась на другом устройстве")
    return {"revision": data.revision + 1}


@router.get("/orders")
async def history(db: DB, auth: Auth = None):
    user = await identify(db, auth)
    rows = await db.scalars(select(Order).join(CustomerOrder).where(
        CustomerOrder.customer_id == user.id).order_by(Order.id.desc()))
    return [dict(number=o.id, created=o.created, status=o.status, **commerce.totals(o), **commerce.shipment(o), version=o.version,
                 lines=o.lines, method=o.method, address=o.address) for o in rows]

class Cancel(Payload):
    version: int = Field(ge=1)


@router.post("/orders/{number}/cancel")
async def cancel(number: int, data: Cancel, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    if await commerce.owner(db, number) != user.id:
        raise HTTPException(404, "Заказ не найден")
    order = await db.get(Order, number, with_for_update=True)
    if order.status not in ("new", "confirmed"):
        orders.conflict("Отменить заказ можно до сборки. Обратитесь к менеджеру.")
    await orders.transition(db, number, "cancelled", data.version)
    return {"status": "cancelled"}
