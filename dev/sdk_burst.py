"""Isolated HTTP contract load test with simulated identities and no GPU jobs."""

import asyncio
import io
import os
import tempfile
import time
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import httpx
import local
from alembic import command
from alembic.config import Config
from sqlalchemy import text


async def run(root):
    from app import main, sdk

    assert main.cfg.development and main.cfg.firebase_project_id == "demo-cynaptics"
    assert Path(main.cfg.database_path).parent == root
    async with (
        main.lifespan(main.app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app),
            base_url="http://localhost/api/v1/",
        ) as client,
    ):
        accounts = []
        async with main.db.begin() as c:
            for i in range(500):
                uid = f"pilot{i}"
                await c.execute(
                    text("""INSERT INTO users(uid,email,display_name,full_name,roll_number)
                    VALUES(:uid,:email,:uid,:uid,:uid)"""),
                    dict(uid=uid, email=uid + "@iiti.ac.in"),
                )
                token = f"cyn_demo{i}"
                await c.execute(
                    text("""INSERT INTO sdk_sessions VALUES
                    (:uid,:uid,:email,:uid,unixepoch(),unixepoch(),unixepoch()+3600,'test')"""),
                    dict(uid=uid, email=uid + "@iiti.ac.in"),
                )
                await c.execute(
                    text("INSERT INTO sdk_access VALUES(:token,:uid,unixepoch()+3600)"),
                    dict(uid=uid, token=sdk.digest(token)),
                )
                accounts.append({"Authorization": "Bearer " + token})

        async def scenario(name, n, fn):
            async def timed(i):
                start = time.monotonic()
                try:
                    result = await fn(i)
                except httpx.HTTPStatusError as e:
                    result = str(e.response.status_code)
                except Exception as e:
                    result = type(e).__name__ + " " + str(e).splitlines()[0][:120]
                return result, time.monotonic() - start

            start = time.monotonic()
            results = await asyncio.gather(*(timed(i) for i in range(n)))
            times = sorted(t for _, t in results)
            print(
                name,
                n,
                "total %.2fs p95 %.2fs"
                % (time.monotonic() - start, times[int(0.95 * n) - 1]),
                Counter("ok" if isinstance(v, int) else v for v, _ in results),
                flush=True,
            )
            assert all(isinstance(v, int) for v, _ in results)
            return [v for v, _ in results]

        async def poll(i):
            r = await client.get("me/status", headers=accounts[i])
            return r.raise_for_status().status_code

        for n in (200, 500):
            await scenario("status", n, poll)
        mb = int(os.getenv("SDK_FIXTURE_MB", "1"))
        assert 1 <= mb <= 300
        gate = asyncio.Semaphore(12)

        async def upload(i):
            headers = accounts[i]
            async with gate:
                buf = io.BytesIO()
                with ZipFile(buf, "w") as z:
                    z.writestr(
                        "manifest.yaml",
                        "schema_version: 1\nframework: pytorch\nweights: weights/model.pt\ninput_size: [32,32]\ndescription: pilot",
                    )
                    z.writestr("requirements.txt", "")
                    z.writestr(
                        "predictor.py",
                        f"class Predictor:\n def __init__(self): pass\n def predict(self,x): return {i}",
                    )
                    z.writestr(
                        "weights/model.pt", bytes(mb * 1024**2 - 1024) + str(i).encode()
                    )
                r = await client.post(
                    "uploads/init", headers=headers, json={"size_bytes": buf.tell()}
                )
                info = r.raise_for_status().json()
                path = "uploads/" + info["id"]
                buf.seek(0)
                part = 0
                while chunk := buf.read(info["chunk_size"]):
                    r = await client.put(
                        f"{path}/chunks/{part}", headers=headers, content=chunk
                    )
                    r.raise_for_status()
                    part += 1
                buf.close()
                del chunk
            r = await client.post(path + "/complete", headers=headers)
            return r.raise_for_status().json()["id"]

        ids = await scenario("upload through admission", 300, upload)
        async with main.db.connect() as c:
            for table in ("jobs", "submissions"):
                assert (
                    await c.scalar(text("SELECT count(*) FROM " + table))
                    == len(set(ids))
                    == 300
                )
            assert await c.scalar(text("SELECT sum(counted) FROM submissions")) == 300
        print(
            "Scratch after admission (MiB)",
            sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) // 1024**2,
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=local.RUNTIME / "tmp") as folder:
        root = Path(folder)
        os.environ.update(
            DATABASE_PATH=str(root / "pilot.db"),
            RATE_LIMIT_DB=str(root / "limits.db"),
            COMPETITION_START="0",
            COMPETITION_END="0",
            SCRATCH_DIR=str(root / "scratch"),
        )
        command.upgrade(Config(str(local.BACKEND / "alembic.ini")), "head")
        asyncio.run(run(root))
