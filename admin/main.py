import asyncio
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from admin.routers import auth, products, categories, photos, orders, commerce, business, backoffice, excel
from admin.setup import setup
from core.database import lifespan
from core.frontend import build

root = Path(__file__).resolve().parent
frontend = root / "frontend"
app = FastAPI(title="Антарс — администрирование", lifespan=lifespan, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Never echo submitted credentials or raw input in validation responses.
    return JSONResponse(status_code=422, content={"detail": "Проверьте поля формы"})


@app.middleware("http")
async def protect_api_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.include_router(auth.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(categories.router, prefix="/api")
app.include_router(photos.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(commerce.router, prefix="/api")
app.include_router(business.router, prefix="/api")
app.include_router(backoffice.router, prefix="/api")
app.include_router(excel.router, prefix="/api")
app.mount("/", StaticFiles(directory=frontend / "dist", html=True, check_dir=False))


def run():
    build(frontend)
    command.upgrade(Config(str(root.parent / "alembic.ini")), "head")
    asyncio.run(setup())
    uvicorn.run(app, host="127.0.0.1", port=8001)


if __name__ == "__main__":
    run()
