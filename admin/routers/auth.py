import asyncio
from collections import deque
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from admin.dependencies import AdminToken, DB, CurrentAdmin, ROLE_SECTIONS, record
from core.config import settings
from core.crud import sessions
from core.models import Administrator
from sqlalchemy import select

router = APIRouter()
hasher = PasswordHasher()
attempts: deque[float] = deque()


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(default="admin", pattern=r"^[a-z0-9_-]{1,40}$")
    password: SecretStr = Field(min_length=1, max_length=128)


@router.post("/login")
async def login(data: Login, response: Response, db: DB):
    now = monotonic()
    while attempts and attempts[0] <= now - 60:
        attempts.popleft()
    if len(attempts) >= 5:
        raise HTTPException(429, "Повторите вход через минуту")
    attempts.append(now)
    admin = await db.scalar(select(Administrator).where(Administrator.username == data.username, Administrator.enabled.is_(True)))
    stored = admin.password_hash if admin else None
    if not stored:
        await asyncio.to_thread(hasher.hash, data.password.get_secret_value())
        raise HTTPException(401, "Неверный логин или пароль")
    try:
        await asyncio.to_thread(hasher.verify, stored, data.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401, "Неверный логин или пароль") from None
    attempts.clear()
    response.headers["Cache-Control"] = "no-store"
    record(db, admin, "LOGIN", "/api/login")
    return {"token": await sessions.issue(db, admin.id, settings.admin_session_seconds)}


@router.post("/logout", status_code=204)
async def logout(token: AdminToken, db: DB, admin: CurrentAdmin):
    record(db, admin, "LOGOUT", "/api/logout")
    await sessions.revoke(db, token)

@router.get("/me")
async def me(admin: CurrentAdmin, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return dict(id=admin.id, username=admin.username, role=admin.role, sections=ROLE_SECTIONS.get(admin.role, []))
