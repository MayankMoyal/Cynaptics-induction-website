"""Loopback-only Firebase tests with isolated data and no local login endpoint."""
import argparse
import html
import json
import os
import re
import tempfile
from pathlib import Path
import local
import uvicorn
from dotenv import dotenv_values
from alembic import command
from alembic.config import Config
from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware


def live_settings(path):
    data = dotenv_values(path, encoding="utf-8-sig", interpolate=False)
    keys = {"apiKey": "VITE_FIREBASE_API_KEY", "authDomain": "VITE_FIREBASE_AUTH_DOMAIN",
            "projectId": "VITE_FIREBASE_PROJECT_ID", "appId": "VITE_FIREBASE_APP_ID"}
    web = {field: (data.get(name) or "").strip() for field, name in keys.items()}
    missing = [name for field, name in keys.items() if not web[field]]
    if missing:
        raise ValueError("Missing .env settings: " + ", ".join(missing))
    if web["projectId"].startswith("demo-"):
        raise ValueError("Live tests require a real Firebase project")
    owner = (data.get("SUPER_ADMIN_EMAIL") or "").strip().lower()
    if owner and not re.fullmatch(r"[^@\s]+@iiti\.ac\.in", owner):
        raise ValueError("Use an institute Owner email or leave SUPER_ADMIN_EMAIL blank")
    return web, owner


def create(runtime, live=False, port=8001):
    if live:
        web, owner = live_settings(local.ROOT / ".env")
        values = dotenv_values(local.ROOT / ".env",encoding="utf-8-sig",interpolate=False)
        for key in ("R2_ACCOUNT_ID","R2_BUCKET","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","SDK_ENABLED","SDK_UPLOADS","GOOGLE_APPLICATION_CREDENTIALS"):
            if values.get(key):
                os.environ[key]=values[key]
        os.environ.update(SUPER_ADMIN_EMAIL=owner,ADMIN_EMAILS="")
        os.environ.pop("FIREBASE_AUTH_EMULATOR_HOST",None)
    else:
        web=dict(apiKey="demo-key",authDomain="demo-cynaptics.firebaseapp.com",
                 appId="1:123456789:web:123456789",projectId="demo-cynaptics")
        os.environ["FIREBASE_AUTH_EMULATOR_HOST"]="127.0.0.1:9099"
    (runtime/"data").mkdir(parents=True,exist_ok=True)
    os.environ.update(FIREBASE_PROJECT_ID=web["projectId"],ALLOW_NON_INSTITUTE_ADMINS="false",
                      DATABASE_PATH=str(runtime/"data/app.db"),RATE_LIMIT_DB=str(runtime/"data/limits.db"),
                      SCRATCH_DIR=str(runtime/"scratch"),FRONTEND_ORIGIN=f"http://127.0.0.1:{port}")
    command.upgrade(Config(str(local.BACKEND/"alembic.ini")),"head")
    from app.main import app
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])
    dist=local.SOURCE/"frontend/dist"
    payload=html.escape(json.dumps(dict(web=web,emulator=not live)))

    @app.get("/",include_in_schema=False)
    @app.get("/index.html",include_in_schema=False)
    @app.get("/admin.html",include_in_schema=False)
    def page(request:Request):
        name="admin.html" if request.url.path=="/admin.html" else "index.html"
        body=(dist/name).read_text(encoding="utf8")
        return HTMLResponse(body.replace("<head>",f'<head><meta name="firebase-test" content="{payload}">'),
                            headers={"Cache-Control":"no-store"})
    app.mount("/",StaticFiles(directory=dist))
    return app


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    port=8002 if args.live else 8001
    with tempfile.TemporaryDirectory(dir=local.RUNTIME/"tmp",prefix="auth-") as tmp:
        uvicorn.run(create(Path(tmp),args.live,port),host="127.0.0.1",port=port)
