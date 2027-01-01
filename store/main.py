from pathlib import Path
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from core.database import lifespan as database_lifespan
from core.cache import open_cache, close_cache
from core.frontend import build
from store.routers import health, catalog, orders, account, business

frontend = Path(__file__).resolve().parent / "frontend"
@asynccontextmanager
async def lifespan(app):
    async with database_lifespan(app):
        await open_cache()
        try:
            yield
        finally:
            await close_cache()


app = FastAPI(title="Антарс — интернет-магазин спецодежды", lifespan=lifespan)
app.include_router(health.router, prefix="/api")
app.include_router(catalog.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(account.router, prefix="/api")
app.include_router(business.router, prefix="/api")


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(status_code=422, content={"detail": "Проверьте заполненные поля"})


app.mount("/", StaticFiles(directory=frontend / "dist", html=True, check_dir=False))


def run():
    build(frontend)
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    run()
