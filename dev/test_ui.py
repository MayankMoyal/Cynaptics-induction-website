"""Run built React components against a temporary FastAPI instance on loopback."""
import asyncio
import os
from pathlib import Path
import tempfile
import shutil
import local
import uvicorn
from alembic import command
from alembic.config import Config

async def test(runtime):
    from app.main import app
    from portal_server import attach
    config=uvicorn.Config(app,host="127.0.0.1",port=0,log_level="warning")
    sock=config.bind_socket()
    port=sock.getsockname()[1]
    # Keep lazy chunks and the entry HTML from the same build during local rebuilds.
    relative=Path("frontend/dist")
    dist=shutil.copytree(local.SOURCE/relative,runtime/relative)
    attach(app,runtime,runtime,port)
    server=uvicorn.Server(config)
    task=asyncio.create_task(server.serve(sockets=[sock]))
    try:
        while not server.started:
            if task.done():
                raise RuntimeError("Test server startup failed")
            await asyncio.sleep(.05)
        if os.getenv("CHECK_CHROME")=="1":
            proc=await asyncio.create_subprocess_exec("node","../frontend/browser-check.mjs",str(port))
            if await proc.wait():
                raise RuntimeError("Browser test failed")
        for role in ("student","admin","owner"):
            proc=await asyncio.create_subprocess_exec("node","ui-tests/check.mjs",str(port),role,str(dist))
            if await proc.wait():
                raise RuntimeError(role+" component test failed")
    finally:
        server.should_exit=True
        await task

if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=local.RUNTIME/"tmp") as folder:
        root=Path(folder)
        (root/"data").mkdir()
        os.environ.update(COMPETITION_START="0", COMPETITION_END="0",
                          DATABASE_PATH=str(root/"data/app.db"), RATE_LIMIT_DB=str(root/"data/limits.db"),
                          SCRATCH_DIR=str(root/"scratch"))
        command.upgrade(Config(str(local.BACKEND/"alembic.ini")),"head")
        asyncio.run(test(root))
