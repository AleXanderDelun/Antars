import asyncio
import secrets
from collections import deque
from getpass import getpass
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import Session, engine, get_session
from core.models import Administrator

router = APIRouter()
hasher = PasswordHasher()
sessions: dict[str, float] = {}
attempts: deque[float] = deque()


async def setup():
    try:
        async with Session() as db:
            if await db.get(Administrator, 1):
                return
            password = getpass("Задайте пароль администратора (12–128 символов): ")
            if not 12 <= len(password) <= 128 or not password.strip():
                raise SystemExit("Пароль должен содержать от 12 до 128 символов.")
            if password != getpass("Повторите пароль: "):
                raise SystemExit("Пароли не совпадают.")
            db.add(Administrator(id=1, password_hash=hasher.hash(password)))
            await db.commit()
    finally:
        await engine.dispose()


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=128)


async def require_token(auth: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    if not auth or sessions.get(auth.credentials, 0) <= monotonic():
        raise HTTPException(401, "Войдите в панель")
    return auth.credentials


@router.post("/login")
async def login(data: Login, response: Response, db: AsyncSession = Depends(get_session)):
    now = monotonic()
    while attempts and attempts[0] <= now - 60:
        attempts.popleft()
    if len(attempts) >= 5:
        raise HTTPException(429, "Повторите вход через минуту")
    attempts.append(now)
    admin = await db.get(Administrator, 1)
    if not admin:
        raise HTTPException(503, "Создайте администратора через main.py")
    try:
        await asyncio.to_thread(hasher.verify, admin.password_hash, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Неверный пароль") from None
    attempts.clear()
    for key, expiry in list(sessions.items()):
        if expiry <= monotonic():
            del sessions[key]
    token = secrets.token_urlsafe(32)
    sessions[token] = monotonic() + 8 * 3600
    response.headers["Cache-Control"] = "no-store"
    return {"token": token}


@router.post("/logout", status_code=204)
async def logout(token: str = Depends(require_token)):
    sessions.pop(token, None)
