from fastapi import APIRouter

from store.schemas import Status

router = APIRouter()


@router.get("/health")
async def health() -> Status:
    return Status(status="ok")
