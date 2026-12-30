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


def main() -> None:
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("Для сборки интерфейса установите Node.js 22.12+ и npm.")
    lock = (FRONTEND / "package-lock.json").read_bytes()
    marker = FRONTEND / "node_modules" / ".antars-lock"
    if not marker.exists() or marker.read_bytes() != lock:
        subprocess.run([npm, "ci", "--include=dev"], cwd=FRONTEND, check=True)
        marker.write_bytes(lock)
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
