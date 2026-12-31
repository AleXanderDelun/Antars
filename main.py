import argparse
import asyncio
from pathlib import Path
import shutil
import subprocess

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.schemas import Status
from core.database import lifespan

FRONTEND = Path(__file__).resolve().parent / "frontend"
app = FastAPI(title="Антарс — интернет-магазин спецодежды", lifespan=lifespan)


@app.get("/api/health")
async def health() -> Status:
    return Status(status="ok")


app.mount("/", StaticFiles(directory=FRONTEND / "dist", html=True, check_dir=False))


def build(admin: bool) -> None:
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("Для сборки интерфейса установите Node.js 22.12+ и npm.")
    lock = (FRONTEND / "package-lock.json").read_bytes()
    marker = FRONTEND / "node_modules" / ".antars-lock"
    if not marker.exists() or marker.read_bytes() != lock:
        subprocess.run([npm, "ci", "--include=dev"], cwd=FRONTEND, check=True)
        marker.write_bytes(lock)
    command = [npm, "run", "build"]
    if admin:
        command.extend(["--", "admin", "--outDir", "../../admin/dist", "--emptyOutDir"])
    subprocess.run(command, cwd=FRONTEND, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("service", nargs="?", choices=["store", "admin"], default="store")
    admin = parser.parse_args().service == "admin"
    build(admin)
    if admin:
        from alembic import command
        from alembic.config import Config
        from admin.api import app as panel
        from admin.auth import setup

        command.upgrade(Config(str(FRONTEND.parent / "alembic.ini")), "head")
        asyncio.run(setup())
        uvicorn.run(panel, host="127.0.0.1", port=8001)
        return
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
