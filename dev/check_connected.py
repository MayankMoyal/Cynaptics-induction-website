"""Run inside the local Firebase Auth emulator. Never touch the development database."""

import asyncio
import hashlib
import io
import json
import os
import tempfile
import time
from contextlib import suppress
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import cynaptics
import firebase_portal
import httpx
import local
import uvicorn


async def run(root):
    os.environ.update(
        COMPETITION_START="0", COMPETITION_END="0", SDK_ENABLED="1", SDK_UPLOADS="1"
    )
    app = firebase_portal.create(root)
    from app import datasets, main
    from portal_server import process

    assert main.cfg.development and main.cfg.firebase_project_id == "demo-cynaptics"
    assert Path(main.cfg.database_path).parent == root / "data"
    labels = root / "labels.csv"
    labels.write_text(
        "image_id,label\n"
        + "".join(
            f"{i},{main.cfg.classes[i % len(main.cfg.classes)]}\n" for i in range(60)
        )
    )
    os.environ["GROUND_TRUTH"] = str(labels)
    origin = "http://127.0.0.1:8001"
    config = uvicorn.Config(app, host="127.0.0.1", port=8001, log_level="warning")
    sock = config.bind_socket()
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve(sockets=[sock]))
    worker = proc = None
    try:
        while not server.started:
            if serving.done():
                raise RuntimeError("Server did not start")
            await asyncio.sleep(0.05)
        worker = asyncio.create_task(process(root))
        folder = local.SOURCE / "frontend"
        auth = await asyncio.create_subprocess_exec(
            "node", str(folder / "firebase-auth.test.mjs")
        )
        assert await auth.wait() == 0
        data = io.BytesIO()
        with ZipFile(data, "w") as z:
            z.writestr("train/test.txt", "local fixture")
        blob = data.getvalue()
        sha = hashlib.sha256(blob).hexdigest()

        def storage(version, sign=False):
            assert version == "pilot"
            return len(blob), "fixture", "https://storage.invalid/pilot.zip"

        def stream(method, url, **kw):
            assert method == "GET" and url == "https://storage.invalid/pilot.zip"
            assert "Authorization" not in kw["headers"]
            from contextlib import nullcontext

            return nullcontext(httpx.Response(200, content=blob))

        loop = asyncio.get_running_loop()
        link = loop.create_future()

        def open_browser(url):
            loop.call_soon_threadsafe(link.set_result, url)

        async def read(expected):
            value = await asyncio.wait_for(proc.stdout.readline(), 45)
            assert value.decode().strip() == expected, (expected, value)

        with (
            cynaptics.Client(
                origin, state=root / "state", progress=lambda s: None
            ) as sdk,
            patch.object(datasets, "storage", storage),
            patch("webbrowser.open", open_browser),
            patch.object(sdk, "_store"),
        ):
            login = asyncio.create_task(asyncio.to_thread(sdk.login))
            try:
                url = await asyncio.wait_for(link, 8)
                proc = await asyncio.create_subprocess_exec(
                    "node",
                    str(folder / "connected-check.mjs"),
                    url,
                    sha,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                )
                await read("approved")
                account = await asyncio.wait_for(login, 10)
                assert account["email"] == "authcheck@iiti.ac.in"
                await read("published")
                with patch("httpx.stream", stream):
                    dest = await asyncio.to_thread(sdk.download, root / "dataset")
                    assert (dest / "train/test.txt").read_text() == "local fixture"
                print(
                    "PASS Firebase login, browser approval, Owner publication and SDK download (storage fixture)"
                )
                await read("uploaded")

                def complete():
                    for _ in range(60):
                        result = sdk.status()
                        if result["status"] == "COMPLETED":
                            return result
                        time.sleep(0.5)
                    raise AssertionError(result["status"])

                first = await asyncio.to_thread(complete)
                assert first["id"] == 1 and first["public_score"] is not None
                source = root / "solution"
                with ZipFile("example-submission.zip") as z:
                    z.extractall(source)
                source = next(source.rglob("predictor.py")).parent
                with (source / "predictor.py").open("a") as file:
                    file.write("\nPILOT = 42\n")
                receipt = await asyncio.to_thread(sdk.submit, source)
                second = await asyncio.to_thread(complete)
                assert second["id"] == receipt["id"] == 2
                me = await asyncio.to_thread(sdk.me)
                board = await asyncio.to_thread(sdk.leaderboard)
                assert (
                    me["quota"]["remaining"] == 1
                    and me["rank"] == board[0]["rank"] == 1
                )
                assert me["submissions"] == 2 and board[0]["score"] == max(
                    first["public_score"], second["public_score"]
                )
                proc.stdin.write(
                    (
                        json.dumps(
                            dict(
                                scores=[first["public_score"], second["public_score"]],
                                me=me,
                            )
                        )
                        + "\n"
                    ).encode()
                )
                await proc.stdin.drain()
                await read("revoked")
                try:
                    await asyncio.to_thread(sdk.history)
                except cynaptics.Error as e:
                    assert e.status == 401
                else:
                    raise AssertionError("Revoked token accepted")
                assert await proc.wait() == 0
                print(
                    "PASS two-way Chrome and SDK history, scores, quota, leaderboard and revocation"
                )
            finally:
                if not login.done():
                    login.cancel()
                if proc and proc.returncode is None:
                    proc.kill()
                    await proc.wait()
    finally:
        if worker:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker
        server.should_exit = True
        await serving


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=local.RUNTIME / "tmp") as path:
        asyncio.run(run(Path(path)))
