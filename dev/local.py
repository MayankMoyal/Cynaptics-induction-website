"""Run the competition API locally, without Docker or evaluation workers."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent
BACKEND = SOURCE / "backend"
RUNTIME = ROOT / "runtime"
if Path(sys.prefix).resolve() != ROOT / ".venv":
    sys.exit("Use .venv/Scripts/python.exe local.py")
if not (BACKEND / "app/main.py").is_file():
    sys.exit("Missing backend directory in project root.")

for folder in ("data", "scratch", "tmp"):
    (RUNTIME / folder).mkdir(parents=True, exist_ok=True)
os.chdir(ROOT)
sys.dont_write_bytecode = True
sys.path[:0] = [str(BACKEND), str(SOURCE)]
os.environ.update(
    DEVELOPMENT="true",
    DATABASE_PATH=str(RUNTIME / "data/local.db"),
    RATE_LIMIT_DB=str(RUNTIME / "data/limits.db"),
    SCRATCH_DIR=str(RUNTIME / "scratch"),
    FIREBASE_PROJECT_ID="demo-cynaptics",
    SUPER_ADMIN_EMAIL="owner@iiti.ac.in",
    ADMIN_EMAILS="admin@iiti.ac.in",
    MAINTENANCE_WORKER="0",
    PYTHONPATH=os.pathsep.join([str(BACKEND), str(SOURCE)]),
    PYTHONDONTWRITEBYTECODE="1",
    TMP=str(RUNTIME / "tmp"),
    TEMP=str(RUNTIME / "tmp"),
    TMPDIR=str(RUNTIME / "tmp"),
)
os.environ.pop("FIREBASE_AUTH_EMULATOR_HOST", None)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--portal", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--origin", default="http://localhost:5173")
    args = parser.parse_args()
    os.environ["FRONTEND_ORIGIN"] = args.origin
    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    from app.main import app
    if args.portal:
        from portal_server import attach
        attach(app, SOURCE, RUNTIME, args.port)
    if args.check:
        from fastapi.testclient import TestClient
        with TestClient(app) as client:
            for route in ("healthz", "readyz"):
                response = client.get("/api/v1/" + route)
                response.raise_for_status()
                if response.json().get("ok") is not True:
                    raise RuntimeError(route + " failed")
                print(route, response.status_code)
        print("Startup and shutdown OK. Local database:", os.environ["DATABASE_PATH"])
        return
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=args.port)

if __name__ == "__main__":
    main()
