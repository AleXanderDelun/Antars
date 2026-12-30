from fastapi import FastAPI

from app.schemas import Status
from core.database import lifespan

app = FastAPI(title="Антарс — интернет-магазин спецодежды", lifespan=lifespan)


@app.get("/")
async def root() -> Status:
    return Status(status="ok")
