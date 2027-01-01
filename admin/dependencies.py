import asyncio
from time import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.crud import sessions
from core.database import get_session
from core.media import remove_files
from core.models import Administrator, AdminSession, AuditEvent


async def transaction(session: AsyncSession = Depends(get_session)):
    cleanup = "on_failure"
    try:
        async with session.begin():
            yield session
        cleanup = "on_success"
    finally:
        if paths := session.info.get(cleanup):
            await asyncio.to_thread(remove_files, paths)


DB = Annotated[AsyncSession, Depends(transaction, scope="function")]

ROLE_SECTIONS = {
    "owner": ["dashboard","products","categories","warehouse","orders","commerce","business","customers","staff","audit","notifications"],
    "catalog": ["products","categories","warehouse"],
    "sales": ["orders","commerce","business","customers"],
    "analyst": ["dashboard"],
}


def record(db, admin, action, path):
    event = AuditEvent(admin_id=admin.id, username=admin.username, created=int(time()),
                       action=action, path=path[:300], details={})
    db.add(event)
    db.info["audit_event"] = event


def audit_details(db, details):
    if event := db.info.get("audit_event"):
        event.details = details


async def current_admin(db: DB, auth: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    admin = None
    if auth:
        admin = await db.scalar(select(Administrator).join(AdminSession).where(
            AdminSession.token_hash == sessions.digest(auth.credentials),
            AdminSession.expires_at > sessions.time(), Administrator.enabled.is_(True)))
    if not admin:
        raise HTTPException(401, "Войдите в панель", headers={"WWW-Authenticate": "Bearer"})
    return admin


CurrentAdmin = Annotated[Administrator, Depends(current_admin)]


def require_access(section):
    async def enforce(db: DB, request: Request, admin: CurrentAdmin):
        if section not in ROLE_SECTIONS.get(admin.role, []):
            raise HTTPException(403, "Недостаточно прав")
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            record(db, admin, request.method, request.url.path)
        return admin
    return enforce


async def require_token(admin: CurrentAdmin, auth: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
    return auth.credentials


AdminToken = Annotated[str, Depends(require_token)]
