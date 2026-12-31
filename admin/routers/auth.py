import asyncio
from collections import deque
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from admin.dependencies import AdminToken, DB
from core.config import settings
from core.crud import sessions

router = APIRouter()
hasher = PasswordHasher()
attempts: deque[float] = deque()


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: SecretStr = Field(min_length=1, max_length=128)


@router.post("/login")
async def login(data: Login, response: Response, db: DB):
    now = monotonic()
    while attempts and attempts[0] <= now - 60:
        attempts.popleft()
    if len(attempts) >= 5:
        raise HTTPException(429, "Повторите вход через минуту")
    attempts.append(now)
    stored = await sessions.password_hash(db, 1)
    if not stored:
        raise HTTPException(503, "Создайте администратора через main.py")
    try:
        await asyncio.to_thread(hasher.verify, stored, data.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401, "Неверный пароль") from None
    attempts.clear()
    response.headers["Cache-Control"] = "no-store"
    return {"token": await sessions.issue(db, 1, settings.admin_session_seconds)}


@router.post("/logout", status_code=204)
async def logout(token: AdminToken, db: DB):
    await sessions.revoke(db, token)
