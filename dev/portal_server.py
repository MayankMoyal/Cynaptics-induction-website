"""Explicit loopback-only integration harness. Never imports student code."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
import logging
import os
import secrets
import time

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import dispatcher, maintenance, main
from app.evaluator import worker, rescore
from app.integrity import rescan


class FixtureEngine:
    def run(self, jid, device, stage, directory, stop):
        if stage == "FINGERPRINTING":
            return None
        if stage == "INSTALLING":
            (directory/"environment"/"venv").mkdir(exist_ok=True)
        if stage == "RUNNING":
            time.sleep(1)
            labels = main.cfg.classes
            rows = [f"{i},{labels[(i + int((i+jid)%5==0))%len(labels)]}" for i in range(60)]
            (directory/"output"/"predictions.csv").write_text("image_id,predicted_label\n"+"\n".join(rows)+"\n")
        return {"peak_gpu_mem_mb":0, "simulated":True}

    def clean_owned(self, folder):
        # Local scratch files already belong to the launcher.
        pass


async def process(runtime):
    db, cfg = main.db, main.cfg
    engine = FixtureEngine()
    async with db.begin() as c:
        await c.execute(text("UPDATE jobs SET status='QUEUED',locked_by=NULL,lease_until=NULL WHERE status='RUNNING'"))
    with ThreadPoolExecutor(1) as pool:
        while True:
            try:
                if await rescore.refresh(db,cfg,runtime):
                    if not await worker.step(pool):
                        job = await dispatcher.claim("cpu")
                        if job:
                            await dispatcher.process(engine,job,"cpu")
                async with db.begin() as c:
                    await c.execute(text("""UPDATE jobs SET worker_state='CLEAN'
                        WHERE status IN ('DONE','CANCELLED') AND worker_state IS NULL"""))
                await maintenance.cycle(db,cfg,main.submissions.scratch)
                await rescan(db,cfg,main.submissions.baseline)
            except Exception:
                logging.exception("Local simulation failed")
            await asyncio.sleep(1)


def attach(app, root, runtime, port):
    if not main.cfg.development or main.cfg.firebase_project_id!="demo-cynaptics":
        raise RuntimeError("Development accounts require an isolated demo project")
    dist = root/"frontend"/"dist"
    truth = runtime/"local-labels.csv"
    truth.write_text("image_id,label\n"+"".join(f"{i},{main.cfg.classes[i%len(main.cfg.classes)]}\n" for i in range(60)))
    os.environ["GROUND_TRUTH"] = str(truth)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1","testserver"])
    tokens = {name:secrets.token_urlsafe(32) for name in ("student","admin","owner")}

    def verify(token, _):
        name = next((k for k,v in tokens.items() if v==token),None)
        if not name:
            raise ValueError("Expired local session")
        return dict(sub="local-"+name,email=name+"@iiti.ac.in",email_verified=True,
                    firebase={"sign_in_provider":"google.com"})

    app.state.development_verifier = verify

    @app.post("/local/login",include_in_schema=False)
    async def login(request:Request,body:dict[str,str]):
        email=body.get("email","").strip().lower()
        name=next((key for key in tokens if email==key+"@iiti.ac.in"),None)
        if (not name or request.client.host!="127.0.0.1"
            or request.headers.get("origin") not in {f"http://127.0.0.1:{port}",f"http://localhost:{port}"}
            or request.headers.get("x-local-login")!="1"):
            raise HTTPException(403)
        return {"token":tokens[name]}

    previous = app.router.lifespan_context
    @asynccontextmanager
    async def lifespan(application):
        async with previous(application):
            task = asyncio.create_task(process(runtime))
            try:
                yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
    app.router.lifespan_context = lifespan

    @app.get("/",include_in_schema=False)
    @app.get("/index.html",include_in_schema=False)
    @app.get("/admin.html",include_in_schema=False)
    def page(request:Request):
        name = "admin.html" if request.url.path=="/admin.html" else "index.html"
        html = (dist/name).read_text(encoding="utf8")
        return HTMLResponse(html.replace("<head>",'<head><meta name="local-testing" content="1">'),
                            headers={"Cache-Control":"no-store"})
    app.mount("/",StaticFiles(directory=dist))
