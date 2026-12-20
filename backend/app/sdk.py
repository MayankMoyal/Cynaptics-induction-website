"""Student-only SDK credentials. Browser approval always requires Firebase."""

import hashlib
import os
import re
import secrets
from uuid import UUID

import firebase_admin
from anyio import to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from firebase_admin import auth
from pydantic import BaseModel, Field
from sqlalchemy import text

from . import main, submissions

router = APIRouter()


async def initialize(conn):
    for sql in (
        """CREATE TABLE IF NOT EXISTS sdk_pairs(
        device TEXT PRIMARY KEY, code TEXT UNIQUE, expires INTEGER, uid TEXT, email TEXT, signed INTEGER)""",
        """CREATE TABLE IF NOT EXISTS sdk_sessions(
        id TEXT PRIMARY KEY, uid TEXT, email TEXT, secret TEXT UNIQUE, signed INTEGER,
        created INTEGER, expires INTEGER, label TEXT)""",
        """CREATE TABLE IF NOT EXISTS sdk_access(
        token TEXT PRIMARY KEY, session TEXT REFERENCES sdk_sessions(id) ON DELETE CASCADE, expires INTEGER)""",
        """CREATE TABLE IF NOT EXISTS sdk_releases(
        version TEXT PRIMARY KEY, sha256 TEXT, size INTEGER, etag TEXT, created INTEGER)""",
    ):
        await conn.execute(text(sql))
    columns = {row[1] for row in await conn.execute(text("PRAGMA table_info(sdk_pairs)"))}
    if "grant_hash" not in columns:
        # Browser logins hand a one-time grant to the CLI on the same computer.
        await conn.execute(text("ALTER TABLE sdk_pairs ADD COLUMN grant_hash TEXT"))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def enabled():
    if os.getenv("SDK_ENABLED", "1" if main.cfg.development else "0") != "1":
        raise HTTPException(503, "SDK access paused")


def student(user, profile=True):
    if user["role"] != "student" or user["status"] != "active":
        raise HTTPException(403, "The CLI is for active student accounts")
    if profile and not all(user[k] for k in ("display_name", "roll_number", "full_name")):
        raise HTTPException(403, "Complete your profile first: run cynaptics profile")


# Everything a student can do in the portal, and nothing an organiser can.
SDK_ROUTES = {
    "GET": r"/(me|competition|quota|leaderboard(/me)?|me/status|submissions(/\d+(/report|/logs)?)?"
           r"|sdk/dataset|sdk/sessions|announcements|notifications|results)",
    "PATCH": r"/me",
    "POST": r"/((announcements|notifications)/\d+/read|sdk/logout)",
    "DELETE": r"/sdk/sessions/[a-f0-9]{32}",
}


async def claims(request, token):
    enabled()
    path = request.url.path.removeprefix(main.prefix)
    allowed = re.fullmatch(SDK_ROUTES.get(request.method, "(?!)"), path)
    if path.startswith("/uploads/"):
        if os.getenv("SDK_UPLOADS", "1") != "1" and request.method != "GET":
            raise HTTPException(503, "SDK uploads paused")
    elif not allowed:
        raise HTTPException(403, "Student SDK access only")
    async with main.db.connect() as c:
        row = (
            await c.execute(
                text("""SELECT s.id,s.uid,s.email FROM sdk_sessions s
            JOIN sdk_access a ON s.id=a.session JOIN users u ON u.uid=s.uid AND u.email=s.email
            WHERE a.token=:token AND a.expires>unixepoch() AND s.expires>unixepoch()"""),
                dict(token=digest(token)),
            )
        ).first()
    if not row:
        raise HTTPException(401, "SDK session expired")
    request.state.sdk_id = row.id
    return dict(
        sub=row.uid,
        email=row.email,
        email_verified=True,
        firebase={"sign_in_provider": "google.com"},
    )


async def limit(request: Request, response: Response):
    enabled()
    response.headers["Cache-Control"] = "no-store"
    async with request.app.state.limits.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        await main.bucket(
            c,
            "sdk:" + request.url.path + ":" + main.client_ip(request),
            main.cfg.sdk_start_per_minute
            if request.url.path.endswith("/start")
            else main.cfg.sdk_calls_per_minute,
            60,
        )


@router.post("/sdk/start", dependencies=[Depends(limit)])
async def start():
    device, code = secrets.token_urlsafe(32), secrets.token_hex(6).upper()
    async with main.db.begin() as c:
        for table in ("sdk_pairs", "sdk_access", "sdk_sessions"):
            await c.execute(text(f"DELETE FROM {table} WHERE expires<=unixepoch()"))
        await c.execute(
            text(
                "INSERT INTO sdk_pairs(device,code,expires) VALUES(:d,:c,unixepoch()+300)"
            ),
            dict(d=digest(device), c=code),
        )
    return dict(device=device, code=code, portal=main.cfg.portal)


class Approval(BaseModel):
    code: str = Field(pattern="^[A-F0-9]{12}$")
    approve: bool
    # Automatic browser login: the portal passes the returned grant to the CLI's loopback
    # listener, and exchange requires it. A login link sent by someone else cannot complete,
    # because the grant only ever reaches 127.0.0.1 on the computer running the browser.
    loopback: bool = False


@router.post("/sdk/approve")
async def approve(body: Approval, request: Request, user=Depends(main.identity)):
    enabled()
    # The CLI can complete the profile itself after this first approval.
    student(user, profile=False)
    grant = secrets.token_urlsafe(32) if body.approve and body.loopback else None
    async with main.db.begin() as c:
        sql = (
            "UPDATE sdk_pairs SET uid=:uid,email=:email,signed=:signed,grant_hash=:grant"
            if body.approve
            else "DELETE FROM sdk_pairs"
        )
        result = await c.execute(
            text(sql + " WHERE code=:code AND uid IS NULL AND expires>unixepoch()"),
            dict(
                code=body.code,
                uid=user["uid"],
                email=user["email"],
                signed=request.state.signed,
                grant=grant and digest(grant),
            ),
        )
        if not result.rowcount:
            raise HTTPException(409, "Request expired or already used")
    return {"approved": body.approve, **({"grant": grant} if grant else {})}


class Secret(BaseModel):
    secret: str = Field(min_length=32, max_length=128)


async def issue(c, uid, email, signed, label):
    sid, secret = secrets.token_hex(16), secrets.token_urlsafe(40)
    await c.execute(
        text("""INSERT INTO sdk_sessions VALUES
        (:sid,:uid,:email,:secret,:signed,unixepoch(),unixepoch()+7776000,:label)"""),
        dict(
            sid=sid,
            uid=uid,
            email=email,
            secret=digest(secret),
            signed=signed,
            label=label,
        ),
    )
    return {"secret": secret}


class Exchange(Secret):
    grant: str = Field(default="", max_length=128)


@router.post("/sdk/exchange", dependencies=[Depends(limit)])
async def exchange(body: Exchange):
    async with main.db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        params = dict(d=digest(body.secret))
        row = (
            await c.execute(
                text("SELECT * FROM sdk_pairs WHERE device=:d AND expires>unixepoch()"),
                params,
            )
        ).first()
        if not row:
            raise HTTPException(401, "Login denied, expired or already used")
        if not row.uid or (
            row.grant_hash and not secrets.compare_digest(digest(body.grant), row.grant_hash)
        ):
            return {"pending": True}
        await c.execute(text("DELETE FROM sdk_pairs WHERE device=:d"), params)
        return await issue(c, row.uid, row.email, row.signed, "Browser login")


@router.post("/sdk/colab")
async def colab(request: Request, response: Response, user=Depends(main.identity)):
    enabled()
    student(user)
    response.headers["Cache-Control"] = "no-store"
    async with main.db.begin() as c:
        return await issue(
            c, user["uid"], user["email"], request.state.signed, "Colab Secrets"
        )


def verify_account(row):
    if main.cfg.development and main.cfg.firebase_project_id.startswith("demo-"):
        return
    try:
        try:
            app = firebase_admin.get_app("sdk-check")
        except ValueError:
            app = firebase_admin.initialize_app(
                options={"projectId": main.cfg.firebase_project_id}, name="sdk-check"
            )
        record = auth.get_user(row.uid, app=app)
    except auth.UserNotFoundError:
        raise HTTPException(401, "Account removed")
    except Exception:
        raise HTTPException(503, "Firebase account check unavailable")
    if (
        record.disabled
        or not record.email_verified
        or (record.email or "").lower() != row.email
        or record.tokens_valid_after_timestamp > row.signed * 1000
    ):
        raise HTTPException(401, "Please authorize again")


@router.post("/sdk/refresh", dependencies=[Depends(limit)])
async def refresh(body: Secret):
    async with main.db.connect() as c:
        row = (
            await c.execute(
                text("""SELECT s.* FROM sdk_sessions s JOIN users u
            ON u.uid=s.uid AND u.email=s.email WHERE s.secret=:key AND s.expires>unixepoch()
            AND u.status='active'
            AND s.email!=:owner AND NOT EXISTS(SELECT 1 FROM admins WHERE email=s.email)"""),
                dict(key=digest(body.secret), owner=main.cfg.owner or ""),
            )
        ).first()
    if not row:
        raise HTTPException(401, "Session unavailable. Sign in again.")
    await to_thread.run_sync(verify_account, row)
    token = "cyn_" + secrets.token_urlsafe(32)
    async with main.db.begin() as c:
        result = await c.execute(
            text("""INSERT INTO sdk_access SELECT :token,id,unixepoch()+3600
            FROM sdk_sessions WHERE id=:id AND expires>unixepoch()"""),
            dict(token=digest(token), id=row.id),
        )
        if not result.rowcount:
            raise HTTPException(401, "Session revoked")
        await c.execute(text("DELETE FROM sdk_access WHERE expires<=unixepoch()"))
    return {"access": token}


@router.get("/sdk/sessions")
async def sessions(user=Depends(main.identity)):
    async with main.db.connect() as c:
        return [
            dict(r)
            for r in (
                await c.execute(
                    text("""SELECT id,label,created,expires FROM sdk_sessions
            WHERE uid=:uid AND expires>unixepoch() ORDER BY created DESC"""),
                    user,
                )
            ).mappings()
        ]


@router.delete("/sdk/sessions/{sid}")
async def revoke(sid: str, user=Depends(main.identity)):
    async with main.db.begin() as c:
        await c.execute(
            text("DELETE FROM sdk_sessions WHERE uid=:uid AND id=:id"),
            dict(uid=user["uid"], id=sid),
        )
    return {"ok": True}


@router.post("/sdk/logout")
async def logout(request: Request, user=Depends(main.identity)):
    if not hasattr(request.state, "sdk_id"):
        raise HTTPException(400, "SDK session required")
    return await revoke(request.state.sdk_id, user)


@router.get("/uploads/{key}")
async def inventory(key: UUID, user=Depends(main.identity)):
    row = await submissions.lookup(key.hex, user)
    root = submissions.scratch / key.hex

    def received():
        return (
            [int(p.name) for p in root.iterdir() if p.name.isdigit()]
            if root.is_dir()
            else []
        )

    return dict(
        received=[] if row.submission_id else await to_thread.run_sync(received),
        submission_id=row.submission_id,
        expires=row.created_at + 7200,
        size_bytes=row.size_bytes,
        chunk_size=submissions.chunk_size,
    )
