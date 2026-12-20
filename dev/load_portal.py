"""Simulate many students using the portal at once against an isolated API with synthetic identities.

Each simulated student signs in, saves a profile, then polls exactly what the React portal polls
(connected.jsx): every 20 s on public pages, every 60 s on My info/Submit, with ETag revalidation.
A share of students also uploads a submission through the real chunked upload and validator.

  python -B load_portal.py --students 300 --seconds 90
  python -B load_portal.py --students 500 --speed 3      # 3x faster polling than real browsers
  python -B load_portal.py --students 100 --cpus 0,1      # Linux: pin the API like WEB_CPUSET
  python -B load_portal.py --students 300 --burst 200 --zip-mb 5   # 200 press Submit at the same instant

Loopback only. Uses a temporary database. Never point it at a real deployment.
"""
import argparse
import asyncio
import io
import os
import random
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter, defaultdict
from contextlib import AsyncExitStack
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "Cynaptics induction website"
if not (SOURCE / "backend").is_dir():
    SOURCE = ROOT.parent
BACKEND = SOURCE / "backend"
ZIP = (ROOT / "example-submission.zip").read_bytes()

APP = '''
from app.main import app, cfg
assert cfg.development and cfg.firebase_project_id == "demo-cynaptics", "Load tests need the isolated demo project"
def verify(token, _):
    if not token.startswith("load-") or not token[5:].isdigit():
        raise ValueError("Unknown load-test identity")
    return dict(sub=token, email=token.replace("-", "") + "@iiti.ac.in", email_verified=True,
                firebase={"sign_in_provider": "google.com"}, auth_time=0)
app.state.development_verifier = verify
'''

PUBLIC = ["competition", "quota", "leaderboard", "announcements"]
PERSONAL = ["competition", "quota", "leaderboard", "me/status", "submissions", "announcements",
            "notifications", "results", "me"]


def solution(n, mb):
    """The starter solution plus this student's own weights, so every ZIP is distinct like real work."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(ZIP)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in src.infolist():
            z.writestr(item, src.read(item))
        z.writestr("submission/weights/extra.bin", random.Random(n).randbytes(max(1, int(mb * 1024**2))),
                   compress_type=zipfile.ZIP_STORED)
    return out.getvalue()


class Stats:
    def __init__(self):
        self.latency = defaultdict(list)
        self.status = Counter()
        self.failures = Counter()
        self.accepted = []
        self.errors = Counter()
        self.rejected = Counter()

    def add(self, kind, seconds, status):
        self.latency[kind].append(seconds * 1000)
        self.status[status] += 1
        if status >= 400 or status == 0:
            self.failures[(kind, status)] += 1


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * p))] if values else 0


async def call(client, stats, kind, method, path, **kw):
    start = time.perf_counter()
    try:
        r = await client.request(method, "/api/v1/" + path, **kw)
        stats.add(kind, time.perf_counter() - start, r.status_code)
        return r
    except httpx.HTTPError as exc:
        stats.add(kind, time.perf_counter() - start, 0)
        stats.errors[(kind, type(exc).__name__)] += 1
        return None


async def student(n, client, stats, end, args):
    h = {"Authorization": f"Bearer load-{n}"}
    await asyncio.sleep(random.uniform(0, args.ramp))
    await call(client, stats, "sign-in", "GET", "me", headers=h)
    await call(client, stats, "profile", "PATCH", "me", headers=h,
               json=dict(full_name=f"Load Student {n}", display_name=f"Load {n}", roll_number=f"LOAD{n:04d}"))
    personal = n % 2 == 0
    if args.burst:
        args.arrived += 1
        if args.arrived == args.students:
            args.ready.set()
        uploader = asyncio.create_task(submit(n, h, client, stats, args)) if n <= args.burst else None
    else:
        uploader = asyncio.create_task(submit(n, h, client, stats, args)) if n % 10 == 0 else None
    tags = {}
    while time.monotonic() < end:
        paths = PERSONAL if personal else PUBLIC

        async def poll(p):
            headers = dict(h, **({"If-None-Match": tags[p]} if p in tags else {}))
            r = await call(client, stats, "poll", "GET", p, headers=headers)
            if r is not None and r.headers.get("etag"):
                tags[p] = r.headers["etag"]
        await asyncio.gather(*(poll(p) for p in paths))
        if not personal:
            await call(client, stats, "stats", "GET", "competition/stats")
        period = (60 if personal else 20) / args.speed
        await asyncio.sleep(max(0, min(random.uniform(.8 * period, 1.2 * period), end - time.monotonic())))
    if uploader:
        await uploader


async def submit(n, h, client, stats, args):
    """One submission per uploader. In burst mode every uploader presses Submit at the same instant."""
    data = args.zips.get(n) or solution(n, args.zip_mb)
    if args.burst:
        await args.go.wait()
    else:
        await asyncio.sleep(random.uniform(2, max(3, args.seconds / 2)))
    start = time.perf_counter()
    r = await call(client, stats, "upload", "POST", "uploads/init", headers=h, json={"size_bytes": len(data)})
    if r is None or r.status_code != 200:
        return
    key, step = r.json()["id"], r.json()["chunk_size"]
    count = max(1, -(-len(data) // step))

    async def put(i):
        # Same policy as console/lib/upload.ts putChunk: retry network, 400, 413, 429 and 5xx.
        for attempt in range(1, 6):
            r = await call(client, stats, "upload", "PUT", f"uploads/{key}/chunks/{i}", headers=h,
                           content=data[i * step:(i + 1) * step])
            if r is not None and r.status_code == 200:
                return
            if r is not None and r.status_code not in (400, 413, 429) and r.status_code < 500:
                return
            await asyncio.sleep(min(8, .5 * 2 ** (attempt - 1)) + random.random() / 4)

    pending = list(range(count))

    async def worker():
        while pending:
            await put(pending.pop(0))
    await asyncio.gather(*(worker() for _ in range(min(3, count))))
    for attempt in range(1, 9):
        # Same policy as uploadSubmission: resend a missing chunk, wait out busy answers, back off on errors.
        r = await call(client, stats, "validate+queue", "POST", f"uploads/{key}/complete", headers=h, timeout=300)
        if r is not None and r.status_code == 202:
            stats.accepted.append(time.perf_counter() - start)
            return
        missing = r is not None and r.status_code == 409 and "missing chunk" in r.text.lower()
        if missing:
            await put(int(r.json()["error"]["message"].split()[-1]))
        elif r is not None and r.status_code in (429, 503) and r.headers.get("retry-after"):
            await asyncio.sleep(int(r.headers["retry-after"]))
        elif r is None or r.status_code >= 500:
            await asyncio.sleep(min(8, .8 * 2 ** (attempt - 1)))
        else:
            stats.rejected[r.status_code] += 1
            return


def stop_server(proc):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        # The venv launcher can otherwise leave Uvicorn holding the database open.
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       check=True, capture_output=True)
    else:
        proc.terminate()
    proc.wait(10)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--students", type=int, default=300)
    parser.add_argument("--seconds", type=int, default=90)
    parser.add_argument("--ramp", type=float, default=10, help="seconds over which students arrive")
    parser.add_argument("--speed", type=float, default=1, help="poll faster than a real browser")
    parser.add_argument("--workers", type=int, default=2, help="API worker processes (WEB_CONCURRENCY)")
    parser.add_argument("--cpus", default="", help="Linux only: pin the API, for example 0,1")
    parser.add_argument("--burst", type=int, default=0, help="this many students submit at the same instant")
    parser.add_argument("--zip-mb", type=float, default=0, help="extra weights per submission in MB")
    args = parser.parse_args()

    args.burst = min(args.burst, args.students)
    # Build burst ZIPs before the clock starts so the client never stalls its own event loop.
    args.zips = {n: solution(n, args.zip_mb) for n in range(1, args.burst + 1)}
    (ROOT / "runtime" / "tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "runtime" / "tmp") as folder:
        tmp = Path(folder)
        (tmp / "app_load.py").write_text(APP)
        env = dict(os.environ, DEVELOPMENT="true", FIREBASE_PROJECT_ID="demo-cynaptics",
                   SUPER_ADMIN_EMAIL="owner@iiti.ac.in", ADMIN_EMAILS="", DATABASE_PATH=str(tmp / "app.db"),
                   RATE_LIMIT_DB=str(tmp / "limits.db"), SCRATCH_DIR=str(tmp / "scratch"),
                   COMPETITION_START="0", COMPETITION_END="0", SUBMISSIONS_PER_WINDOW="3",
                   IP_PER_MINUTE="30000", MAINTENANCE_WORKER="0", PYTHONDONTWRITEBYTECODE="1",
                   PYTHONPATH=os.pathsep.join([str(tmp), str(BACKEND), str(SOURCE)]))
        env.pop("FIREBASE_AUTH_EMULATOR_HOST", None)
        subprocess.run([sys.executable, "-c", "from alembic import command; from alembic.config import Config; "
                        f"command.upgrade(Config({str(BACKEND / 'alembic.ini')!r}), 'head')"],
                       env=env, cwd=BACKEND, check=True, capture_output=True)
        # Windows needs a separate listener per worker for asyncio subprocess support.
        windows = sys.platform == "win32"
        clients = []
        async with AsyncExitStack() as stack:
            limits = httpx.Limits(max_connections=args.students, max_keepalive_connections=args.students)
            for _ in range(args.workers if windows else 1):
                port = free_port()
                if not windows and shutil.which("gunicorn", path=str(Path(sys.executable).parent)):
                    server = [str(Path(sys.executable).parent / "gunicorn"), "app_load:app", "-k", "uvicorn.workers.UvicornWorker",
                              "-w", str(args.workers), "-b", f"127.0.0.1:{port}", "--log-level", "warning"]
                else:
                    server = [sys.executable, "-m", "uvicorn", "app_load:app", "--host", "127.0.0.1", "--port", str(port),
                              "--workers", "1" if windows else str(args.workers), "--log-level", "warning"]
                if args.cpus and sys.platform == "linux":
                    server = ["taskset", "-c", args.cpus] + server
                proc = subprocess.Popen(server, env=env, cwd=tmp)
                stack.callback(stop_server, proc)
                client = await stack.enter_async_context(httpx.AsyncClient(
                    base_url=f"http://127.0.0.1:{port}", timeout=30, limits=limits, trust_env=False))
                clients.append(client)
                for _ in range(200):
                    if proc.poll() is not None:
                        raise SystemExit("API exited during startup")
                    try:
                        if (await client.get("/api/v1/readyz")).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    await asyncio.sleep(.1)
                else:
                    raise SystemExit("API did not start")
            stats = Stats()
            started = time.monotonic()
            end = started + args.seconds
            args.go = asyncio.Event()
            args.ready = asyncio.Event()
            args.arrived = 0

            async def starter():
                if not args.burst:
                    return
                await asyncio.sleep(args.ramp + 3)
                await args.ready.wait()
                args.go.set()
                args.burst_at = time.monotonic()

            # Distribute pairs so each listener gets both public and personal polling.
            students = (student(n, clients[(n - 1) // 2 % len(clients)], stats, end, args)
                        for n in range(1, args.students + 1))
            await asyncio.gather(starter(), *students)
            elapsed = time.monotonic() - started

    total = sum(stats.status.values())
    print(f"\n{args.students} students · {args.seconds}s · speed x{args.speed:g} · {args.workers} API workers"
          + (f" on CPUs {args.cpus}" if args.cpus else ""))
    print(f"{total} requests · {total / elapsed:.0f} req/s · status {dict(sorted(stats.status.items()))}")
    print(f"{'kind':<16}{'count':>7}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}{'max ms':>9}")
    for kind, values in stats.latency.items():
        print(f"{kind:<16}{len(values):>7}{statistics.median(values):>9.0f}{pct(values, .95):>9.0f}"
              f"{pct(values, .99):>9.0f}{max(values):>9.0f}")
    if stats.failures:
        print("non-2xx answers (the portal retries uploads):", dict(stats.failures))
    if stats.errors:
        print("network errors by type:", dict(stats.errors))
    if stats.rejected:
        print("submissions rejected:", dict(stats.rejected))
    expected = args.burst or args.students // 10
    if expected:
        times = stats.accepted
        print(f"submissions accepted {len(times)}/{expected}"
              + (f" · Submit to queued: p50 {statistics.median(times):.1f}s p95 {pct(times, .95):.1f}s max {max(times):.1f}s"
                 if times else ""))
    polls = stats.latency["poll"]
    broken = {k: v for k, v in stats.failures.items() if k[0] not in ("upload", "validate+queue")}
    ok = not broken and pct(polls, .95) < 500 and len(stats.accepted) == expected
    print("RESULT:", "smooth (no errors, every submission queued, poll p95 under 500 ms)" if ok else "needs attention")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
