import asyncio
from core.media import remove_files
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from core.crud import sessions
from core.database import get_session


async def transaction(session: AsyncSession = Depends(get_session)):
    # End the transaction before FastAPI sends a success response.
    cleanup = "on_failure"
    try:
        async with session.begin():
            yield session
        cleanup = "on_success"
    finally:
        if paths := session.info.get(cleanup):
            await asyncio.to_thread(remove_files, paths)


DB = Annotated[AsyncSession, Depends(transaction, scope="function")]


async def require_token(db: DB, auth: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    if not auth or not await sessions.active(db, auth.credentials):
        raise HTTPException(401, "Войдите в панель", headers={"WWW-Authenticate": "Bearer"})
    return auth.credentials


AdminToken = Annotated[str, Depends(require_token)]
