import asyncio
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from admin.routers import auth, products
from admin.setup import setup
from core.database import lifespan
from core.frontend import build

root = Path(__file__).resolve().parent
frontend = root / "frontend"
app = FastAPI(title="Антарс — администрирование", lifespan=lifespan, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.include_router(auth.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.mount("/", StaticFiles(directory=frontend / "dist", html=True, check_dir=False))


def run():
    build(frontend)
    command.upgrade(Config(str(root.parent / "alembic.ini")), "head")
    asyncio.run(setup())
    uvicorn.run(app, host="127.0.0.1", port=8001)


if __name__ == "__main__":
    run()
