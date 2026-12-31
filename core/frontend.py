import os
from pathlib import Path
import shutil
import subprocess


def build(frontend: Path) -> None:
    env = os.environ.copy()
    npm = shutil.which("npm")
    if not npm:
        # PyCharm launched from the desktop may not inherit the nvm shell setup.
        root = Path(env.get("NVM_DIR", Path.home() / ".nvm"))
        bins = (root / "versions/node").glob("v*/bin")
        candidates = [p for p in bins if (p / "npm").is_file() and (p / "node").is_file()]
        if candidates:
            node_bin = max(candidates, key=lambda p: tuple(map(int, p.parent.name[1:].split("."))))
            env["PATH"] = str(node_bin) + os.pathsep + env.get("PATH", "")
            npm = str(node_bin / "npm")
    if not npm:
        raise SystemExit("Для сборки интерфейса установите Node.js 22.12+ и npm.")
    lock = (frontend / "package-lock.json").read_bytes()
    marker = frontend / "node_modules" / ".antars-lock"
    if not marker.exists() or marker.read_bytes() != lock:
        subprocess.run([npm, "ci", "--include=dev"], cwd=frontend, env=env, check=True)
        marker.write_bytes(lock)
    subprocess.run([npm, "run", "build"], cwd=frontend, env=env, check=True)
