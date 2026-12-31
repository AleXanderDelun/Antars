from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from core.database import lifespan
from core.frontend import build
from store.routers import health, catalog, orders

frontend = Path(__file__).resolve().parent / "frontend"
app = FastAPI(title="Антарс — интернет-магазин спецодежды", lifespan=lifespan)
app.include_router(health.router, prefix="/api")
app.include_router(catalog.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.mount("/", StaticFiles(directory=frontend / "dist", html=True, check_dir=False))


def run():
    build(frontend)
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    run()
